import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    aws_region: str = "ap-southeast-2"
    s3_bucket_name: str = "andaaz-se-media-dev"
    dynamodb_table_name: str = "AndaazSeRecipes"
    step_function_arn: str = ""
    bedrock_model_id: str = "apac.amazon.nova-pro-v1:0"
    bedrock_fast_model_id: str = "apac.amazon.nova-lite-v1:0"
    openrouter_api_key: str = ""
    openrouter_model_id: str = "nvidia/nemotron-3.5-lightning:free"
    groq_api_key: str = ""
    groq_model_id: str = "openai/gpt-oss-120b"
    gemini_api_key: str = ""
    gemini_model_id: str = "gemini-2.5-flash"
    polly_voice_id: str = "Kajal"
    max_upload_mb: int = 50
    storage_mode: str = "auto"  # 'aws' | 'local' | 'auto'

    @property
    def local_data_dir(self) -> Path:
        if os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
            path = Path("/tmp/.local_data")
        else:
            path = Path(__file__).resolve().parent.parent / ".local_data"
        path.mkdir(parents=True, exist_ok=True)
        return path

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
