from __future__ import annotations
from pathlib import Path
import tempfile
from fastapi.testclient import TestClient

from app.main import app
from app.models.schemas import DetectedCue, TranscriptWord
from app.pipeline.cue_detector import detect_multimodal_cues
from app.pipeline.ffmpeg_bursts import build_cue_burst_artifacts, probe_video_duration
from app.pipeline.orchestrator import synthesize_words_from_text


def test_hinglish_and_devanagari_cue_detection():
    text = (
        "Pehle gajar ka paani sookhne do jab gehra laal rang dikhe "
        "tab andaaz se थोड़ा सा desi ghee daalo aur ek कटोरी doodh मिलाओ"
    )
    words = synthesize_words_from_text(text, duration_sec=32.0)
    cues = detect_multimodal_cues(words, video_duration_sec=32.0)

    assert len(cues) >= 3
    cue_types = {c.cue_type for c in cues}
    assert "SENSORY_CUE" in cue_types
    assert "MEASURE_CUE" in cue_types
    for c in cues:
        assert 0.0 <= c.window_start_sec < c.window_end_sec


def test_ffmpeg_filmstrip_extraction_on_demo_video():
    sample_mp4 = Path(__file__).resolve().parent.parent.parent / "sample_media" / "gajar_halwa_demo.mp4"
    if not sample_mp4.exists():
        return
    dur = probe_video_duration(sample_mp4)
    assert dur >= 30.0

    cue = DetectedCue(
        cue_id="cue_test",
        cue_type="MEASURE_CUE",
        trigger_phrase="andaaz se thoda sa ghee",
        context_transcript="tab andaaz se thoda sa desi ghee daal ke bhuno",
        timestamp_sec=12.4,
        window_start_sec=11.2,
        window_end_sec=15.2,
    )
    with tempfile.TemporaryDirectory() as tmp:
        strip_path, peak_path = build_cue_burst_artifacts(sample_mp4, cue, Path(tmp))
        assert strip_path.exists() and strip_path.stat().st_size > 15_000
        assert peak_path.exists() and peak_path.stat().st_size > 5_000


def test_api_health_and_featured_recipes():
    client = TestClient(app)
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["agent_framework"] == "AWS Strands Agents"

    recs = client.get("/api/recipes")
    assert recs.status_code == 200
    data = recs.json()
    assert len(data) >= 2
    gajar = next(r for r in data if r["recipe_id"] == "featured-gajar-halwa")
    assert len(gajar["ingredients"]) == 5
    assert len(gajar["sensory_checkpoints"]) == 3
