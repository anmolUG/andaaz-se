"""
Multi-provider model factory for AWS Strands Agents with strict priority order:
1. PRIMARY: OpenRouter Free Tier (`OPENROUTER_API_KEY`)
2. FALLBACK (only when OpenRouter is exhausted/rate-limited): Groq Free Tier (`GROQ_API_KEY` — Llama 4 Scout Vision / Llama 3.3 70B)
3. OPTIONAL: Google Gemini (`GEMINI_API_KEY`) or Amazon Bedrock (`BedrockModel`)
"""
from __future__ import annotations
import base64
from io import BytesIO
import boto3
from openai import OpenAI
from PIL import Image, ImageChops, ImageStat
from strands.models import BedrockModel
from strands.models.gemini import GeminiModel
from strands.models.openai import OpenAIModel

from app.config import settings

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"

OPENROUTER_FREE_TOOL_MODELS = [
    "nvidia/nemotron-3.5-lightning:free",
    "openrouter/free",
]

GROQ_FALLBACK_MODELS = [
    "openai/gpt-oss-120b",
    "qwen/qwen3.8-27b",
    "openai/gpt-oss-20b",
]
_OPENROUTER_DAILY_EXHAUSTED = False


OPENROUTER_FREE_VISION_MODELS = [
    "google/gemma-4-31b-it:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "google/gemma-4-26b-a4b-it:free",
]


def active_model_label() -> str:
    if settings.openrouter_api_key.strip() and settings.groq_api_key.strip():
        return "AWS Strands + OpenRouter Free (Groq Fallback)"
    if settings.openrouter_api_key.strip():
        return "AWS Strands + OpenRouter Free"
    if settings.groq_api_key.strip():
        return f"AWS Strands + Groq ({settings.groq_model_id})"
    if settings.gemini_api_key.strip():
        return f"AWS Strands + {settings.gemini_model_id}"
    return f"AWS Strands + {settings.bedrock_model_id}"


def _extract_cv_telemetry(label: str, img_bytes: bytes) -> dict:
    with Image.open(BytesIO(img_bytes)) as raw:
        im = raw.convert("RGB")
        w, h = im.size

        small = im.resize((32, 32))
        quant = small.quantize(colors=4, method=Image.Quantize.MEDIANCUT).convert("RGB")
        cols = sorted(quant.getcolors(1100) or [], key=lambda x: x[0], reverse=True)
        hex_palette = [f"#{r:02X}{g:02X}{b:02X}" for _, (r, g, b) in cols[:3]]

        mean_rgb = [round(v, 1) for v in ImageStat.Stat(im).mean]
        stddev_rgb = [round(v, 1) for v in ImageStat.Stat(im).stddev]

        center_box = im.crop((int(w * 0.28), int(h * 0.28), int(w * 0.72), int(h * 0.72)))
        c_mean = [round(v, 1) for v in ImageStat.Stat(center_box).mean]

        telemetry: dict = {
            "image_label": label or "cooking_frame",
            "resolution": f"{w}x{h}",
            "dominant_hex_palette": hex_palette,
            "overall_mean_rgb": mean_rgb,
            "center_vessel_mean_rgb": c_mean,
            "texture_contrast_stddev": stddev_rgb,
            "warmth_red_to_blue_ratio": round((c_mean[0] + 1.0) / (c_mean[2] + 1.0), 2),
        }

        if w >= 1000 and (w / max(1, h)) >= 1.9:
            header_h = 46
            tile_w = w // 3
            tile_h = (h - header_h) // 2
            tiles: list[Image.Image] = []
            tile_rgbs: list[list[float]] = []
            for r_idx in range(2):
                for c_idx in range(3):
                    x0 = c_idx * tile_w + 10
                    y0 = header_h + r_idx * tile_h + 10
                    crop = im.crop((x0, y0, min(w, x0 + tile_w - 20), min(h, y0 + tile_h - 32))).resize((64, 40))
                    tiles.append(crop)
                    tile_rgbs.append([round(v, 1) for v in ImageStat.Stat(crop).mean])

            motion_diffs: list[float] = []
            for idx in range(1, len(tiles)):
                diff_im = ImageChops.difference(tiles[idx - 1], tiles[idx])
                diff_score = round(sum(ImageStat.Stat(diff_im).mean) / 3.0, 2)
                motion_diffs.append(diff_score)

            active_pour_tiles = sum(1 for d in motion_diffs if d > 6.5)
            telemetry["filmstrip_6_tile_mean_rgb"] = tile_rgbs
            telemetry["inter_tile_motion_deltas"] = motion_diffs
            telemetry["active_gesture_or_pour_spans"] = f"{active_pour_tiles} of 5 frame transitions show active pour/stir motion"

        return telemetry


def _make_openrouter_strands_model(model_id: str, temperature: float) -> OpenAIModel:
    return OpenAIModel(
        client_args={
            "api_key": settings.openrouter_api_key.strip(),
            "base_url": OPENROUTER_BASE_URL,
            "max_retries": 0,
            "timeout": 22.0,
            "default_headers": {
                "HTTP-Referer": "https://andaaz-se.aws.winterhack",
                "X-Title": "Andaaz Se Winter Hack",
            },
        },
        model_id=model_id,
        params={
            "temperature": temperature,
            "max_tokens": 2400,
            "extra_body": {"reasoning": {"effort": "low"}},
        },
    )


def _make_groq_strands_model(model_id: str, temperature: float) -> OpenAIModel:
    return OpenAIModel(
        client_args={
            "api_key": settings.groq_api_key.strip(),
            "base_url": GROQ_BASE_URL,
            "max_retries": 0,
            "timeout": 22.0,
        },
        model_id=model_id,
        params={"temperature": temperature, "max_tokens": 2200},
    )


def build_strands_candidate_models(temperature: float = 0.2) -> list:
    """
    Returns ordered Strands models:
    1) OpenRouter primary models FIRST (skipped immediately if daily quota is already known exhausted)
    2) Groq fallback models SECOND (openai/gpt-oss-120b -> qwen/qwen3.8-27b)
    3) Gemini / Bedrock if configured
    """
    candidates: list = []

    if settings.openrouter_api_key.strip() and not _OPENROUTER_DAILY_EXHAUSTED:
        primary = settings.openrouter_model_id.strip() or "nvidia/nemotron-3.5-lightning:free"
        ordered = [primary] + [m for m in OPENROUTER_FREE_TOOL_MODELS if m != primary]
        for m in ordered:
            candidates.append(_make_openrouter_strands_model(m, temperature))

    if settings.groq_api_key.strip():
        g_primary = settings.groq_model_id.strip() or "openai/gpt-oss-120b"
        g_ordered = [g_primary] + [m for m in GROQ_FALLBACK_MODELS if m != g_primary]
        for gm in g_ordered:
            candidates.append(_make_groq_strands_model(gm, temperature))

    if settings.gemini_api_key.strip():
        candidates.append(
            GeminiModel(
                client_args={"api_key": settings.gemini_api_key.strip()},
                model_id=settings.gemini_model_id,
                params={"temperature": temperature},
            )
        )

    if not candidates:
        candidates.append(
            BedrockModel(
                model_id=settings.bedrock_model_id,
                region_name=settings.aws_region,
                temperature=temperature,
            )
        )
    return candidates


def _encode_compact_image_parts(images: list[tuple[str, bytes, str]]) -> tuple[list[dict], list[dict]]:
    content_parts: list[dict] = []
    cv_summaries: list[dict] = []
    for label, img_bytes, _fmt in images:
        cv_summaries.append(_extract_cv_telemetry(label, img_bytes))
        if label:
            content_parts.append({"type": "text", "text": label})
        with Image.open(BytesIO(img_bytes)) as im:
            buf = BytesIO()
            w, h = im.size
            new_w = min(640, w)
            new_h = max(120, int(h * (new_w / max(1, w))))
            im.convert("RGB").resize((new_w, new_h)).save(buf, "JPEG", quality=76)
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        content_parts.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
            }
        )
    return content_parts, cv_summaries


def analyze_images_multimodal(
    images: list[tuple[str, bytes, str]],
    prompt: str,
    max_tokens: int = 650,
) -> str:
    """
    1. Tries OpenRouter free Vision VLMs FIRST.
    2. If OpenRouter vision is exhausted/429, falls back to Groq Multimodal Vision (`llama-4-scout-17b-16e-instruct`).
    3. Final fallback: CV frame telemetry + active text LLM.
    """
    content_parts, cv_summaries = _encode_compact_image_parts(images)
    content_parts_with_prompt = [*content_parts, {"type": "text", "text": prompt}]

    # 1. PRIMARY: OpenRouter Free Vision
    if settings.openrouter_api_key.strip():
        or_client = OpenAI(
            api_key=settings.openrouter_api_key.strip(),
            base_url=OPENROUTER_BASE_URL,
            max_retries=0,
            timeout=7.0,
            default_headers={
                "HTTP-Referer": "https://andaaz-se.aws.winterhack",
                "X-Title": "Andaaz Se Winter Hack",
            },
        )
        for v_model in OPENROUTER_FREE_VISION_MODELS:
            try:
                resp = or_client.chat.completions.create(
                    model=v_model,
                    messages=[{"role": "user", "content": content_parts_with_prompt}],  # type: ignore[arg-type]
                    max_tokens=max_tokens,
                    temperature=0.2,
                )
                txt = (resp.choices[0].message.content or "").strip()
                if txt:
                    return txt
            except Exception:
                continue

    # 2. FALLBACK: Groq Multimodal Vision (Llama 4 Scout natively reads images!)
    if settings.groq_api_key.strip():
        groq_client = OpenAI(
            api_key=settings.groq_api_key.strip(),
            base_url=GROQ_BASE_URL,
            max_retries=0,
            timeout=20.0,
        )
        try:
            resp = groq_client.chat.completions.create(
                model=settings.groq_model_id.strip() or "meta-llama/llama-4-scout-17b-16e-instruct",
                messages=[{"role": "user", "content": content_parts_with_prompt}],  # type: ignore[arg-type]
                max_tokens=max_tokens,
                temperature=0.2,
            )
            txt = (resp.choices[0].message.content or "").strip()
            if txt:
                return txt
        except Exception:
            pass

    # 3. CV Telemetry + Text LLM fallback
    if settings.openrouter_api_key.strip() or settings.groq_api_key.strip():
        cv_prompt = (
            f"Extracted 6-frame FFmpeg CV telemetry:\n{cv_summaries}\n\n"
            f"Using this frame telemetry and context, answer:\n{prompt}"
        )
        return generate_text_fast(cv_prompt, max_tokens=max_tokens)

    if settings.gemini_api_key.strip():
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.gemini_api_key.strip())
        contents: list = []
        for label, img_bytes, fmt in images:
            if label:
                contents.append(label)
            mime = "image/png" if fmt.lower() == "png" else "image/jpeg"
            contents.append(types.Part.from_bytes(data=img_bytes, mime_type=mime))
        contents.append(prompt)
        resp = client.models.generate_content(
            model=settings.gemini_model_id,
            contents=contents,
            config=types.GenerateContentConfig(temperature=0.2, max_output_tokens=max_tokens),
        )
        return (resp.text or "").strip()

    bedrock = boto3.client("bedrock-runtime", region_name=settings.aws_region)
    blocks: list[dict] = []
    for label, img_bytes, fmt in images:
        if label:
            blocks.append({"text": label})
        clean_fmt = "png" if fmt.lower() == "png" else "jpeg"
        blocks.append({"image": {"format": clean_fmt, "source": {"bytes": img_bytes}}})
    blocks.append({"text": prompt})

    resp = bedrock.converse(
        modelId=settings.bedrock_model_id,
        messages=[{"role": "user", "content": blocks}],
        inferenceConfig={"maxTokens": max_tokens, "temperature": 0.2},
    )
    out_blocks = resp.get("output", {}).get("message", {}).get("content", [])
    return "\n".join(b.get("text", "") for b in out_blocks if "text" in b).strip()


def generate_text_fast(prompt: str, max_tokens: int = 350) -> str:
    """
    1. Tries OpenRouter FIRST.
    2. Only if OpenRouter fails/429s, seamlessly falls back to Groq (openai/gpt-oss-120b -> qwen/qwen3.8-27b)!
    """
    global _OPENROUTER_DAILY_EXHAUSTED
    last_err: Exception | None = None

    # 1. PRIMARY: OpenRouter
    if settings.openrouter_api_key.strip() and not _OPENROUTER_DAILY_EXHAUSTED:
        or_client = OpenAI(
            api_key=settings.openrouter_api_key.strip(),
            base_url=OPENROUTER_BASE_URL,
            max_retries=0,
            timeout=16.0,
            default_headers={
                "HTTP-Referer": "https://andaaz-se.aws.winterhack",
                "X-Title": "Andaaz Se Winter Hack",
            },
        )
        for model_id in ["nvidia/nemotron-3.5-lightning:free", "openrouter/free"]:
            try:
                resp = or_client.chat.completions.create(
                    model=model_id,
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=max(1400, max_tokens * 3),
                    temperature=0.2,
                    extra_body={"reasoning": {"effort": "low"}},
                )
                txt = (resp.choices[0].message.content or "").strip()
                if txt:
                    return txt
            except Exception as exc:
                last_err = exc
                if "free-models-per-day" in str(exc):
                    _OPENROUTER_DAILY_EXHAUSTED = True
                    break
                continue

    # 2. FALLBACK: Groq (only reached if OpenRouter is unset or exhausted/rate-limited)
    if settings.groq_api_key.strip():
        groq_client = OpenAI(
            api_key=settings.groq_api_key.strip(),
            base_url=GROQ_BASE_URL,
            max_retries=0,
            timeout=25.0,
        )
        g_primary = settings.groq_model_id.strip() or "openai/gpt-oss-120b"
        g_ordered = [g_primary] + [m for m in GROQ_FALLBACK_MODELS if m != g_primary]
        for m_id in g_ordered:
            try:
                resp = groq_client.chat.completions.create(
                    model=m_id,
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=max(2400, max_tokens * 2),
                    temperature=0.2,
                )
                txt = (resp.choices[0].message.content or "").strip()
                if txt:
                    return txt
            except Exception as exc:
                last_err = exc
                continue

    if settings.gemini_api_key.strip():
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.gemini_api_key.strip())
        resp = client.models.generate_content(
            model=settings.gemini_model_id,
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.25, max_output_tokens=max_tokens),
        )
        return (resp.text or "").strip()

    if last_err:
        raise last_err

    bedrock = boto3.client("bedrock-runtime", region_name=settings.aws_region)
    resp = bedrock.converse(
        modelId=settings.bedrock_fast_model_id,
        messages=[{"role": "user", "content": [{"text": prompt}]}],
        inferenceConfig={"maxTokens": max_tokens, "temperature": 0.25},
    )
    out_blocks = resp.get("output", {}).get("message", {}).get("content", [])
    return " ".join(b.get("text", "") for b in out_blocks if "text" in b).strip()
