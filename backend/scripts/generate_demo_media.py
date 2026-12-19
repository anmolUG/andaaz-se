"""
Generates realistic animated top-down winter kadhai cooking videos via Pillow + FFmpeg,
then runs Andaaz Se's real `build_cue_burst_artifacts` FFmpeg 6-frame filmstrip pipeline
so the featured demo recipes have playable MP4 videos, annotated 3x2 filmstrips,
peak sensory checkpoint frames, and sample 'Check My Kadhai' test photos.
"""
from __future__ import annotations
import math
import subprocess
import sys
import tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.pipeline.ffmpeg_bursts import build_cue_burst_artifacts  # noqa: E402
from app.storage.repository import repo  # noqa: E402
from app.storage.seed_recipes import (  # noqa: E402
    build_featured_gajar_halwa,
    build_featured_pahadi_kadha,
    ensure_seed_recipes,
)


def _lerp_color(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def _draw_gajar_frame(t: float, width: int = 800, height: int = 450) -> Image.Image:
    img = Image.new("RGB", (width, height), (34, 22, 16))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()

    cx, cy = width // 2, height // 2 + 8
    # Kitchen counter slate & warm brass rim kadhai
    draw.ellipse([(cx - 195, cy - 175), (cx + 195, cy + 175)], fill=(92, 68, 44), outline=(212, 158, 74), width=7)
    draw.ellipse([(cx - 175, cy - 155), (cx + 175, cy + 155)], fill=(36, 28, 25))

    # Color progression across 36s cooking phases
    if t < 10.5:
        p = t / 10.5
        base_col = _lerp_color((232, 98, 62), (182, 55, 30), p)
        radius = int(156 - 20 * p)
        stage_label = "Phase 1: Dry-Sweating Winter Red Carrots (Evaporating Raw Juice)"
    elif t < 17.5:
        p = (t - 10.5) / 7.0
        base_col = _lerp_color((182, 55, 30), (165, 48, 22), p)
        radius = 136
        stage_label = "Phase 2: 'Andaaz se thoda sa Desi Ghee' (45 ml Karchi Pour & Bhunaai)"
    elif t < 24.8:
        p = (t - 17.5) / 7.3
        base_col = _lerp_color((235, 198, 165), (200, 75, 36), p)
        radius = 144
        stage_label = "Phase 3: 'Itna Full-Cream Doodh' (500 ml Simmer to Rabdi Daana)"
    else:
        p = (t - 24.8) / 11.2
        base_col = _lerp_color((195, 70, 32), (138, 36, 14), p)
        radius = 132
        stage_label = "Phase 4: 'Chhoti Katori Shakkar' & Rim Ghee Separation"

    # Glossy rim ghee ring in final phase
    if t >= 29.0:
        draw.ellipse(
            [(cx - radius - 8, cy - radius + 6), (cx + radius + 8, cy + radius - 6)],
            outline=(238, 168, 45),
            width=5,
        )

    draw.ellipse([(cx - radius, cy - radius + 12), (cx + radius, cy + radius - 12)], fill=base_col)

    # Texture shreds / milk curds / nuts
    for i in range(28):
        ang = i * 0.65 + t * 0.8
        dist = 22 + (i * 19) % max(35, radius - 26)
        sx = int(cx + math.cos(ang) * dist)
        sy = int(cy + math.sin(ang) * dist * 0.84)
        shred_col = (245, 226, 196) if 18.0 <= t <= 25.0 and i % 3 == 0 else (225, 95, 48)
        draw.line([(sx - 9, sy - 4), (sx + 9, sy + 4)], fill=shred_col, width=3)

    # Visual utensil gesture overlays matching exact cue timestamps!
    if 11.4 <= t <= 14.8:
        # Steel karchi pouring golden desi ghee at cue_02 (12.4s)
        pour_prog = (t - 11.4) / 3.4
        kx = int(cx + 85 - 25 * pour_prog)
        ky = int(cy - 80)
        draw.line([(kx + 30, ky - 25), (kx + 115, ky - 95)], fill=(195, 202, 210), width=10)
        draw.ellipse([(kx - 36, ky - 28), (kx + 36, ky + 28)], fill=(175, 182, 190), outline=(230, 235, 240), width=3)
        ghee_fill = max(6, int(26 * (1.0 - pour_prog * 0.8)))
        draw.ellipse([(kx - ghee_fill, ky - ghee_fill // 2), (kx + ghee_fill, ky + ghee_fill // 2)], fill=(244, 184, 42))
        draw.polygon([(kx - 12, ky + 18), (kx + 4, ky + 18), (cx + 12, cy + 10)], fill=(248, 196, 58))

    if 18.0 <= t <= 21.4:
        # Full-cream milk pour stream at cue_03 (19.0s)
        draw.polygon([(cx + 135, cy - 125), (cx + 158, cy - 115), (cx + 22, cy), (cx - 4, cy)], fill=(252, 248, 240))

    if 24.6 <= t <= 27.6:
        # Small steel katori pouring sugar at cue_04 (25.5s)
        draw.ellipse([(cx - 145, cy - 110), (cx - 65, cy - 42)], fill=(182, 190, 198), outline=(235, 240, 245), width=3)
        draw.ellipse([(cx - 134, cy - 99), (cx - 76, cy - 53)], fill=(250, 248, 245))

    if t >= 30.8:
        # Cashew & almond slivers + cardamom scatter at cue_05 (31.8s)
        for j in range(12):
            nx = cx + int(math.cos(j * 1.1) * (35 + (j * 13) % 65))
            ny = cy + int(math.sin(j * 1.3) * (28 + (j * 11) % 52))
            draw.ellipse([(nx - 6, ny - 4), (nx + 6, ny + 4)], fill=(246, 224, 178))

    # Top banner
    draw.rectangle([(0, 0), (width, 36)], fill=(20, 12, 9))
    draw.text((14, 11), f"Surinder Dadi Kitchen Cam  |  t={t:05.2f}s  |  {stage_label}", fill=(252, 232, 198), font=font)
    return img


def _draw_kadha_frame(t: float, width: int = 800, height: int = 450) -> Image.Image:
    img = Image.new("RGB", (width, height), (28, 24, 22))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()

    cx, cy = width // 2, height // 2 + 10
    # Steel saucepan (chaidani) with handle
    draw.rectangle([(cx + 135, cy - 16), (cx + 275, cy + 16)], fill=(45, 42, 40), outline=(170, 175, 180), width=3)
    draw.ellipse([(cx - 150, cy - 142), (cx + 150, cy + 142)], fill=(168, 176, 184), outline=(222, 228, 235), width=6)
    draw.ellipse([(cx - 134, cy - 126), (cx + 134, cy + 126)], fill=(58, 48, 44))

    prog = min(1.0, t / 26.0)
    liq_col = _lerp_color((195, 172, 138), (112, 46, 18), prog)
    liq_r = int(124 - 16 * prog)
    # Upper watermark meniscus ring once reduced
    if t > 18.0:
        draw.ellipse([(cx - 124, cy - 116), (cx + 124, cy + 116)], outline=(145, 92, 52), width=2)
    draw.ellipse([(cx - liq_r, cy - liq_r + 8), (cx + liq_r, cy + liq_r - 8)], fill=liq_col)

    # Ginger fibers & peppercorns
    if t >= 6.5:
        for i in range(9):
            gx = cx + int(math.cos(i * 1.4 + t * 0.5) * (25 + i * 7))
            gy = cy + int(math.sin(i * 1.2 + t * 0.5) * (20 + i * 6))
            draw.line([(gx - 8, gy - 3), (gx + 8, gy + 4)], fill=(224, 186, 112), width=3)
            if i < 5:
                draw.ellipse([(gx + 10, gy), (gx + 16, gy + 6)], fill=(24, 20, 18))

    # Tulsi leaves & dark jaggery lump at t=15.4s
    if t >= 14.5:
        for i in range(8):
            tx = cx + int(math.cos(i * 0.9 - t * 0.4) * (32 + i * 6))
            ty = cy + int(math.sin(i * 1.1 - t * 0.4) * (28 + i * 5))
            draw.ellipse([(tx - 8, ty - 5), (tx + 8, ty + 5)], fill=(54, 108, 62))
        if t <= 19.0:
            draw.ellipse([(cx - 22, cy - 18), (cx + 18, cy + 16)], fill=(76, 34, 14))

    draw.rectangle([(0, 0), (width, 36)], fill=(18, 14, 12))
    draw.text((14, 11), f"Kamla Nani Morning Kadha  |  t={t:05.2f}s  |  50% Amber Simmer Decoction", fill=(245, 224, 186), font=font)
    return img


def _render_mp4(duration_sec: int, fps: int, frame_fn, out_mp4: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp_d:
        tmp_path = Path(tmp_d)
        total_frames = duration_sec * fps
        for idx in range(total_frames):
            t = idx / fps
            im = frame_fn(t)
            im.save(tmp_path / f"frame_{idx:04d}.jpg", "JPEG", quality=86)

        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "ffmpeg",
            "-y",
            "-framerate",
            str(fps),
            "-i",
            str(tmp_path / "frame_%04d.jpg"),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ]
        subprocess.run(cmd, capture_output=True, check=True)


def generate_all_demo_assets() -> None:
    ensure_seed_recipes()
    sample_dir = BACKEND_ROOT.parent / "sample_media"
    sample_dir.mkdir(parents=True, exist_ok=True)

    recipes_cfg = [
        (build_featured_gajar_halwa(), 36, _draw_gajar_frame, "demo/gajar"),
        (build_featured_pahadi_kadha(), 28, _draw_kadha_frame, "demo/kadha"),
    ]

    with tempfile.TemporaryDirectory() as work_str:
        work = Path(work_str)
        for rec, dur, draw_fn, prefix in recipes_cfg:
            mp4_file = sample_dir / Path(rec.video_key).name  # type: ignore[arg-type]
            print(f"[1/2] Rendering {mp4_file.name} ({dur}s @ 6fps)...")
            _render_mp4(dur, 6, draw_fn, mp4_file)
            repo.put_media_file(rec.video_key, mp4_file, content_type="video/mp4")  # type: ignore[arg-type]

            print(f"[2/2] Extracting real FFmpeg 6-frame bursts for {rec.recipe_id}...")
            for cue in rec.detected_cues:
                strip_p, peak_p = build_cue_burst_artifacts(mp4_file, cue, work / rec.recipe_id)
                strip_key = f"{prefix}/{cue.cue_id}_strip.jpg"
                peak_key = f"{prefix}/{cue.cue_id}_peak.jpg"
                repo.put_media_file(strip_key, strip_p, content_type="image/jpeg")
                repo.put_media_file(peak_key, peak_p, content_type="image/jpeg")
                cue.burst_strip_key = strip_key
                cue.peak_frame_key = peak_key

            repo.save_recipe(rec)

        # Also save two sample 'Check My Kadhai' test photos in sample_media/
        _draw_gajar_frame(3.0).save(sample_dir / "my_kadhai_still_watery.jpg", "JPEG", quality=90)
        _draw_gajar_frame(33.0).save(sample_dir / "my_kadhai_ready_glossy.jpg", "JPEG", quality=90)
        print(f"Done! Sample videos & test kadhai photos saved in: {sample_dir}")


if __name__ == "__main__":
    generate_all_demo_assets()
