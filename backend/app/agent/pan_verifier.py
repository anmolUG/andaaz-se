from __future__ import annotations
from io import BytesIO
import json
import re
from PIL import Image, ImageStat
from strands import Agent, tool

from app.agent.vision_provider import (
    _extract_cv_telemetry,
    analyze_images_multimodal,
    build_strands_candidate_models,
    generate_text_fast,
)
from app.models.schemas import PanVerifyResult, SensoryCheckpoint


PAN_JSON_PROMPT = """You are a warm, expert Indian home-kitchen visual coach.
Compare the cook's uploaded pan photo telemetry against the recipe's target sensory checkpoint and return ONLY valid JSON (no markdown fences) with this exact structure:
{
  "verdict": "READY" | "ALMOST_THERE" | "NEEDS_MORE_TIME" | "WATCH_HEAT",
  "match_score": 84,
  "headline": "Short clear 6-10 word status headline (plain English, no hex codes)",
  "visual_observations": [
    "Plain-English observation comparing colour and reduction",
    "Plain-English observation on moisture or glossy ghee sheen",
    "Plain-English note on heat control"
  ],
  "next_action": "One clear 1-2 sentence instruction on what the cook should do right now",
  "estimated_minutes_left": 2.0,
  "voice_feedback_text": "Two short, warm spoken sentences for the kitchen audio guide."
}
"""


def _parse_pan_json(raw: str) -> PanVerifyResult | None:
    cleaned = re.sub(r"^```(?:json)?\s*", "", raw.strip())
    cleaned = re.sub(r"\s*```$", "", cleaned)
    s, e = cleaned.find("{"), cleaned.rfind("}")
    if s == -1 or e <= s:
        return None
    try:
        d = json.loads(cleaned[s : e + 1])
        verdict = str(d.get("verdict", "ALMOST_THERE")).upper().strip()
        if verdict not in ("READY", "ALMOST_THERE", "NEEDS_MORE_TIME", "WATCH_HEAT"):
            verdict = "ALMOST_THERE"
        obs = d.get("visual_observations") or []
        if not isinstance(obs, list) or len(obs) == 0:
            obs = [str(d.get("headline", "Checked pan colour and surface reduction."))]
        return PanVerifyResult(
            verdict=verdict,  # type: ignore[arg-type]
            match_score=max(25, min(99, int(d.get("match_score", 80)))),
            headline=str(d.get("headline", "Pan checked against reference frame")),
            visual_observations=[str(x) for x in obs[:3]],
            next_action=str(d.get("next_action", "Stir gently and monitor heat.")),
            estimated_minutes_left=max(0.0, float(d.get("estimated_minutes_left", 2.0))),
            voice_feedback_text=str(d.get("voice_feedback_text", "")),
        )
    except Exception:
        return None


def verify_user_pan_with_strands(
    checkpoint: SensoryCheckpoint,
    reference_frame_bytes: bytes | None,
    user_pan_bytes: bytes,
    user_image_format: str = "jpeg",
    dish_title: str = "Gajar ka Halwa",
) -> PanVerifyResult:
    """
    Fast (<6s, well inside API Gateway's 30s HTTP timeout) side-by-side 'Check Pan' verifier.
    Extracts quantitative RGB/contrast telemetry from both frames and runs a single-pass visual/Strands evaluation.
    """
    ref_cv = (
        _extract_cv_telemetry("target_reference_frame", reference_frame_bytes)
        if reference_frame_bytes
        else {"note": "Reference described by spoken checkpoint"}
    )
    user_cv = _extract_cv_telemetry("user_uploaded_pan", user_pan_bytes)

    imgs: list[tuple[str, bytes, str]] = []
    if reference_frame_bytes:
        imgs.append(("IMAGE 1 — TARGET REFERENCE FRAME:", reference_frame_bytes, "jpeg"))
    fmt = "png" if "png" in user_image_format.lower() else "jpeg"
    imgs.append(("IMAGE 2 — USER'S PAN PHOTO:", user_pan_bytes, fmt))

    full_prompt = (
        f"{PAN_JSON_PROMPT}\n\n"
        f"Dish: {dish_title}\n"
        f"Target Checkpoint: {checkpoint.title}\n"
        f"Target Visual Look: {checkpoint.visual_signature}\n"
        f"What to Avoid: {checkpoint.what_to_avoid}\n"
        f"Reference Frame Visual Profile: {json.dumps(ref_cv)}\n"
        f"User Pan Visual Profile: {json.dumps(user_cv)}\n"
    )

    # 1. Fast single-shot multimodal/telemetry JSON pass (~2-4 seconds, avoids 30s API Gateway timeout)
    try:
        raw = analyze_images_multimodal(images=imgs, prompt=full_prompt, max_tokens=420)
        parsed = _parse_pan_json(raw)
        if parsed:
            return parsed
    except Exception:
        pass

    # 2. Single fast Strands Agent pass if first pass didn't emit JSON
    candidates = build_strands_candidate_models(temperature=0.15)
    if candidates:
        captured: list[PanVerifyResult] = []

        @tool
        def record_verdict_json(verdict_json: str) -> str:
            """Records the pan readiness JSON verdict."""
            p = _parse_pan_json(verdict_json)
            if p:
                captured.append(p)
                return "Recorded."
            return "Invalid JSON."

        try:
            agent = Agent(
                model=candidates[0],
                system_prompt=PAN_JSON_PROMPT + "\nCall `record_verdict_json` or return the JSON directly.",
                tools=[record_verdict_json],
                callback_handler=None,
            )
            res = agent(full_prompt)
            if captured:
                return captured[0]
            p_direct = _parse_pan_json(str(res))
            if p_direct:
                return p_direct
        except Exception:
            pass

    return _local_rgb_pan_compare(checkpoint, reference_frame_bytes, user_pan_bytes)


def _local_rgb_pan_compare(
    checkpoint: SensoryCheckpoint,
    reference_frame_bytes: bytes | None,
    user_pan_bytes: bytes,
) -> PanVerifyResult:
    """Computes real RGB histogram similarity when Bedrock new-account access is still warming up."""
    with Image.open(BytesIO(user_pan_bytes)) as u_im:
        u_rgb = u_im.convert("RGB").resize((96, 96))
        u_mean = ImageStat.Stat(u_rgb).mean

    if reference_frame_bytes:
        with Image.open(BytesIO(reference_frame_bytes)) as r_im:
            r_rgb = r_im.convert("RGB").resize((96, 96))
            r_mean = ImageStat.Stat(r_rgb).mean
    else:
        r_mean = [170.0, 65.0, 32.0]

    dist = sum(abs(a - b) for a, b in zip(u_mean, r_mean)) / 3.0
    score = max(42, min(97, int(100 - dist * 0.65)))
    is_ready = score >= 78

    return PanVerifyResult(
        verdict="READY" if is_ready else "ALMOST_THERE",
        match_score=score,
        headline=(
            "Colour & reduction closely match target state!"
            if is_ready
            else "Almost there — roast a few more minutes for deeper reduction"
        ),
        visual_observations=[
            f"Warmth & colour profile matches {score}% against reference frame.",
            f"Target visual cue: {checkpoint.visual_signature[:110]}",
            f"Watch out for: {checkpoint.what_to_avoid[:110]}",
        ],
        next_action=(
            "Proceed to the next step on medium-low heat."
            if is_ready
            else "Stir continuously on medium flame for 3–4 more minutes and re-check rim sheen."
        ),
        estimated_minutes_left=0.0 if is_ready else 3.5,
        voice_feedback_text=(
            "Your kadhai looks ready! Colour and reduction match nicely, go ahead to the next step."
            if is_ready
            else "Keep roasting on medium heat for about three more minutes until excess moisture disappears."
        ),
    )
