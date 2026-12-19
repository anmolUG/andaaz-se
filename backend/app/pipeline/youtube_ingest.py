from __future__ import annotations
from pathlib import Path
import re
from urllib.parse import parse_qs, urlparse
import yt_dlp

from app.models.schemas import TranscriptWord


def _extract_youtube_id(url: str) -> str | None:
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if "youtu.be" in host:
        vid = parsed.path.lstrip("/").split("/")[0]
        return vid or None
    if "youtube.com" in host:
        qs = parse_qs(parsed.query)
        if "v" in qs and qs["v"]:
            return qs["v"][0]
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= 2 and parts[0] in ("shorts", "embed", "live"):
            return parts[1]
    return None


def _try_fast_youtube_captions(video_id: str | None) -> tuple[str, list[TranscriptWord]]:
    """
    Non-fatal attempt to pull existing YouTube transcript segments.
    If YouTube rate-limits (HTTP 429) or captions are disabled, returns empty
    so the audio pipeline automatically transcribes the MP4 audio via Whisper!
    """
    if not video_id:
        return "", []
    try:
        from youtube_transcript_api import YouTubeTranscriptApi

        ytt = YouTubeTranscriptApi()
        if hasattr(ytt, "fetch"):
            fetched = ytt.fetch(video_id, languages=["hi", "en", "en-IN", "hi-IN"])
            entries = [
                {
                    "text": getattr(s, "text", ""),
                    "start": getattr(s, "start", 0.0),
                    "duration": getattr(s, "duration", 1.5),
                }
                for s in fetched
            ]
        else:
            entries = YouTubeTranscriptApi.get_transcript(  # type: ignore[attr-defined]
                video_id, languages=["hi", "en", "en-IN", "hi-IN"]
            )

        words: list[TranscriptWord] = []
        full_tokens: list[str] = []
        for item in entries:
            txt = str(item.get("text") or "").replace("\n", " ").strip()
            if not txt:
                continue
            toks = [t for t in re.split(r"\s+", txt) if t]
            if not toks:
                continue
            full_tokens.extend(toks)
            start_s = float(item.get("start") or 0.0)
            dur_s = max(0.3, float(item.get("duration") or 1.5))
            per_tok = dur_s / len(toks)
            for idx, tok in enumerate(toks):
                st = round(start_s + idx * per_tok, 2)
                en = round(st + min(0.45, per_tok), 2)
                words.append(TranscriptWord(word=tok, start_sec=st, end_sec=en, confidence=0.95))
        return " ".join(full_tokens), words
    except Exception:
        return "", []


def download_youtube_clip(url: str, dest_dir: Path, max_duration_sec: int = 420) -> dict:
    """
    Downloads a compact MP4 from YouTube using multi-client fallback profiles
    ('android_vr' / progressive format 18 -> 'ios' -> 'default') to avoid YouTube DASH HTTP 403 errors.
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    out_tmpl = str(dest_dir / "yt_source.%(ext)s")

    attempt_profiles = [
        {
            # Works for BOTH 16:9 landscape (<=480p) AND 9:16 vertical Shorts (<=854px tall)!
            "format": (
                "bestvideo[height<=480]+bestaudio/"
                "bestvideo[width<=480]+bestaudio/"
                "best[height<=720]/"
                "bestvideo[height<=854]+bestaudio/"
                "best"
            ),
        },
        {
            "format": "best",
        },
        {
            "format": "bestvideo+bestaudio/best",
            "extractor_args": {"youtube": {"player_client": ["web", "mweb", "ios"]}},
        },
    ]

    info = None
    last_err: Exception | None = None
    for profile in attempt_profiles:
        # Clean partial files from any prior failed profile
        for partial in dest_dir.glob("yt_source*"):
            partial.unlink(missing_ok=True)

        ydl_opts = {
            **profile,
            "merge_output_format": "mp4",
            "outtmpl": out_tmpl,
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "no_color": True,
            "cachedir": False,
            "retries": 3,
            "fragment_retries": 3,
            "writesubtitles": False,
            "writeautomaticsub": False,
        }
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                break
        except Exception as exc:
            last_err = exc
            continue

    if info is None:
        clean_err = re.sub(r"\x1b\[[0-9;]*m", "", str(last_err))
        if "429" in clean_err or "not a bot" in clean_err.lower() or "reloaded" in clean_err.lower():
            raise RuntimeError(
                "YouTube temporarily rate-limited automated downloads on your network. "
                "Switch to the 'Upload / Record Video' tab to upload an MP4 or phone video directly."
            )
        raise RuntimeError("Could not import that YouTube link. Please upload an MP4/MOV video file directly.")

    duration = float(info.get("duration") or 0.0)
    if duration > max_duration_sec:
        raise ValueError(
            f"YouTube video is {int(duration)}s long; please use a clip under {max_duration_sec // 60} minutes."
        )
    raw_title = str(info.get("title") or "Home Cooking Recipe")
    # Strip YouTube SEO pipe/hashtag suffixes (e.g. 'Dish Name | Recipe | Channel')
    clean_parts = [p.strip() for p in re.split(r"\||#", raw_title) if p.strip()]
    # Prefer the first concise English or clean segment
    title = clean_parts[0] if clean_parts else raw_title
    if len(clean_parts) >= 2 and re.search(r"[\u0900-\u097F]", clean_parts[0]) and re.search(r"[A-Za-z]", clean_parts[1]):
        title = clean_parts[1]
    title = title[:64].strip()
    uploader = str(info.get("uploader") or "Family Kitchen")
    vid_id = str(info.get("id") or "") or _extract_youtube_id(url)

    mp4_candidates = list(dest_dir.glob("yt_source*.mp4"))
    if not mp4_candidates:
        any_video = [
            p for p in dest_dir.glob("yt_source*") if p.suffix.lower() in (".mp4", ".webm", ".mkv", ".mov")
        ]
        if not any_video:
            raise FileNotFoundError("yt-dlp did not produce a video file.")
        video_file = any_video[0]
    else:
        video_file = mp4_candidates[0]

    caption_text, caption_words = _try_fast_youtube_captions(vid_id)

    return {
        "video_path": video_file,
        "title": title,
        "uploader": uploader,
        "duration_sec": duration,
        "caption_text": caption_text,
        "caption_words": caption_words,
    }
