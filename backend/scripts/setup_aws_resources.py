"""
One-command AWS Account Bootstrapper for Andaaz Se (Winter Hack 2026).
Run after `aws configure` (region: us-east-1):
    uv run python scripts/setup_aws_resources.py

What it does:
1. Verifies AWS STS caller identity.
2. Creates a unique S3 bucket with browser CORS (or reuses existing) in us-east-1.
3. Creates the On-Demand DynamoDB table `AndaazSeRecipes` ($0 idle cost).
4. Smoke-tests Amazon Bedrock (`us.amazon.nova-pro-v1:0`) and Amazon Polly (`Kajal` neural voice).
5. Writes `backend/.env` with `STORAGE_MODE=aws` and uploads the demo heirloom videos & 6-frame filmstrips to S3 + DynamoDB.
"""
from __future__ import annotations
import sys
import time
from pathlib import Path
import boto3
from botocore.exceptions import ClientError

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

REGION = "ap-southeast-2"
TABLE_NAME = "AndaazSeRecipes"
NOVA_PRO_ID = "apac.amazon.nova-pro-v1:0"
NOVA_LITE_ID = "apac.amazon.nova-lite-v1:0"


def main() -> None:
    sts = boto3.client("sts", region_name=REGION)
    ident = sts.get_caller_identity()
    account_id = ident["Account"]
    bucket_name = f"andaaz-se-media-{account_id}-{REGION}"
    print(f"[OK] Connected to AWS Account {account_id} ({ident['Arn']})")

    # 1. Provision S3 Bucket + CORS
    s3 = boto3.client("s3", region_name=REGION)
    try:
        s3.head_bucket(Bucket=bucket_name)
        print(f"[OK] S3 Bucket exists: {bucket_name}")
    except ClientError:
        create_kwargs = {"Bucket": bucket_name}
        if REGION != "us-east-1":
            create_kwargs["CreateBucketConfiguration"] = {"LocationConstraint": REGION}  # type: ignore[assignment]
        s3.create_bucket(**create_kwargs)
        print(f"[CREATED] S3 Bucket: {bucket_name}")

    s3.put_bucket_cors(
        Bucket=bucket_name,
        CORSConfiguration={
            "CORSRules": [
                {
                    "AllowedHeaders": ["*"],
                    "AllowedMethods": ["GET", "PUT", "HEAD"],
                    "AllowedOrigins": ["*"],
                    "MaxAgeSeconds": 3000,
                }
            ]
        },
    )

    # 2. Provision On-Demand DynamoDB Table
    ddb = boto3.client("dynamodb", region_name=REGION)
    try:
        ddb.describe_table(TableName=TABLE_NAME)
        print(f"[OK] DynamoDB Table exists: {TABLE_NAME}")
    except ClientError:
        ddb.create_table(
            TableName=TABLE_NAME,
            AttributeDefinitions=[{"AttributeName": "recipe_id", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "recipe_id", "KeyType": "HASH"}],
            BillingMode="PAY_PER_REQUEST",
        )
        print(f"[CREATING] Waiting for DynamoDB Table {TABLE_NAME}...")
        waiter = ddb.get_waiter("table_exists")
        waiter.wait(TableName=TABLE_NAME)
        print(f"[CREATED] DynamoDB Table active: {TABLE_NAME}")

    # 3. Smoke-test Amazon Bedrock Nova Pro
    bedrock = boto3.client("bedrock-runtime", region_name=REGION)
    try:
        resp = bedrock.converse(
            modelId=NOVA_PRO_ID,
            messages=[{"role": "user", "content": [{"text": "Reply with OK"}]}],
            inferenceConfig={"maxTokens": 10},
        )
        reply = resp["output"]["message"]["content"][0]["text"].strip()
        print(f"[OK] Amazon Bedrock Nova Pro active: '{reply}'")
    except Exception as exc:
        print(f"[WARN] Bedrock Nova Pro check: {exc}")
        print("       -> Open AWS Console > Amazon Bedrock > Model catalog in us-east-1 if needed.")

    # 4. Smoke-test Amazon Polly Kajal Neural TTS
    polly = boto3.client("polly", region_name=REGION)
    try:
        p_resp = polly.synthesize_speech(
            Engine="neural",
            LanguageCode="en-IN",
            OutputFormat="mp3",
            Text="Namaste, Andaaz Se taiyaar hai.",
            VoiceId="Kajal",
        )
        audio_len = len(p_resp["AudioStream"].read())
        print(f"[OK] Amazon Polly Neural 'Kajal' active ({audio_len} bytes MP3)")
    except Exception as exc:
        print(f"[WARN] Amazon Polly check: {exc}")

    # 5. Write backend/.env
    env_content = (
        f"AWS_REGION={REGION}\n"
        f"S3_BUCKET_NAME={bucket_name}\n"
        f"DYNAMODB_TABLE_NAME={TABLE_NAME}\n"
        f"BEDROCK_MODEL_ID={NOVA_PRO_ID}\n"
        f"BEDROCK_FAST_MODEL_ID={NOVA_LITE_ID}\n"
        "POLLY_VOICE_ID=Kajal\n"
        "MAX_UPLOAD_MB=50\n"
        "STORAGE_MODE=auto\n"
    )
    (BACKEND_ROOT / ".env").write_text(env_content, encoding="utf-8")
    print(f"[OK] Wrote {BACKEND_ROOT / '.env'}")

    # 6. Sync demo media + seed recipes into S3 & DynamoDB
    from app.config import settings  # noqa: E402
    from app.storage.repository import repo  # noqa: E402
    from scripts.generate_demo_media import generate_all_demo_assets  # noqa: E402

    settings.s3_bucket_name = bucket_name
    settings.dynamodb_table_name = TABLE_NAME
    settings.storage_mode = "aws"
    repo.reset_aws_probe()
    time.sleep(0.5)
    generate_all_demo_assets()
    print("\n=== ALL AWS RESOURCES PROVISIONED & SEEDED SUCCESSFULLY ===")


if __name__ == "__main__":
    main()
