"""
AWS Step Functions Lambda Task Handlers for Andaaz Se Multimodal Compiler State Machine.
Each task updates DynamoDB live so the web UI streams real-time AWS execution progress.
"""
from __future__ import annotations
from pathlib import Path
import tempfile
import time

from app.agent.compiler_agent import run_strands_recipe_compiler
from app.config import settings
from app.pipeline.cue_detector import detect_multimodal_cues
from app.pipeline.ffmpeg_bursts import (
    build_cue_burst_artifacts,
    has_video_stream,
    probe_video_duration,
)
from app.pipeline.orchestrator import synthesize_words_from_text
from app.pipeline.polly_service import synthesize_voice_guide_mp3
from app.pipeline.transcribe_service import (
    check_transcribe_job,
    parse_transcribe_uri,
    start_transcribe_job,
    transcribe_local_video_whisper,
)
from app.storage.repository import repo


def _record_step_failure(recipe_id: str | None, exc: Exception) -> None:
    """Ensures DynamoDB never stays stuck in TRANSCRIBING/CALIBRATING if a Step Functions task errors."""
    if not recipe_id:
        return
    recipe = repo.get_recipe(recipe_id)
    if not recipe:
        return
    recipe.status = "FAILED"
    recipe.error_message = str(exc)[:300]
    for stage in recipe.pipeline_trace or []:
        if stage.status == "RUNNING":
            stage.status = "FAILED"
            stage.detail = str(exc)[:180]
    repo.save_recipe(recipe)


def start_transcription_handler(event: dict, context) -> dict:
    recipe_id = event.get("recipe_id")
    try:
        recipe = repo.get_recipe(recipe_id)
        if not recipe or not recipe.video_key:
            raise ValueError(f"Missing recipe or video_key for {recipe_id}")

        recipe.status = "TRANSCRIBING"
        recipe.error_message = None
        if recipe.pipeline_trace:
            recipe.pipeline_trace[0].status = "RUNNING"
        repo.save_recipe(recipe)

        transcript_override = (event.get("transcript_override") or "").strip()
        if transcript_override:
            return {**event, "transcribe_status": "OVERRIDE"}

        ext = Path(recipe.video_key).suffix.lstrip(".").lower() or "mp4"
        s3_uri = f"s3://{settings.s3_bucket_name}/{recipe.video_key}"
        try:
            job_name = start_transcribe_job(s3_uri, recipe_id, media_format=ext)
            return {**event, "transcribe_job_name": job_name, "transcribe_status": "IN_PROGRESS"}
        except Exception:
            # Seamless fallback to Whisper inside the 3GB compute Lambda if student SCP restricts Transcribe
            return {**event, "transcribe_status": "COMPLETED", "use_whisper": True}
    except Exception as exc:
        _record_step_failure(recipe_id, exc)
        raise


def check_transcription_handler(event: dict, context) -> dict:
    recipe_id = event.get("recipe_id")
    try:
        if event.get("transcribe_status") in ("OVERRIDE", "COMPLETED") or event.get("use_whisper"):
            return {**event, "transcribe_status": "COMPLETED"}

        info = check_transcribe_job(event["transcribe_job_name"])
        status = info["status"]
        if status == "FAILED":
            raise RuntimeError(info.get("error", "Transcribe failed"))

        return {
            **event,
            "transcribe_status": status,
            "transcript_uri": info.get("transcript_uri", ""),
        }
    except Exception as exc:
        _record_step_failure(recipe_id, exc)
        raise


def extract_bursts_And_compile_handler(event: dict, context) -> dict:
    """
    Runs Cue Detection + Adaptive FFmpeg 6-Frame Burst Extraction + AWS Strands Compiler Agent
    inside a single container/layer Lambda invocation so temporary extracted strips stay in /tmp
    without redundant S3 roundtrips.
    """
    t0 = time.perf_counter()
    recipe_id = event.get("recipe_id")
    storyteller = event.get("storyteller_name", "Dadi")
    dish_hint = event.get("dish_hint", "")
    try:
        recipe = repo.get_recipe(recipe_id)
        if not recipe or not recipe.video_key:
            raise ValueError(f"Recipe {recipe_id} missing")

        with tempfile.TemporaryDirectory(dir="/tmp") as tmp_dir:
            work_dir = Path(tmp_dir)
            local_video = repo.ensure_local_video_file(recipe.video_key, work_dir)
            recipe.duration_sec = probe_video_duration(local_video)

            override = (event.get("transcript_override") or "").strip()
            if override:
                full_text = override
                words = synthesize_words_from_text(override, recipe.duration_sec)
            elif event.get("use_whisper") or not event.get("transcript_uri"):
                full_text, words = transcribe_local_video_whisper(local_video, work_dir)
            else:
                full_text, words = parse_transcribe_uri(event["transcript_uri"])

            if not (full_text or "").strip():
                raise ValueError(
                    "No clear speech was heard in this recording. Please check your microphone and record again."
                )
            if not words:
                words = synthesize_words_from_text(full_text, recipe.duration_sec)

            recipe.transcript_full = full_text
            recipe.detected_cues = detect_multimodal_cues(words, recipe.duration_sec)
            if recipe.pipeline_trace:
                recipe.pipeline_trace[0].status = "DONE"
                recipe.pipeline_trace[0].detail = f"Aligned {len(words)} words & {len(recipe.detected_cues)} cues."
                recipe.pipeline_trace[1].status = "RUNNING"
            recipe.status = "EXTRACTING_BURSTS"
            repo.save_recipe(recipe)

            t1 = time.perf_counter()
            cue_local_strips: dict[str, Path] = {}
            if has_video_stream(local_video):
                for cue in recipe.detected_cues:
                    strip_path, peak_path = build_cue_burst_artifacts(local_video, cue, work_dir)
                    strip_key = f"compiled/{recipe_id}/{cue.cue_id}_strip.jpg"
                    peak_key = f"compiled/{recipe_id}/{cue.cue_id}_peak.jpg"
                    repo.put_media_file(strip_key, strip_path, content_type="image/jpeg")
                    repo.put_media_file(peak_key, peak_path, content_type="image/jpeg")
                    cue.burst_strip_key = strip_key
                    cue.peak_frame_key = peak_key
                    cue_local_strips[cue.cue_id] = strip_path
                s2_msg = f"Saved {len(cue_local_strips)} 3x2 filmstrips to S3."
            else:
                s2_msg = "Voice-only recording aligned to spoken audio timeline."

            if recipe.pipeline_trace and len(recipe.pipeline_trace) > 2:
                recipe.pipeline_trace[1].status = "DONE"
                recipe.pipeline_trace[1].duration_ms = int((time.perf_counter() - t1) * 1000)
                recipe.pipeline_trace[1].detail = s2_msg
                recipe.pipeline_trace[2].status = "RUNNING"
            recipe.status = "CALIBRATING_AGENT"
            repo.save_recipe(recipe)

            t2 = time.perf_counter()
            recipe = run_strands_recipe_compiler(
                recipe=recipe,
                cue_local_strips=cue_local_strips,
                storyteller_hint=storyteller,
                dish_hint=dish_hint,
            )
            if recipe.pipeline_trace and len(recipe.pipeline_trace) > 2:
                recipe.pipeline_trace[2].status = "DONE"
                recipe.pipeline_trace[2].duration_ms = int((time.perf_counter() - t2) * 1000)
                recipe.pipeline_trace[2].detail = (
                    f"Calibrated {len(recipe.ingredients)} ingredients & {len(recipe.sensory_checkpoints)} checkpoints."
                )
            repo.save_recipe(recipe)

        return {**event, "compile_elapsed_ms": int((time.perf_counter() - t0) * 1000)}
    except Exception as exc:
        _record_step_failure(recipe_id, exc)
        raise


def synthesize_polly_handler(event: dict, context) -> dict:
    t0 = time.perf_counter()
    recipe_id = event.get("recipe_id")
    try:
        recipe = repo.get_recipe(recipe_id)
        if not recipe:
            raise ValueError(f"Recipe {recipe_id} not found")

        recipe.status = "SYNTHESIZING_VOICE"
        if recipe.pipeline_trace and len(recipe.pipeline_trace) > 3:
            recipe.pipeline_trace[3].status = "RUNNING"
        repo.save_recipe(recipe)

        count = 0
        for step in recipe.steps:
            narration = (
                f"Step {step.step_number}: {step.title}. {step.instruction} "
                f"{recipe.storyteller_name}'s tip: {step.dadi_tip}"
            )
            mp3 = synthesize_voice_guide_mp3(narration)
            if mp3:
                key = f"compiled/{recipe_id}/step_{step.step_number:02d}.mp3"
                repo.put_media_bytes(key, mp3, content_type="audio/mpeg")
                step.voice_audio_key = key
                count += 1

        if recipe.pipeline_trace and len(recipe.pipeline_trace) > 3:
            recipe.pipeline_trace[3].status = "DONE"
            recipe.pipeline_trace[3].duration_ms = int((time.perf_counter() - t0) * 1000)
            recipe.pipeline_trace[3].detail = f"Synthesized {count} Polly Kajal MP3 voice guides."

        recipe.status = "READY"
        repo.save_recipe(recipe)
        return {"recipe_id": recipe_id, "status": "READY"}
    except Exception as exc:
        _record_step_failure(recipe_id, exc)
        raise
