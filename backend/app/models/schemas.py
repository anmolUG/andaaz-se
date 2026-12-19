from __future__ import annotations
from typing import Literal, Optional
from pydantic import BaseModel, Field


class TranscriptWord(BaseModel):
    word: str
    start_sec: float
    end_sec: float
    confidence: float = 0.99


class DetectedCue(BaseModel):
    cue_id: str
    cue_type: Literal["MEASURE_CUE", "SENSORY_CUE", "ACTION_ANCHOR"]
    trigger_phrase: str
    context_transcript: str
    timestamp_sec: float
    window_start_sec: float
    window_end_sec: float
    burst_strip_key: Optional[str] = None
    peak_frame_key: Optional[str] = None
    burst_strip_url: Optional[str] = None
    peak_frame_url: Optional[str] = None


class CalibratedIngredient(BaseModel):
    id: str
    name: str
    hindi_name: str = ""
    verbatim_quote: str
    timestamp_sec: float
    metric_quantity: str
    kitchen_friendly: str
    utensil_anchor: str
    visual_reasoning: str
    confidence: Literal["High", "Medium"] = "High"
    evidence_strip_key: Optional[str] = None
    evidence_frame_key: Optional[str] = None
    evidence_strip_url: Optional[str] = None
    evidence_frame_url: Optional[str] = None


class SensoryCheckpoint(BaseModel):
    id: str
    step_number: int
    title: str
    timestamp_sec: float
    verbatim_cue: str
    visual_signature: str
    what_to_avoid: str
    color_palette_hex: list[str] = Field(default_factory=list)
    reference_frame_key: Optional[str] = None
    reference_frame_url: Optional[str] = None


class RecipeStep(BaseModel):
    step_number: int
    title: str
    start_sec: float
    end_sec: float
    instruction: str
    dadi_tip: str
    duration_estimate_min: float = 3.0
    flame_level: Literal["Low", "Medium-Low", "Medium", "High"] = "Medium"
    voice_audio_key: Optional[str] = None
    voice_audio_url: Optional[str] = None
    checkpoint_id: Optional[str] = None


class PipelineStageTrace(BaseModel):
    stage: str
    aws_service: str
    status: Literal["PENDING", "RUNNING", "DONE", "SKIPPED", "FAILED"]
    duration_ms: Optional[int] = None
    detail: str = ""


class CompiledRecipe(BaseModel):
    recipe_id: str
    title: str
    subtitle: str = ""
    storyteller_name: str = "Dadi"
    region_style: str = "North Indian Winter Kitchen"
    winter_occasion: str = "December Foggy Evenings"
    servings: int = 4
    total_time_min: int = 40
    is_featured: bool = False
    video_key: Optional[str] = None
    video_url: Optional[str] = None
    duration_sec: float = 60.0
    status: Literal[
        "QUEUED",
        "TRANSCRIBING",
        "EXTRACTING_BURSTS",
        "CALIBRATING_AGENT",
        "SYNTHESIZING_VOICE",
        "READY",
        "FAILED",
    ] = "QUEUED"
    error_message: Optional[str] = None
    pipeline_trace: list[PipelineStageTrace] = Field(default_factory=list)
    transcript_full: str = ""
    detected_cues: list[DetectedCue] = Field(default_factory=list)
    ingredients: list[CalibratedIngredient] = Field(default_factory=list)
    sensory_checkpoints: list[SensoryCheckpoint] = Field(default_factory=list)
    steps: list[RecipeStep] = Field(default_factory=list)
    created_at: str = ""


class PanVerifyResult(BaseModel):
    verdict: Literal["READY", "ALMOST_THERE", "NEEDS_MORE_TIME", "WATCH_HEAT"]
    match_score: int = Field(ge=0, le=100)
    headline: str
    visual_observations: list[str]
    next_action: str
    estimated_minutes_left: float = 0.0
    voice_feedback_text: str = ""
    voice_feedback_url: Optional[str] = None
