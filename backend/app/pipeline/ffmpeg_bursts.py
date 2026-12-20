from __future__ import annotations
import json
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from app.models.schemas import DetectedCue


def has_video_stream(media_path: Path) -> bool:
    """Returns True if the media file contains a real video track, False for voice-only recordings."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=codec_type",
        "-of",
        "json",
        str(media_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode == 0 and proc.stdout:
        try:
            streams = json.loads(proc.stdout).get("streams") or []
            return len(streams) > 0
        except json.JSONDecodeError:
            pass
    return False


def probe_video_duration(video_path: Path) -> float:
    """Returns exact media duration in seconds using ffprobe, with stream-decode fallback for browser WebM blobs."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(video_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode == 0 and proc.stdout:
        try:
            data = json.loads(proc.stdout)
            dur = float(data["format"]["duration"])
            if dur > 0.2:
                return round(dur, 2)
        except (KeyError, ValueError, TypeError, json.JSONDecodeError):
            pass

    # Browser MediaRecorder WebM files omit container header duration ("N/A"); probe real stream end via ffmpeg null sink
    import re

    null_cmd = ["ffmpeg", "-hide_banner", "-i", str(video_path), "-vn", "-f", "null", "-"]
    nproc = subprocess.run(null_cmd, capture_output=True, text=True, check=False)
    matches = re.findall(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)", nproc.stderr or "")
    if matches:
        hh, mm, ss = matches[-1]
        total = int(hh) * 3600 + int(mm) * 60 + float(ss)
        if total > 0.2:
            return round(total, 2)
    return 30.0


def extract_single_frame(video_path: Path, timestamp_sec: float, out_path: Path, max_width: int = 960) -> Path:
    """Extracts a sharp JPEG frame at timestamp_sec via fast input seeking."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    safe_ts = max(0.0, timestamp_sec)
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        f"{safe_ts:.2f}",
        "-i",
        str(video_path),
        "-frames:v",
        "1",
        "-vf",
        f"scale='min({max_width},iw)':-2",
        "-q:v",
        "3",
        str(out_path),
    ]
    subprocess.run(cmd, capture_output=True, check=False)
    if not out_path.exists():
        # Fallback placeholder if timestamp slightly exceeds stream end
        img = Image.new("RGB", (640, 360), color=(43, 29, 22))
        img.save(out_path, "JPEG", quality=85)
    return out_path


def build_cue_burst_artifacts(
    video_path: Path,
    cue: DetectedCue,
    work_dir: Path,
    num_frames: int = 6,
) -> tuple[Path, Path]:
    """
    Extracts a 6-frame temporal burst around a detected verbal cue (e.g. 'thoda sa ghee')
    and composites an annotated 3x2 Multimodal Filmstrip Contact Sheet + Peak Action Frame.
    This lets Amazon Nova Pro measure pour duration, ladle fill ratio, and texture change in one pass.
    """
    cue_dir = work_dir / cue.cue_id
    cue_dir.mkdir(parents=True, exist_ok=True)

    span = max(0.6, cue.window_end_sec - cue.window_start_sec)
    step = span / max(1, num_frames - 1)
    timestamps = [round(cue.window_start_sec + i * step, 2) for i in range(num_frames)]

    extracted_frames: list[tuple[float, Image.Image]] = []
    for idx, ts in enumerate(timestamps):
        frame_file = cue_dir / f"f_{idx:02d}.jpg"
        extract_single_frame(video_path, ts, frame_file, max_width=640)
        with Image.open(frame_file) as im:
            extracted_frames.append((ts, im.convert("RGB").copy()))

    # Also extract a high-resolution peak frame slightly after verbal onset (+0.45s captures peak pour/gesture)
    peak_ts = min(cue.window_end_sec, cue.timestamp_sec + 0.45)
    peak_path = work_dir / f"{cue.cue_id}_peak.jpg"
    extract_single_frame(video_path, peak_ts, peak_path, max_width=960)

    # Compose 3x2 filmstrip contact sheet (3 columns x 2 rows)
    tile_w, tile_h = 420, 248
    header_h = 46
    cols, rows = 3, 2
    pad = 8
    canvas_w = cols * tile_w + (cols + 1) * pad
    canvas_h = header_h + rows * tile_h + (rows + 1) * pad

    canvas = Image.new("RGB", (canvas_w, canvas_h), color=(28, 18, 13))
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()

    # Header banner showing cue metadata for multimodal LLM grounding
    badge_color = (200, 75, 36) if cue.cue_type == "MEASURE_CUE" else (61, 107, 79)
    draw.rectangle([(0, 0), (canvas_w, header_h - 4)], fill=badge_color)
    header_text = (
        f"[{cue.cue_id.upper()} | {cue.cue_type}] @ {cue.timestamp_sec:.2f}s — "
        f"Trigger: {cue.trigger_phrase[:58]}"
    )
    draw.text((14, 14), header_text, fill=(253, 249, 241), font=font)

    for idx, (ts, frame_im) in enumerate(extracted_frames[: cols * rows]):
        r, c = divmod(idx, cols)
        x0 = pad + c * (tile_w + pad)
        y0 = header_h + pad + r * (tile_h + pad)

        resized = frame_im.resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        canvas.paste(resized, (x0, y0))

        # Highlight border if closest to verbal cue timestamp
        is_peak = abs(ts - peak_ts) <= (step * 0.65)
        border_col = (234, 154, 40) if is_peak else (90, 68, 54)
        draw.rectangle([(x0, y0), (x0 + tile_w - 1, y0 + tile_h - 1)], outline=border_col, width=3 if is_peak else 1)

        # Timestamp pill in bottom-left of tile
        pill_label = f"{'★ ' if is_peak else ''}t={ts:05.2f}s (#{idx + 1})"
        draw.rectangle([(x0 + 6, y0 + tile_h - 26), (x0 + 142, y0 + tile_h - 6)], fill=(20, 12, 8))
        draw.text((x0 + 12, y0 + tile_h - 21), pill_label, fill=(255, 224, 160) if is_peak else (240, 232, 220), font=font)

    strip_path = work_dir / f"{cue.cue_id}_strip.jpg"
    canvas.save(strip_path, "JPEG", quality=88)
    return strip_path, peak_path
