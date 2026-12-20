from __future__ import annotations
import json
from pathlib import Path
import subprocess
import time
import urllib.request
import uuid
import boto3
from app.config import settings
from app.models.schemas import TranscriptWord

_WHISPER_MODEL = None


def _get_whisper_model():
    global _WHISPER_MODEL
    if _WHISPER_MODEL is None:
        from faster_whisper import WhisperModel

        _WHISPER_MODEL = WhisperModel("base", device="cpu", compute_type="int8")
    return _WHISPER_MODEL


def _load_wav_16k_float32(wav_path: Path):
    """Loads a 16kHz mono s16le WAV into a 1D float32 numpy array without PyAV container overhead."""
    import wave
    import numpy as np

    with wave.open(str(wav_path), "rb") as wf:
        pcm_bytes = wf.readframes(wf.getnframes())
    if not pcm_bytes:
        return np.zeros(0, dtype=np.float32)
    return np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0


def transcribe_local_video_whisper(video_path: Path, work_dir: Path) -> tuple[str, list[TranscriptWord]]:
    """
    Extracts 16kHz mono WAV via FFmpeg and transcribes Hinglish/Hindi/English with word-level timestamps:
    1. Uses `whisper-large-v3-turbo` (~1.2s, superior Indian Hinglish culinary accuracy) if `GROQ_API_KEY` is configured.
    2. Falls back seamlessly to local CPU `faster-whisper` (`int8`) directly on PCM float32 samples (no PyAV dependency issues).
    """
    wav_path = work_dir / "speech_16k.wav"
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(video_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(wav_path),
    ]
    subprocess.run(cmd, capture_output=True, check=True)

    # 1. Fast, high-accuracy Whisper Large v3 Turbo for Hinglish speech (< 24 MB WAV)
    if settings.groq_api_key.strip() and wav_path.exists() and wav_path.stat().st_size < 24 * 1024 * 1024:
        try:
            from openai import OpenAI

            g_client = OpenAI(
                api_key=settings.groq_api_key.strip(),
                base_url="https://api.groq.com/openai/v1",
                timeout=30.0,
            )
            with wav_path.open("rb") as audio_f:
                resp = g_client.audio.transcriptions.create(
                    file=("speech_16k.wav", audio_f),
                    model="whisper-large-v3-turbo",
                    response_format="verbose_json",
                    timestamp_granularities=["word", "segment"],
                )
            full_txt = (getattr(resp, "text", "") or "").strip()
            raw_words = getattr(resp, "words", None) or []
            parsed_words: list[TranscriptWord] = []
            for rw in raw_words:
                w_str = (rw.get("word") if isinstance(rw, dict) else getattr(rw, "word", "")) or ""
                w_str = str(w_str).strip()
                if not w_str:
                    continue
                st = float((rw.get("start") if isinstance(rw, dict) else getattr(rw, "start", 0.0)) or 0.0)
                en = float((rw.get("end") if isinstance(rw, dict) else getattr(rw, "end", st + 0.25)) or (st + 0.25))
                parsed_words.append(
                    TranscriptWord(word=w_str, start_sec=round(st, 2), end_sec=round(en, 2), confidence=0.97)
                )
            if full_txt:
                return full_txt, parsed_words
        except Exception:
            pass

    # 2. Local CPU int8 faster-whisper fallback (pass float32 numpy array directly to bypass PyAV open() version mismatch)
    audio_np = _load_wav_16k_float32(wav_path)
    if audio_np.size == 0:
        return "", []

    model = _get_whisper_model()
    segments, _info = model.transcribe(
        audio_np,
        beam_size=2,
        word_timestamps=True,
        vad_filter=True,
    )

    words: list[TranscriptWord] = []
    text_parts: list[str] = []
    for seg in segments:
        seg_txt = (seg.text or "").strip()
        if seg_txt:
            text_parts.append(seg_txt)
        if seg.words:
            for w in seg.words:
                tok = (w.word or "").strip()
                if not tok:
                    continue
                words.append(
                    TranscriptWord(
                        word=tok,
                        start_sec=round(float(w.start), 2),
                        end_sec=round(float(w.end), 2),
                        confidence=round(float(getattr(w, "probability", 0.92)), 3),
                    )
                )

    return " ".join(text_parts).strip(), words


def start_transcribe_job(s3_media_uri: str, recipe_id: str, media_format: str = "mp4") -> str:
    """Starts an Amazon Transcribe job configured for bilingual Indian Hinglish (hi-IN + en-IN)."""
    client = boto3.client("transcribe", region_name=settings.aws_region)
    job_name = f"andaaz-se-{recipe_id}-{uuid.uuid4().hex[:6]}"
    client.start_transcription_job(
        TranscriptionJobName=job_name,
        Media={"MediaFileUri": s3_media_uri},
        MediaFormat=media_format,
        IdentifyMultipleLanguages=True,
        LanguageOptions=["hi-IN", "en-IN"],
    )
    return job_name


def check_transcribe_job(job_name: str) -> dict:
    """Checks status of an Amazon Transcribe job (used by Step Functions Wait/Choice loop)."""
    client = boto3.client("transcribe", region_name=settings.aws_region)
    resp = client.get_transcription_job(TranscriptionJobName=job_name)
    job = resp["TranscriptionJob"]
    status = job["TranscriptionJobStatus"]
    result = {"job_name": job_name, "status": status}
    if status == "COMPLETED":
        result["transcript_uri"] = job["Transcript"]["TranscriptFileUri"]
    elif status == "FAILED":
        result["error"] = job.get("FailureReason", "Unknown Transcribe error")
    return result


def parse_transcribe_uri(transcript_uri: str) -> tuple[str, list[TranscriptWord]]:
    """Downloads and parses word-level timestamps from Amazon Transcribe JSON output."""
    with urllib.request.urlopen(transcript_uri, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))

    results = payload.get("results", {})
    transcripts = results.get("transcripts", [])
    full_text = transcripts[0].get("transcript", "") if transcripts else ""

    words: list[TranscriptWord] = []
    last_end = 0.0
    for item in results.get("items", []):
        alts = item.get("alternatives", [{}])
        content = alts[0].get("content", "")
        conf = float(alts[0].get("confidence", 0.95) or 0.95)
        if item.get("type") == "pronunciation":
            start_s = float(item.get("start_time", last_end))
            end_s = float(item.get("end_time", start_s + 0.25))
            last_end = end_s
            words.append(
                TranscriptWord(
                    word=content,
                    start_sec=round(start_s, 2),
                    end_sec=round(end_s, 2),
                    confidence=round(conf, 3),
                )
            )
        elif item.get("type") == "punctuation" and words:
            words[-1].word += content

    return full_text, words


def transcribe_video_blocking(
    s3_media_uri: str,
    recipe_id: str,
    media_format: str = "mp4",
    timeout_sec: int = 180,
) -> tuple[str, list[TranscriptWord]]:
    """Convenience wrapper for Amazon Transcribe execution."""
    job_name = start_transcribe_job(s3_media_uri, recipe_id, media_format=media_format)
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        info = check_transcribe_job(job_name)
        if info["status"] == "COMPLETED":
            return parse_transcribe_uri(info["transcript_uri"])
        if info["status"] == "FAILED":
            raise RuntimeError(f"Amazon Transcribe failed: {info.get('error')}")
        time.sleep(3.0)
    raise TimeoutError(f"Amazon Transcribe job {job_name} timed out after {timeout_sec}s")
