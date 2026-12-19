import os
from pathlib import Path
from aws_cdk import (
    CfnOutput,
    Duration,
    Size,
    Stack,
    aws_apigatewayv2 as apigwv2,
    aws_apigatewayv2_integrations as integrations,
    aws_dynamodb as dynamodb,
    aws_ecr_assets as ecr_assets,
    aws_iam as iam,
    aws_lambda as _lambda,
    aws_s3 as s3,
    aws_stepfunctions as sfn,
    aws_stepfunctions_tasks as tasks,
)
from constructs import Construct


def _load_backend_dotenv(backend_dir: Path) -> dict[str, str]:
    """Reads non-empty settings from local gitignored backend/.env at synth time."""
    env_file = backend_dir / ".env"
    values: dict[str, str] = {}
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            k, v = stripped.split("=", 1)
            values[k.strip()] = v.strip()
    return values


class AndaazSeStack(Stack):
    """
    Serverless Pay-Per-Use AWS Stack for Andaaz Se (ap-southeast-2):
    - Connects to live Amazon S3 media bucket & On-Demand DynamoDB table (AndaazSeRecipes)
    - AWS Step Functions visual multimodal compiler workflow (AndaazSeMultimodalCompiler)
    - AWS Lambda Container Functions (FFmpeg + AWS Strands Agents + Whisper + FastAPI)
    - Amazon API Gateway HTTP API with CORS
    """

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        backend_path = Path(__file__).resolve().parent.parent / "backend"
        dotenv_vals = _load_backend_dotenv(backend_path)

        bucket_name = (
            os.environ.get("S3_BUCKET_NAME")
            or dotenv_vals.get("S3_BUCKET_NAME")
            or f"andaaz-se-media-{self.account}-{self.region}"
        )
        table_name = (
            os.environ.get("DYNAMODB_TABLE_NAME")
            or dotenv_vals.get("DYNAMODB_TABLE_NAME")
            or "AndaazSeRecipes"
        )

        # Reference existing provisioned S3 bucket & DynamoDB table so live seeded data is preserved
        media_bucket = s3.Bucket.from_bucket_name(
            self, "AndaazExistingMediaBucket", bucket_name
        )
        recipes_table = dynamodb.Table.from_table_name(
            self, "AndaazExistingRecipesTable", table_name
        )

        ai_and_data_policy = iam.PolicyStatement(
            actions=[
                "bedrock:InvokeModel",
                "bedrock:InvokeModelWithResponseStream",
                "transcribe:StartTranscriptionJob",
                "transcribe:GetTranscriptionJob",
                "polly:SynthesizeSpeech",
                "s3:GetObject",
                "s3:PutObject",
                "s3:HeadBucket",
                "s3:ListBucket",
                "dynamodb:GetItem",
                "dynamodb:PutItem",
                "dynamodb:DeleteItem",
                "dynamodb:Scan",
                "dynamodb:Query",
                "dynamodb:DescribeTable",
            ],
            resources=["*"],
        )

        common_env = {
            "S3_BUCKET_NAME": bucket_name,
            "DYNAMODB_TABLE_NAME": table_name,
            "BEDROCK_MODEL_ID": dotenv_vals.get("BEDROCK_MODEL_ID", "apac.amazon.nova-pro-v1:0"),
            "BEDROCK_FAST_MODEL_ID": dotenv_vals.get("BEDROCK_FAST_MODEL_ID", "apac.amazon.nova-lite-v1:0"),
            "OPENROUTER_API_KEY": dotenv_vals.get("OPENROUTER_API_KEY", ""),
            "OPENROUTER_MODEL_ID": dotenv_vals.get("OPENROUTER_MODEL_ID", "nvidia/nemotron-3.5-lightning:free"),
            "GROQ_API_KEY": dotenv_vals.get("GROQ_API_KEY", ""),
            "GROQ_MODEL_ID": dotenv_vals.get("GROQ_MODEL_ID", "openai/gpt-oss-120b"),
            "GEMINI_API_KEY": dotenv_vals.get("GEMINI_API_KEY", ""),
            "GEMINI_MODEL_ID": dotenv_vals.get("GEMINI_MODEL_ID", "gemini-2.5-flash"),
            "POLLY_VOICE_ID": dotenv_vals.get("POLLY_VOICE_ID", "Kajal"),
            "STORAGE_MODE": "aws",
        }

        # Share ONE single ECR image asset across all Lambdas so Docker builds & pushes ONLY ONCE!
        shared_asset = _lambda.DockerImageCode.from_image_asset(
            directory=str(backend_path),
            file="Dockerfile.lambda",
            platform=ecr_assets.Platform.LINUX_AMD64,
        )

        def make_step_fn(id_name: str, handler_cmd: str, mem_mb: int = 1024, timeout_s: int = 120):
            fn = _lambda.DockerImageFunction(
                self,
                id_name,
                code=_lambda.DockerImageCode.from_image_asset(
                    directory=str(backend_path),
                    file="Dockerfile.lambda",
                    platform=ecr_assets.Platform.LINUX_AMD64,
                    cmd=[handler_cmd],
                ),
                memory_size=mem_mb,
                ephemeral_storage_size=Size.mebibytes(2048),
                timeout=Duration.seconds(timeout_s),
                environment=common_env,
            )
            media_bucket.grant_read_write(fn)
            recipes_table.grant_read_write_data(fn)
            fn.add_to_role_policy(ai_and_data_policy)
            return fn

        # Step Functions Task Lambdas
        start_transcribe_fn = make_step_fn(
            "StartTranscribeFn", "lambdas.step_handlers.start_transcription_handler", 512, 60
        )
        check_transcribe_fn = make_step_fn(
            "CheckTranscribeFn", "lambdas.step_handlers.check_transcription_handler", 512, 60
        )
        burst_and_compile_fn = make_step_fn(
            "BurstAndStrandsCompileFn",
            "lambdas.step_handlers.extract_bursts_And_compile_handler",
            3008,
            300,
        )
        polly_fn = make_step_fn(
            "SynthesizePollyFn", "lambdas.step_handlers.synthesize_polly_handler", 1024, 120
        )

        # AWS Step Functions State Machine
        start_task = tasks.LambdaInvoke(
            self,
            "StartSpeechTranscription",
            lambda_function=start_transcribe_fn,
            output_path="$.Payload",
        )
        wait_poll = sfn.Wait(
            self,
            "Wait4SecondsForTranscribe",
            time=sfn.WaitTime.duration(Duration.seconds(4)),
        )
        check_task = tasks.LambdaInvoke(
            self,
            "CheckTranscriptionStatus",
            lambda_function=check_transcribe_fn,
            output_path="$.Payload",
        )
        compile_task = tasks.LambdaInvoke(
            self,
            "ExtractFFmpegBurstsAndRunStrandsAgent",
            lambda_function=burst_and_compile_fn,
            output_path="$.Payload",
        )
        polly_task = tasks.LambdaInvoke(
            self,
            "SynthesizeAmazonPollyKajalGuides",
            lambda_function=polly_fn,
            output_path="$.Payload",
        )

        is_done_choice = sfn.Choice(self, "IsTranscriptionCompleted?")
        definition = (
            start_task.next(check_task).next(
                is_done_choice.when(
                    sfn.Condition.string_equals("$.transcribe_status", "COMPLETED"),
                    compile_task.next(polly_task),
                ).otherwise(wait_poll.next(check_task))
            )
        )

        compiler_state_machine = sfn.StateMachine(
            self,
            "AndaazMultimodalCompilerStateMachine",
            state_machine_name="AndaazSeMultimodalCompiler",
            definition_body=sfn.DefinitionBody.from_chainable(definition),
            timeout=Duration.minutes(12),
        )

        # FastAPI HTTP API Lambda
        api_fn = _lambda.DockerImageFunction(
            self,
            "AndaazApiFunction",
            code=shared_asset,
            memory_size=2048,
            ephemeral_storage_size=Size.mebibytes(2048),
            timeout=Duration.seconds(120),
            environment={
                **common_env,
                "STEP_FUNCTION_ARN": compiler_state_machine.state_machine_arn,
            },
        )
        media_bucket.grant_read_write(api_fn)
        recipes_table.grant_read_write_data(api_fn)
        api_fn.add_to_role_policy(ai_and_data_policy)
        compiler_state_machine.grant_start_execution(api_fn)

        http_api = apigwv2.HttpApi(
            self,
            "AndaazHttpApi",
            api_name="AndaazSeHttpApi",
            cors_preflight=apigwv2.CorsPreflightOptions(
                allow_headers=["*"],
                allow_methods=[apigwv2.CorsHttpMethod.ANY],
                allow_origins=["*"],
            ),
            default_integration=integrations.HttpLambdaIntegration(
                "FastApiIntegration", api_fn
            ),
        )

        CfnOutput(self, "ApiUrl", value=http_api.url or "")
        CfnOutput(self, "MediaBucketName", value=bucket_name)
        CfnOutput(self, "DynamoTableName", value=table_name)
        CfnOutput(
            self,
            "StepFunctionsArn",
            value=compiler_state_machine.state_machine_arn,
        )
