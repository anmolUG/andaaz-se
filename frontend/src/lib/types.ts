export type CueType = "MEASURE_CUE" | "SENSORY_CUE" | "ACTION_ANCHOR";

export interface DetectedCue {
  cue_id: string;
  cue_type: CueType;
  trigger_phrase: string;
  context_transcript: string;
  timestamp_sec: number;
  window_start_sec: number;
  window_end_sec: number;
  burst_strip_url?: string | null;
  peak_frame_url?: string | null;
}

export interface CalibratedIngredient {
  id: string;
  name: string;
  hindi_name: string;
  verbatim_quote: string;
  timestamp_sec: number;
  metric_quantity: string;
  kitchen_friendly: string;
  utensil_anchor: string;
  visual_reasoning: string;
  confidence: "High" | "Medium";
  evidence_strip_url?: string | null;
  evidence_frame_url?: string | null;
}

export interface SensoryCheckpoint {
  id: string;
  step_number: number;
  title: string;
  timestamp_sec: number;
  verbatim_cue: string;
  visual_signature: string;
  what_to_avoid: string;
  color_palette_hex: string[];
  reference_frame_url?: string | null;
}

export interface RecipeStep {
  step_number: number;
  title: string;
  start_sec: number;
  end_sec: number;
  instruction: string;
  dadi_tip: string;
  duration_estimate_min: number;
  flame_level: "Low" | "Medium-Low" | "Medium" | "High";
  voice_audio_url?: string | null;
  checkpoint_id?: string | null;
}

export interface PipelineStageTrace {
  stage: string;
  aws_service: string;
  status: "PENDING" | "RUNNING" | "DONE" | "SKIPPED" | "FAILED";
  duration_ms?: number | null;
  detail: string;
}

export interface CompiledRecipe {
  recipe_id: string;
  title: string;
  subtitle: string;
  storyteller_name: string;
  region_style: string;
  winter_occasion: string;
  servings: number;
  total_time_min: number;
  is_featured: boolean;
  video_url?: string | null;
  duration_sec: number;
  status:
    | "QUEUED"
    | "TRANSCRIBING"
    | "EXTRACTING_BURSTS"
    | "CALIBRATING_AGENT"
    | "SYNTHESIZING_VOICE"
    | "READY"
    | "FAILED";
  error_message?: string | null;
  pipeline_trace: PipelineStageTrace[];
  transcript_full: string;
  detected_cues: DetectedCue[];
  ingredients: CalibratedIngredient[];
  sensory_checkpoints: SensoryCheckpoint[];
  steps: RecipeStep[];
  created_at: string;
}

export interface PanVerifyResult {
  verdict: "READY" | "ALMOST_THERE" | "NEEDS_MORE_TIME" | "WATCH_HEAT";
  match_score: number;
  headline: string;
  visual_observations: string[];
  next_action: string;
  estimated_minutes_left: number;
  voice_feedback_text: string;
  voice_feedback_url?: string | null;
}

export type MeasureMode = "kitchen" | "metric" | "dadi";
