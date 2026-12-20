from __future__ import annotations
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
import mimetypes
from pathlib import Path
import threading
import uuid

import boto3
from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from mangum import Mangum
from pydantic import BaseModel

from app.agent.pan_verifier import verify_user_pan_with_strands
from app.agent.vision_provider import active_model_label, generate_text_fast
from app.config import settings
from app.models.schemas import CompiledRecipe, PanVerifyResult, PipelineStageTrace
from app.pipeline.orchestrator import execute_full_compilation_pipeline
from app.pipeline.polly_service import synthesize_voice_guide_mp3
from app.pipeline.youtube_ingest import download_youtube_clip
from app.storage.repository import repo
from app.storage.seed_recipes import ensure_seed_recipes

@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_seed_recipes()
    yield


app = FastAPI(
    title="Andaaz Se — Multimodal Heirloom Recipe Compiler API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _base_url(request: Request) -> str:
    forwarded_proto = request.headers.get("x-forwarded-proto")
    forwarded_host = request.headers.get("x-forwarded-host") or request.headers.get("host")
    if forwarded_proto and forwarded_host:
        return f"{forwarded_proto}://{forwarded_host}"
    return str(request.base_url).rstrip("/")


class PresignUploadRequest(BaseModel):
    filename: str
    content_type: str = "video/mp4"
    file_size_bytes: int = 0
    dish_hint: str = "Winter Family Recipe"
    storyteller_name: str = "Dadi"


class CompileTriggerRequest(BaseModel):
    storyteller_name: str = "Dadi"
    dish_hint: str = ""
    transcript_override: str | None = None


class YoutubeImportRequest(BaseModel):
    youtube_url: str
    dish_hint: str = ""
    storyteller_name: str = ""
    transcript_override: str | None = None


class VoiceAskRequest(BaseModel):
    recipe_id: str
    question: str
    current_step: int = 1


@app.get("/api/health")
def health_check() -> dict:
    aws_active = repo.is_aws_active()
    return {
        "service": "andaaz-se-backend",
        "status": "ok",
        "aws_region": settings.aws_region,
        "storage_backend": "aws-s3-dynamodb" if aws_active else "local-mirror-ready",
        "s3_bucket": settings.s3_bucket_name,
        "dynamodb_table": settings.dynamodb_table_name,
        "step_functions_configured": bool(settings.step_function_arn),
        "bedrock_model": active_model_label(),
        "polly_voice": settings.polly_voice_id,
        "agent_framework": "AWS Strands Agents",
    }


@app.get("/api/recipes")
def list_recipes(request: Request) -> list[CompiledRecipe]:
    ensure_seed_recipes()
    base = _base_url(request)
    return [repo.hydrate_urls(r, base) for r in repo.list_recipes()]


@app.get("/api/recipes/{recipe_id}")
def get_recipe_detail(recipe_id: str, request: Request) -> CompiledRecipe:
    rec = repo.get_recipe(recipe_id)
    if not rec:
        raise HTTPException(status_code=404, detail=f"Recipe '{recipe_id}' not found")
    return repo.hydrate_urls(rec, _base_url(request))


@app.delete("/api/recipes/{recipe_id}")
def remove_recipe(recipe_id: str) -> dict:
    rec = repo.get_recipe(recipe_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Recipe not found")
    if rec.is_featured:
        raise HTTPException(status_code=400, detail="Featured sample recipes cannot be deleted")
    repo.delete_recipe(recipe_id)
    return {"deleted": recipe_id}


@app.post("/api/uploads/presign")
def presign_video_upload(body: PresignUploadRequest, request: Request) -> dict:
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if body.file_size_bytes > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Video exceeds {settings.max_upload_mb} MB hackathon cost-guardrail limit.",
        )

    recipe_id = f"rec-{uuid.uuid4().hex[:10]}"
    safe_ext = Path(body.filename).suffix.lower() or ".mp4"
    allowed_exts = (".mp4", ".mov", ".webm", ".m4v", ".mp3", ".m4a", ".wav", ".ogg", ".aac")
    if safe_ext not in allowed_exts:
        safe_ext = ".webm" if "audio" in (body.content_type or "") else ".mp4"

    is_audio_only = (
        (body.content_type or "").startswith("audio/")
        or body.filename.lower().startswith("voice_")
        or safe_ext in (".mp3", ".m4a", ".wav", ".ogg", ".aac")
    )
    stem = "voice_source" if is_audio_only else "source"
    video_key = f"uploads/{recipe_id}/{stem}{safe_ext}"
    presigned = repo.create_presigned_upload(
        key=video_key,
        content_type=body.content_type or "video/mp4",
        base_api_url=_base_url(request),
    )

    draft = CompiledRecipe(
        recipe_id=recipe_id,
        title=body.dish_hint or "Compiling Winter Family Recipe...",
        subtitle=f"Recorded with {body.storyteller_name}",
        storyteller_name=body.storyteller_name or "Dadi",
        video_key=video_key,
        status="QUEUED",
        created_at=datetime.now(timezone.utc).isoformat(),
        pipeline_trace=[
            PipelineStageTrace(
                stage="1. Hinglish Speech-to-Timestamp",
                aws_service="Amazon Transcribe (hi-IN + en-IN)",
                status="PENDING",
            ),
            PipelineStageTrace(
                stage="2. Adaptive 6-Frame Burst Extraction",
                aws_service="AWS Lambda + FFmpeg + Amazon S3",
                status="PENDING",
            ),
            PipelineStageTrace(
                stage="3. Utensil-Anchored Visual Calibration",
                aws_service="AWS Strands Agents + Amazon Bedrock (Nova Pro)",
                status="PENDING",
            ),
            PipelineStageTrace(
                stage="4. Ghee-Hands Voice Guide Synthesis",
                aws_service="Amazon Polly Neural (Voice: Kajal en-IN)",
                status="PENDING",
            ),
        ],
    )
    repo.save_recipe(draft)
    return {
        "recipe_id": recipe_id,
        "video_key": video_key,
        **presigned,
    }


@app.put("/api/uploads/local/{key:path}")
async def local_mirror_put(key: str, request: Request) -> dict:
    raw = await request.body()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(raw) > max_bytes:
        raise HTTPException(status_code=413, detail="Upload exceeds 50 MB limit")
    ctype = request.headers.get("content-type", "video/mp4")
    repo.put_media_bytes(key, raw, content_type=ctype)
    return {"ok": True, "key": key, "bytes": len(raw)}


@app.get("/api/media/{key:path}")
def serve_local_media(key: str) -> Response:
    data = repo.get_media_bytes(key)
    if data is None:
        raise HTTPException(status_code=404, detail="Media object not found")
    guessed, _ = mimetypes.guess_type(key)
    return Response(
        content=data,
        media_type=guessed or "application/octet-stream",
        headers={"Accept-Ranges": "bytes", "Cache-Control": "public, max-age=3600"},
    )


@app.post("/api/recipes/{recipe_id}/compile")
def start_recipe_compilation(recipe_id: str, body: CompileTriggerRequest) -> dict:
    rec = repo.get_recipe(recipe_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Recipe not found")

    # In AWS cloud deployment, launch AWS Step Functions visual workflow
    if settings.step_function_arn:
        sfn = boto3.client("stepfunctions", region_name=settings.aws_region)
        exec_resp = sfn.start_execution(
            stateMachineArn=settings.step_function_arn,
            name=f"compile-{recipe_id}-{uuid.uuid4().hex[:6]}",
            input=json.dumps(
                {
                    "recipe_id": recipe_id,
                    "storyteller_name": body.storyteller_name,
                    "dish_hint": body.dish_hint,
                    "transcript_override": body.transcript_override or "",
                }
            ),
        )
        return {
            "recipe_id": recipe_id,
            "orchestrator": "aws-step-functions",
            "execution_arn": exec_resp["executionArn"],
            "status": "STARTED",
        }

    # In local server mode, run the exact 4-stage AWS pipeline asynchronously in background thread
    worker = threading.Thread(
        target=execute_full_compilation_pipeline,
        kwargs={
            "recipe_id": recipe_id,
            "storyteller_name": body.storyteller_name,
            "dish_hint": body.dish_hint,
            "transcript_override": body.transcript_override,
        },
        daemon=True,
    )
    worker.start()
    return {
        "recipe_id": recipe_id,
        "orchestrator": "background-pipeline",
        "status": "STARTED",
    }


@app.post("/api/uploads/youtube")
def import_and_compile_youtube(body: YoutubeImportRequest) -> dict:
    import tempfile

    recipe_id = f"rec-{uuid.uuid4().hex[:10]}"
    with tempfile.TemporaryDirectory(prefix="andaaz_yt_") as tmp_dir:
        try:
            yt = download_youtube_clip(body.youtube_url.strip(), Path(tmp_dir))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"YouTube import failed: {exc}") from exc

        ext = yt["video_path"].suffix.lower() or ".mp4"
        video_key = f"uploads/{recipe_id}/source{ext}"
        repo.put_media_file(video_key, yt["video_path"], content_type="video/mp4")

        chosen_title = body.dish_hint.strip() or yt["title"][:72]
        chosen_cook = body.storyteller_name.strip() or yt["uploader"][:36]
        has_manual_override = bool((body.transcript_override or "").strip())
        auto_transcript = (body.transcript_override or "").strip() or yt["caption_text"]
        yt_words = None if has_manual_override else (yt["caption_words"] or None)

        draft = CompiledRecipe(
            recipe_id=recipe_id,
            title=chosen_title,
            subtitle=f"Imported from YouTube ({chosen_cook})",
            storyteller_name=chosen_cook,
            video_key=video_key,
            duration_sec=float(yt["duration_sec"] or 60.0),
            status="QUEUED",
            created_at=datetime.now(timezone.utc).isoformat(),
            pipeline_trace=[
                PipelineStageTrace(
                    stage="1. Hinglish Speech-to-Timestamp",
                    aws_service="Amazon Transcribe (hi-IN + en-IN)",
                    status="PENDING",
                ),
                PipelineStageTrace(
                    stage="2. Adaptive 6-Frame Burst Extraction",
                    aws_service="AWS Lambda + FFmpeg + Amazon S3",
                    status="PENDING",
                ),
                PipelineStageTrace(
                    stage="3. Utensil-Anchored Visual Calibration",
                    aws_service="AWS Strands Agents + Amazon Bedrock (Nova Pro)",
                    status="PENDING",
                ),
                PipelineStageTrace(
                    stage="4. Ghee-Hands Voice Guide Synthesis",
                    aws_service="Amazon Polly Neural (Voice: Kajal en-IN)",
                    status="PENDING",
                ),
            ],
        )
        repo.save_recipe(draft)

    worker = threading.Thread(
        target=execute_full_compilation_pipeline,
        kwargs={
            "recipe_id": recipe_id,
            "storyteller_name": chosen_cook,
            "dish_hint": chosen_title,
            "transcript_override": auto_transcript or None,
            "words_override": yt_words,
        },
        daemon=True,
    )
    worker.start()
    return {"recipe_id": recipe_id, "status": "STARTED"}


@app.post("/api/recipes/{recipe_id}/verify-pan")
async def verify_pan_checkpoint(
    recipe_id: str,
    request: Request,
    checkpoint_id: str = Form(...),
    pan_photo: UploadFile = File(...),
) -> PanVerifyResult:
    rec = repo.get_recipe(recipe_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Recipe not found")

    checkpoint = next(
        (cp for cp in rec.sensory_checkpoints if cp.id == checkpoint_id),
        rec.sensory_checkpoints[0] if rec.sensory_checkpoints else None,
    )
    if not checkpoint:
        raise HTTPException(status_code=400, detail="Recipe has no sensory checkpoints to compare against")

    user_bytes = await pan_photo.read()
    if not user_bytes:
        raise HTTPException(status_code=400, detail="Uploaded pan photo is empty")

    ref_bytes = repo.get_media_bytes(checkpoint.reference_frame_key) if checkpoint.reference_frame_key else None
    result = verify_user_pan_with_strands(
        checkpoint=checkpoint,
        reference_frame_bytes=ref_bytes,
        user_pan_bytes=user_bytes,
        user_image_format=pan_photo.content_type or "image/jpeg",
        dish_title=rec.title,
    )

    if result.voice_feedback_text:
        try:
            mp3 = synthesize_voice_guide_mp3(result.voice_feedback_text)
            if mp3:
                v_key = f"verifications/{recipe_id}/{uuid.uuid4().hex[:8]}.mp3"
                repo.put_media_bytes(v_key, mp3, content_type="audio/mpeg")
                result.voice_feedback_url = repo.resolve_media_url(v_key, _base_url(request))
        except Exception:
            pass

    return result


@app.post("/api/voice/ask")
def ask_kitchen_companion(body: VoiceAskRequest, request: Request) -> dict:
    """
    Answers hands-free kitchen questions ('How much ghee did Dadi put?', 'How do I know before adding milk?')
    strictly grounded on the compiled recipe's calibrated ingredients and video timestamps, voiced by Amazon Polly.
    """
    rec = repo.get_recipe(body.recipe_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Recipe not found")

    context_summary = {
        "title": rec.title,
        "storyteller": rec.storyteller_name,
        "current_step": body.current_step,
        "transcript": rec.transcript_full,
        "calibrated_ingredients": [
            {
                "name": i.name,
                "quote": i.verbatim_quote,
                "metric": i.metric_quantity,
                "kitchen": i.kitchen_friendly,
                "timestamp_sec": i.timestamp_sec,
            }
            for i in rec.ingredients
        ],
        "checkpoints": [
            {"title": c.title, "visual": c.visual_signature, "avoid": c.what_to_avoid}
            for c in rec.sensory_checkpoints
        ],
        "steps": [s.model_dump() for s in rec.steps],
    }

    prompt = (
        f"You are Andaaz Se's warm hands-free Indian kitchen voice assistant helping a student cook {rec.title}.\n"
        f"Grounded recipe data:\n{json.dumps(context_summary, ensure_ascii=False)}\n\n"
        f"Cook's question (currently at Step {body.current_step}): \"{body.question}\"\n"
        "Answer in 2 concise, spoken-friendly sentences citing the exact calibrated measure and elder's visual cue."
    )
    try:
        answer = generate_text_fast(prompt, max_tokens=200)
    except Exception:
        first_ing = rec.ingredients[0] if rec.ingredients else None
        answer = (
            f"For {rec.title}, follow {rec.storyteller_name}'s visual cue at Step {body.current_step}. "
            + (
                f"For {first_ing.name}, use {first_ing.kitchen_friendly} ({first_ing.metric_quantity})."
                if first_ing
                else "Keep the flame steady and watch the rim sheen."
            )
        )

    audio_url = None
    try:
        mp3 = synthesize_voice_guide_mp3(answer)
        if mp3:
            a_key = f"qa/{body.recipe_id}/{uuid.uuid4().hex[:8]}.mp3"
            repo.put_media_bytes(a_key, mp3, content_type="audio/mpeg")
            audio_url = repo.resolve_media_url(a_key, _base_url(request))
    except Exception:
        pass

    return {"answer": answer, "audio_url": audio_url}


# AWS Lambda HTTP API / Function URL entrypoint
lambda_handler = Mangum(app)
