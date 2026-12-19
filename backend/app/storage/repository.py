from __future__ import annotations
import json
from decimal import Decimal
from pathlib import Path
from typing import Optional
import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.config import settings
from app.models.schemas import CompiledRecipe


def _floats_to_decimals(obj):
    if isinstance(obj, float):
        return Decimal(str(round(obj, 4)))
    if isinstance(obj, dict):
        return {k: _floats_to_decimals(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_floats_to_decimals(v) for v in obj]
    return obj


def _decimals_to_floats(obj):
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, dict):
        return {k: _decimals_to_floats(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_decimals_to_floats(v) for v in obj]
    return obj


class StorageRepository:
    """
    Unified storage repository backing onto Amazon S3 + Amazon DynamoDB in AWS mode,
    with seamless local filesystem mirroring so local development works zero-friction
    before and after `cdk deploy`.
    """

    def __init__(self) -> None:
        self._aws_checked = False
        self._use_aws = False
        self._s3 = None
        self._ddb_table = None

    @property
    def recipes_dir(self) -> Path:
        d = settings.local_data_dir / "recipes"
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def media_dir(self) -> Path:
        d = settings.local_data_dir / "media"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def is_aws_active(self) -> bool:
        if settings.storage_mode == "local":
            return False
        if self._aws_checked:
            return self._use_aws

        self._aws_checked = True
        try:
            cfg = Config(
                region_name=settings.aws_region,
                signature_version="s3v4",
                connect_timeout=3,
                read_timeout=10,
            )
            s3 = boto3.client("s3", region_name=settings.aws_region, config=cfg)
            ddb = boto3.resource("dynamodb", region_name=settings.aws_region, config=cfg)
            s3.head_bucket(Bucket=settings.s3_bucket_name)
            table = ddb.Table(settings.dynamodb_table_name)
            table.load()
            self._s3 = s3
            self._ddb_table = table
            self._use_aws = True
        except (BotoCoreError, ClientError, Exception):
            if settings.storage_mode == "aws":
                raise
            self._use_aws = False
        return self._use_aws

    def reset_aws_probe(self) -> bool:
        self._aws_checked = False
        return self.is_aws_active()

    # ---------- Media (Amazon S3 / Local Mirror) ----------

    def create_presigned_upload(self, key: str, content_type: str, base_api_url: str) -> dict:
        if self.is_aws_active() and self._s3:
            upload_url = self._s3.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": settings.s3_bucket_name,
                    "Key": key,
                    "ContentType": content_type,
                },
                ExpiresIn=900,
            )
            return {"upload_url": upload_url, "key": key, "storage": "aws-s3"}
        return {
            "upload_url": f"{base_api_url.rstrip('/')}/api/uploads/local/{key}",
            "key": key,
            "storage": "local-mirror",
        }

    def put_media_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        local_target = self.media_dir / key
        local_target.parent.mkdir(parents=True, exist_ok=True)
        local_target.write_bytes(data)

        if self.is_aws_active() and self._s3:
            self._s3.put_object(
                Bucket=settings.s3_bucket_name,
                Key=key,
                Body=data,
                ContentType=content_type,
            )
        return key

    def put_media_file(self, key: str, file_path: Path, content_type: str = "image/jpeg") -> str:
        return self.put_media_bytes(key, file_path.read_bytes(), content_type=content_type)

    def get_media_bytes(self, key: str) -> Optional[bytes]:
        local_target = self.media_dir / key
        if local_target.exists():
            return local_target.read_bytes()
        if self.is_aws_active() and self._s3:
            try:
                obj = self._s3.get_object(Bucket=settings.s3_bucket_name, Key=key)
                data = obj["Body"].read()
                local_target.parent.mkdir(parents=True, exist_ok=True)
                local_target.write_bytes(data)
                return data
            except (BotoCoreError, ClientError):
                return None
        return None

    def ensure_local_video_file(self, key: str, work_dir: Path) -> Path:
        local_mirror = self.media_dir / key
        if local_mirror.exists():
            return local_mirror
        data = self.get_media_bytes(key)
        if not data:
            raise FileNotFoundError(f"Video media not found for key: {key}")
        dest = work_dir / Path(key).name
        dest.write_bytes(data)
        return dest

    def resolve_media_url(self, key: Optional[str], base_api_url: str) -> Optional[str]:
        if not key:
            return None
        if key.startswith("http://") or key.startswith("https://"):
            return key
        if self.is_aws_active() and self._s3:
            return self._s3.generate_presigned_url(
                "get_object",
                Params={"Bucket": settings.s3_bucket_name, "Key": key},
                ExpiresIn=3600,
            )
        local_target = self.media_dir / key
        if local_target.exists():
            return f"{base_api_url.rstrip('/')}/api/media/{key}"
        return None

    # ---------- Recipes (Amazon DynamoDB / Local Mirror) ----------

    def save_recipe(self, recipe: CompiledRecipe) -> CompiledRecipe:
        payload = recipe.model_dump()
        (self.recipes_dir / f"{recipe.recipe_id}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        if self.is_aws_active() and self._ddb_table:
            ddb_item = _floats_to_decimals(payload)
            self._ddb_table.put_item(Item=ddb_item)
        return recipe

    def get_recipe(self, recipe_id: str) -> Optional[CompiledRecipe]:
        if self.is_aws_active() and self._ddb_table:
            try:
                resp = self._ddb_table.get_item(Key={"recipe_id": recipe_id})
                if "Item" in resp:
                    clean = _decimals_to_floats(resp["Item"])
                    return CompiledRecipe(**clean)
            except (BotoCoreError, ClientError):
                pass
        local_file = self.recipes_dir / f"{recipe_id}.json"
        if local_file.exists():
            data = json.loads(local_file.read_text(encoding="utf-8"))
            return CompiledRecipe(**data)
        return None

    def delete_recipe(self, recipe_id: str) -> None:
        local_file = self.recipes_dir / f"{recipe_id}.json"
        if local_file.exists():
            local_file.unlink(missing_ok=True)
        if self.is_aws_active() and self._ddb_table:
            try:
                self._ddb_table.delete_item(Key={"recipe_id": recipe_id})
            except (BotoCoreError, ClientError):
                pass

    def list_recipes(self) -> list[CompiledRecipe]:
        by_id: dict[str, CompiledRecipe] = {}
        for f in sorted(self.recipes_dir.glob("*.json")):
            try:
                rec = CompiledRecipe(**json.loads(f.read_text(encoding="utf-8")))
                by_id[rec.recipe_id] = rec
            except Exception:
                continue

        if self.is_aws_active() and self._ddb_table:
            try:
                resp = self._ddb_table.scan(Limit=50)
                for item in resp.get("Items", []):
                    rec = CompiledRecipe(**_decimals_to_floats(item))
                    by_id[rec.recipe_id] = rec
            except (BotoCoreError, ClientError):
                pass

        items = list(by_id.values())
        featured = [r for r in items if r.is_featured]
        custom = sorted([r for r in items if not r.is_featured], key=lambda r: r.created_at, reverse=True)
        return custom + featured

    def hydrate_urls(self, recipe: CompiledRecipe, base_api_url: str) -> CompiledRecipe:
        clone = recipe.model_copy(deep=True)
        clone.video_url = self.resolve_media_url(clone.video_key, base_api_url)
        for cue in clone.detected_cues:
            cue.burst_strip_url = self.resolve_media_url(cue.burst_strip_key, base_api_url)
            cue.peak_frame_url = self.resolve_media_url(cue.peak_frame_key, base_api_url)
        for ing in clone.ingredients:
            ing.evidence_strip_url = self.resolve_media_url(ing.evidence_strip_key, base_api_url)
            ing.evidence_frame_url = self.resolve_media_url(ing.evidence_frame_key, base_api_url)
        for cp in clone.sensory_checkpoints:
            cp.reference_frame_url = self.resolve_media_url(cp.reference_frame_key, base_api_url)
        for st in clone.steps:
            st.voice_audio_url = self.resolve_media_url(st.voice_audio_key, base_api_url)
        return clone


repo = StorageRepository()
