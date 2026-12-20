from __future__ import annotations
import re
import tempfile
import time
from pathlib import Path
from app.agent.compiler_agent import run_strands_recipe_compiler
from app.models.schemas import CompiledRecipe, PipelineStageTrace, TranscriptWord
from app.pipeline.cue_detector import detect_multimodal_cues
from app.pipeline.ffmpeg_bursts import (
    build_cue_burst_artifacts,
    has_video_stream,
    probe_video_duration,
)
from app.pipeline.polly_service import synthesize_voice_guide_mp3
from app.pipeline.transcribe_service import (
    transcribe_local_video_whisper,
    transcribe_video_blocking,
)
from app.config import settings
from app.storage.repository import repo


def synthesize_words_from_text(transcript_text: str, duration_sec: float) -> list[TranscriptWord]:
    """Distributes word timestamps proportionally when a manual/browser transcript override is supplied."""
    tokens = [t for t in re.split(r"\s+", transcript_text.strip()) if t]
    if not tokens:
        return []
    usable = max(4.0, duration_sec - 1.5)
    per_word = usable / len(tokens)
    words: list[TranscriptWord] = []
    for i, tok in enumerate(tokens):
        st = round(0.6 + i * per_word, 2)
        en = round(st + min(0.45, per_word * 0.85), 2)
        words.append(TranscriptWord(word=tok, start_sec=st, end_sec=en, confidence=0.98))
    return words


def execute_full_compilation_pipeline(
    recipe_id: str,
    storyteller_name: str = "Dadi",
    dish_hint: str = "",
    transcript_override: str | None = None,
    words_override: list[TranscriptWord] | None = None,
) -> CompiledRecipe:
    """
    Executes the complete 4-stage multimodal pipeline and checkpoints progress
    into DynamoDB / local mirror at each transition so the UI displays live telemetry.
    """
    recipe = repo.get_recipe(recipe_id)
    if not recipe:
        raise ValueError(f"Recipe {recipe_id} not found")
    if not recipe.video_key:
        raise ValueError(f"Recipe {recipe_id} has no uploaded video_key")

    recipe.storyteller_name = storyteller_name or recipe.storyteller_name
    if dish_hint:
        recipe.title = dish_hint

    recipe.pipeline_trace = [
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
    ]

    with tempfile.TemporaryDirectory(prefix=f"andaaz_{recipe_id}_") as tmp_str:
        work_dir = Path(tmp_str)
        try:
            local_video = repo.ensure_local_video_file(recipe.video_key, work_dir)
            recipe.duration_sec = probe_video_duration(local_video)

            # ---- STAGE 1: AMAZON TRANSCRIBE ----
            t0 = time.perf_counter()
            recipe.status = "TRANSCRIBING"
            recipe.pipeline_trace[0].status = "RUNNING"
            repo.save_recipe(recipe)

            ext = local_video.suffix.lstrip(".").lower() or "mp4"
            if ext not in ("mp4", "mov", "webm", "mp3", "wav", "m4a"):
                ext = "mp4"

            if words_override and len(words_override) > 0:
                words = words_override
                full_text = (transcript_override or "").strip() or " ".join(w.word for w in words)
                s1_detail = f"Aligned {len(words)} timestamped Hinglish tokens across {recipe.duration_sec:.1f}s clip."
            elif transcript_override and transcript_override.strip():
                full_text = transcript_override.strip()
                words = synthesize_words_from_text(full_text, recipe.duration_sec)
                s1_detail = f"Aligned {len(words)} Hinglish tokens across {recipe.duration_sec:.1f}s clip."
            else:
                if repo.is_aws_active():
                    try:
                        s3_uri = f"s3://{settings.s3_bucket_name}/{recipe.video_key}"
                        full_text, words = transcribe_video_blocking(s3_uri, recipe_id, media_format=ext)
                        s1_detail = f"Amazon Transcribe aligned {len(words)} Hinglish tokens across {recipe.duration_sec:.1f}s."
                    except Exception:
                        full_text, words = transcribe_local_video_whisper(local_video, work_dir)
                        s1_detail = f"Whisper int8 aligned {len(words)} spoken tokens across {recipe.duration_sec:.1f}s."
                else:
                    full_text, words = transcribe_local_video_whisper(local_video, work_dir)
                    s1_detail = f"Whisper int8 aligned {len(words)} spoken tokens across {recipe.duration_sec:.1f}s."

            if not (full_text or "").strip():
                raise ValueError(
                    "No clear speech was heard in this recording. Please check your microphone and record again."
                )
            if not words:
                words = synthesize_words_from_text(full_text, recipe.duration_sec)

            recipe.transcript_full = full_text
            cues = detect_multimodal_cues(words, recipe.duration_sec)
            recipe.detected_cues = cues
            recipe.pipeline_trace[0].status = "DONE"
            recipe.pipeline_trace[0].duration_ms = int((time.perf_counter() - t0) * 1000)
            recipe.pipeline_trace[0].detail = f"{s1_detail} Detected {len(cues)} multimodal cue windows."
            repo.save_recipe(recipe)

            # ---- STAGE 2: ADAPTIVE FFMPEG 6-FRAME FILMSTRIP BURSTS ----
            t1 = time.perf_counter()
            recipe.status = "EXTRACTING_BURSTS"
            recipe.pipeline_trace[1].status = "RUNNING"
            repo.save_recipe(recipe)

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
                s2_detail = f"Extracted {len(cue_local_strips)} annotated 3x2 filmstrips & peak frames stored in media bucket."
            else:
                s2_detail = "Voice-only recording detected — aligned spoken cues directly to audio timeline."

            recipe.pipeline_trace[1].status = "DONE"
            recipe.pipeline_trace[1].duration_ms = int((time.perf_counter() - t1) * 1000)
            recipe.pipeline_trace[1].detail = s2_detail
            repo.save_recipe(recipe)

            # ---- STAGE 3: AWS STRANDS AGENT + AMAZON BEDROCK NOVA PRO ----
            t2 = time.perf_counter()
            recipe.status = "CALIBRATING_AGENT"
            recipe.pipeline_trace[2].status = "RUNNING"
            repo.save_recipe(recipe)

            recipe = run_strands_recipe_compiler(
                recipe=recipe,
                cue_local_strips=cue_local_strips,
                storyteller_hint=storyteller_name,
                dish_hint=dish_hint,
            )
            recipe.pipeline_trace[2].status = "DONE"
            recipe.pipeline_trace[2].duration_ms = int((time.perf_counter() - t2) * 1000)
            recipe.pipeline_trace[2].detail = (
                f"Strands Agent calibrated {len(recipe.ingredients)} ingredients & "
                f"{len(recipe.sensory_checkpoints)} sensory checkpoints."
            )
            repo.save_recipe(recipe)

            # ---- STAGE 4: AMAZON POLLY NEURAL 'KAJAL' VOICE GUIDES ----
            t3 = time.perf_counter()
            recipe.status = "SYNTHESIZING_VOICE"
            recipe.pipeline_trace[3].status = "RUNNING"
            repo.save_recipe(recipe)

            polly_count = 0
            try:
                for step in recipe.steps:
                    narration = (
                        f"Step {step.step_number}: {step.title}. {step.instruction} "
                        f"{recipe.storyteller_name}'s tip: {step.dadi_tip}"
                    )
                    mp3_bytes = synthesize_voice_guide_mp3(narration)
                    if mp3_bytes:
                        audio_key = f"compiled/{recipe_id}/step_{step.step_number:02d}.mp3"
                        repo.put_media_bytes(audio_key, mp3_bytes, content_type="audio/mpeg")
                        step.voice_audio_key = audio_key
                        polly_count += 1
                recipe.pipeline_trace[3].status = "DONE"
                recipe.pipeline_trace[3].detail = f"Synthesized {polly_count} neural Kajal voice guides."
            except Exception as polly_exc:
                # Non-fatal: Web Speech API gracefully falls back on browser if Polly IAM isn't active yet
                recipe.pipeline_trace[3].status = "SKIPPED"
                recipe.pipeline_trace[3].detail = f"Browser TTS active (Polly skipped: {str(polly_exc)[:80]})"
            recipe.pipeline_trace[3].duration_ms = int((time.perf_counter() - t3) * 1000)

            recipe.status = "READY"
            repo.save_recipe(recipe)
            return recipe

        except Exception as exc:
            recipe.status = "FAILED"
            recipe.error_message = str(exc)
            for stage in recipe.pipeline_trace:
                if stage.status == "RUNNING":
                    stage.status = "FAILED"
                    stage.detail = str(exc)[:180]
            repo.save_recipe(recipe)
            raise
