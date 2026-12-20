# Andaaz Se (अंदाज़ से)

**Turning casual family voice notes and cooking videos into exact, repeatable winter recipes on AWS.**

[Live Application](https://andaaz-se-to7v56.amplify.app) · [System Architecture Inspector](https://andaaz-se-to7v56.amplify.app/architecture) · [Watch 3-Minute Demo Video](https://www.youtube.com/watch?v=ZKsZLdCNjCk) · [Live API Health](https://lvyfsqs3o1.execute-api.ap-southeast-2.amazonaws.com/api/health)

[![Andaaz Se Demo Video](https://img.youtube.com/vi/ZKsZLdCNjCk/maxresdefault.jpg)](https://www.youtube.com/watch?v=ZKsZLdCNjCk)

> Click the preview above or open https://www.youtube.com/watch?v=ZKsZLdCNjCk to watch the full 3-minute walkthrough.

***

## Overview

Every winter in Indian households brings comfort dishes like *Gajar ka Halwa*. When students or young adults living away from home ask an elder how to make them, recipes are rarely shared in grams or milliliters. Instead, elders teach by intuition (*andaaz se*), saying things like *"put thoda sa desi ghee,"* *"add milk until the carrots are covered,"* or *"stir until the pan looks like this."*

Standard speech-to-text tools capture the words while missing the quantities and visual cues behind them. **Andaaz Se** bridges that gap by aligning bilingual Hinglish, Hindi, and English speech timestamps with key visual moments in the pan, compiling casual recordings into clear, beginner-ready recipes.

Built solo for **WeMakeDevs x AWS Winter Hack 2026**.

***

## Key Features

| Feature | Description |
| :--- | :--- |
| **3 Ways to Capture a Recipe** | Record directly in the browser with the **Voice Only** microphone recorder (no camera required), upload or record a kitchen **Video**, or import from **YouTube**. |
| **3-Way Ingredient Quantities** | Switch any recipe instantaneously between everyday **Spoons & Cups**, exact **Grams / ml**, and **Spoken** (the cook's original Hinglish phrase linked to that exact timestamp in the recording). |
| **Visual "Check Pan" Verifier** | Extracts reference frames at critical doneness stages (such as moisture reduction or ghee separation). Cooks can upload a photo of their own pan to compare side by side and receive an instant readiness check with spoken feedback. |
| **Hands-Free Kitchen Voice Guide** | Full-screen cooking view designed for messy hands at the stove. Narrates steps and tips aloud using **Amazon Polly Neural (`Kajal`)**, listens for voice commands (*"Next"*, *"Back"*, *"Repeat"*), and answers live cooking questions out loud. |
| **Clean Consumer UX + Dedicated Architecture View** | The main recipe experience is free of technical cloud jargon, while a dedicated `/architecture` page exposes live AWS pipeline telemetry and 3x2 FFmpeg filmstrip artifacts for technical inspection. |

***

## AWS Architecture (`ap-southeast-2`)

The entire stack is serverless and scales to zero (`$0.00` idle cost), provisioned reproducibly as Infrastructure-as-Code with the **AWS CDK**.

```mermaid
flowchart TB
    User(["Web / Mobile Browser"])

    subgraph Hosting["AWS Amplify Hosting (CloudFront CDN)"]
        UI["Next.js 15 Frontend (andaaz-se-to7v56.amplify.app)"]
    end

    subgraph APITier["Serverless API Tier (ap-southeast-2)"]
        APIGW["Amazon API Gateway (HTTP API v2)"]
        ApiLambda["AndaazApiFunction (AWS Lambda Container, FastAPI)"]
        ECR[("Amazon ECR (Python 3.12 + FFmpeg + Strands SDK)")]
    end

    subgraph Orchestration["AWS Step Functions (AndaazSeMultimodalCompiler)"]
        S1["1. StartTranscribeFn"]
        S2["2. CheckTranscribeFn"]
        S3Step["3. BurstAndStrandsCompileFn (FFmpeg + AWS Strands Agent)"]
        S4["4. SynthesizePollyFn (Amazon Polly Kajal)"]
        S1 --> S2 --> S3Step --> S4
    end

    subgraph StorageAndAI["Managed Storage & AWS AI Services"]
        Bucket[("Amazon S3 Media Bucket (Presigned Uploads, Filmstrips, MP3s)")]
        Table[("Amazon DynamoDB (AndaazSeRecipes, On-Demand)")]
        Polly["Amazon Polly Neural (Voice: Kajal, en-IN)"]
        STT["Amazon Transcribe / Whisper Word Timestamps"]
    end

    User -->|HTTPS| UI
    UI -->|REST JSON| APIGW --> ApiLambda
    UI -->|Direct Presigned PUT / GET| Bucket
    ECR -.->|Container Image| ApiLambda
    ECR -.->|Container Image| S3Step
    ApiLambda -->|StartExecution| S1
    ApiLambda <-->|Recipes & Pan Verification| Table
    ApiLambda -->|Live Kitchen Q&A Audio| Polly
    S1 & S2 <--> STT
    S3Step <-->|Read Media / Save 3x2 Filmstrips| Bucket
    S3Step -->|Save Calibrated Recipe| Table
    S4 -->|Synthesize Step Narration| Polly
    S4 -->|Save Audio & Mark READY| Bucket & Table
```

### AWS Open Source & Cloud Services Used

| AWS Service / Open-Source Tool | Role in Andaaz Se |
| :--- | :--- |
| **AWS Strands Agents SDK** | Open-source Python agent framework driving structured recipe calibration (`compiler_agent.py`) and side-by-side pan readiness verification (`pan_verifier.py`). |
| **AWS CDK (Python)** | Defines all 25 CloudFormation resources, IAM least-privilege roles, ECR container assets, and Step Functions definitions in `infra/andaaz_stack.py`. |
| **AWS Amplify Hosting** | Hosts the Next.js 15 frontend over global HTTPS with automated GitHub CI/CD builds (`amplify.yml`). |
| **Amazon API Gateway (HTTP API v2)** | Low-latency HTTPS entry point with CORS routing browser requests to FastAPI on AWS Lambda. |
| **Amazon S3** | Stores raw voice notes and videos uploaded directly from the browser via presigned PUT URLs, alongside extracted 6-frame filmstrips, peak checkpoint frames, and Polly MP3s (with a 14-day lifecycle rule on raw uploads). |
| **AWS Step Functions** | Coordinates the multi-stage asynchronous compilation state machine with live status checkpointing and error recovery. |
| **AWS Lambda + Amazon ECR** | Five Docker container Lambda functions running Python 3.12, static `ffmpeg` and `ffprobe`, bilingual speech alignment, and the Strands Agent runtime. |
| **Amazon DynamoDB** | Single-table NoSQL store in On-Demand (`PAY_PER_REQUEST`) mode storing recipe schemas, utensil anchors, and live compilation progress. |
| **Amazon Polly Neural (`Kajal`)** | Synthesizes natural Indian-English (`en-IN`) step narration and spoken feedback for hands-free cooking. |

***

## How the 5-Stage Pipeline Works

1. **Direct Media Ingestion:** The browser requests a presigned S3 upload URL, uploads the voice recording or cooking video directly to **Amazon S3**, and triggers an **AWS Step Functions** execution.
2. **Bilingual Word Timestamping:** Audio is converted to 16 kHz mono PCM via FFmpeg and transcribed with word-level timestamps across Hindi, Hinglish, and English.
3. **Cue Detection & Adaptive 6-Frame Burst Sampling:** The cue scanner identifies vague measurement triggers (*"thoda sa"*, *"ek mutthi"*, *"andaaz se"*) and visual doneness phrases (*"paani sookh jaye"*, *"ghee chhodne lage"*). For video inputs, FFmpeg samples 6 frames across a 4-second window around each cue into a compact 3x2 annotated filmstrip, reducing vision token consumption by roughly 86% compared to full-video frame sampling. Voice-only recordings bypass frame extraction automatically.
4. **Agentic Recipe Calibration:** **AWS Strands Agents** fuses the full transcript, cue timestamps, and visual frame telemetry into calibrated metric and kitchen quantities, chronological preparation steps, and sensory pan checkpoints in **Amazon DynamoDB**.
5. **Neural Voice Guide Synthesis:** **Amazon Polly (`Kajal`)** generates per-step MP3 audio guides stored in **Amazon S3**, marking the recipe `READY` for the web client.

***

## Repository Structure

```text
andaaz-se/
├── frontend/                   # Next.js 15, TypeScript, Tailwind CSS web application
│   └── src/
│       ├── app/                # Landing page (/), Recipe view (/recipes/[id]), Architecture (/architecture)
│       ├── components/         # Voice/Video modal, Timeline player, Hands-Free Voice Guide, Check Pan modal
│       └── lib/                # Typed API client and recipe data contracts
├── backend/                    # Python 3.12 FastAPI + AWS Strands Agents + Lambda handlers
│   ├── app/
│   │   ├── agent/              # AWS Strands recipe compiler, pan verifier, model provider
│   │   ├── pipeline/           # Hinglish cue detector, FFmpeg 3x2 bursts, Transcribe/Whisper, Polly TTS
│   │   ├── storage/            # Unified Amazon S3 + DynamoDB repository with local dev mirror
│   │   └── main.py             # FastAPI application and Mangum Lambda handler
│   ├── lambdas/                # AWS Step Functions task handlers
│   ├── tests/                  # Automated pipeline unit tests (pytest)
│   └── Dockerfile.lambda       # AWS Lambda Python 3.12 + static FFmpeg container image
├── infra/                      # AWS CDK Python Infrastructure-as-Code stack (ap-southeast-2)
│   ├── andaaz_stack.py
│   └── app.py
└── amplify.yml                 # AWS Amplify Hosting build specification
```

***

## Running Locally

### Prerequisites
* Python 3.11+ with `uv` (or `pip`) and `ffmpeg` available on `PATH`
* Node.js 20+ and `npm`

### 1. Start the Backend API (`http://localhost:8000`)

```bash
cd backend
uv sync
cp .env.example .env
uv run uvicorn app.main:app
```

Run the backend test suite:

```bash
cd backend
uv run pytest
```

### 2. Start the Frontend Web App (`http://localhost:3000`)

```bash
cd frontend
npm install
npm run dev
```

***

## Deploying to AWS

```bash
cd infra
pip install -r requirements.txt
export AWS_REGION=ap-southeast-2
export BUILDX_NO_DEFAULT_ATTESTATIONS=1
npx aws-cdk bootstrap
npx aws-cdk deploy
```

Connect the GitHub repository in **AWS Amplify Hosting** with `frontend` set as the app root and `NEXT_PUBLIC_API_URL` pointed to the `ApiUrl` output from `cdk deploy`.
