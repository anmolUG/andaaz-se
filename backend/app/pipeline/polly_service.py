from __future__ import annotations
import boto3
from app.config import settings


def synthesize_voice_guide_mp3(text: str, voice_id: str | None = None) -> bytes:
    """
    Uses Amazon Polly Neural bilingual Indian voice ('Kajal') to generate
    hands-free 'Ghee-Hands' audio guidance for a recipe step or pan check.
    """
    polly = boto3.client("polly", region_name=settings.aws_region)
    chosen_voice = voice_id or settings.polly_voice_id
    resp = polly.synthesize_speech(
        Engine="neural",
        LanguageCode="en-IN",
        OutputFormat="mp3",
        Text=text[:2800],
        TextType="text",
        VoiceId=chosen_voice,
    )
    stream = resp.get("AudioStream")
    return stream.read() if stream else b""
