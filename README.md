# Andaaz Se (अंदाज़ से) — Multimodal Winter Heirloom Recipe Compiler on AWS

> **Live App (AWS Amplify):** https://andaaz-se-to7v56.amplify.app  
> **Live Architecture Inspector:** https://andaaz-se-to7v56.amplify.app/architecture  
> **Live Serverless API Health (Amazon API Gateway):** https://lvyfsqs3o1.execute-api.ap-southeast-2.amazonaws.com/api/health  

Built for **WeMakeDevs × AWS Winter Hack 2026**. **Andaaz Se** turns casual family winter cooking recordings—full of unspoken gestures and Hinglish intuition like *"bas andaaz se thoda sa ghee daalo"* or *"jab aisa gehra laal rang dikhe"*—into repeatable everyday measurements, visual pan checkpoints, and a hands-free voice kitchen guide.

---

## 1. The Winter Problem & "The Hard Part"

Every December, students and young adults away from home ask elders how to cook winter favourites like *Gajar ka Halwa* or *Adrak-Gud-Tulsi Kadha*. Elders rarely cook in grams—they measure by feel (*andaaz*) and visual cues that an audio transcript alone completely misses.

**How Andaaz Se solves The Hard Part:**
1. **Bilingual Speech-to-Timestamp Alignment:** Aligns Hindi, Hinglish, and English words at sub-second timestamps to detect vague quantity triggers (`thoda sa`, `andaaz se`, `itna`, `katori`, `mutthi`) and sensory turning points (`dekho`, `paani sookh`, `ghee chhodne`).
2. **Adaptive 6-Frame FFmpeg Burst Sampling:** Instead of flooding a vision model with hundreds of uniform frames, our Lambda extracts **3×2 timestamped filmstrips (±2s around each detected cue)** plus quantitative RGB/motion telemetry—cutting multimodal token cost by **~86%** while preserving pour duration and utensil fill ratios.
3. **Agentic Utensil Calibration (`AWS Strands Agents`):** Translates deictic pours and scoops into everyday spoons/cups *and* gram/ml weights, alongside visual pan-readiness checkpoints.
4. **Hands-Free Voice Mode & Live Pan Check:** Synthesizes step-by-step Indian English/Hindi voice narration with **Amazon Polly Neural (`Kajal`)** and lets cooks upload a live photo of their pan to compare colour, moisture reduction, and rim sheen against the reference frame.

---

## 2. Production AWS Deployment Architecture (`ap-southeast-2`)

```mermaid
flowchart TB
    User(["Browser / Mobile Cook"])

    subgraph Frontend["AWS Amplify Hosting (Global CloudFront CDN)"]
        NextApp["Next.js 15 Web App\nhttps://andaaz-se-to7v56.amplify.app"]
    end

    subgraph EdgeAPI["Serverless API Tier (ap-southeast-2)"]
        APIGW["Amazon API Gateway (HTTP API v2)\nlvyfsqs3o1.execute-api.ap-southeast-2.amazonaws.com"]
        ApiFn["AndaazApiFunction\nAWS Lambda Container (2 GB RAM · FastAPI + Mangum)"]
        ECR[("Amazon ECR\nLinux amd64 Image:\nFFmpeg + Strands SDK + Whisper")]
    end

    subgraph Workflow["AWS Step Functions — AndaazSeMultimodalCompiler"]
        SFN1["1. StartTranscribeFn\n(AWS Lambda)"]
        SFN2["2. CheckTranscribeFn\n(Poll / Whisper int8 Fallback)"]
        SFN3["3. BurstAndStrandsCompileFn\n(3 GB Lambda · FFmpeg 6-Frame Bursts + AWS Strands Agent)"]
        SFN4["4. SynthesizePollyFn\n(AWS Lambda · Amazon Polly Neural 'Kajal')"]
        SFN1 --> SFN2 --> SFN3 --> SFN4
    end

    subgraph DataAI["Storage & Managed AWS AI Services"]
        S3[("Amazon S3\nandaaz-se-media-764858776266-ap-southeast-2\n(Videos, 3x2 Filmstrips, Peak Frames, Polly MP3s)")]
        DDB[("Amazon DynamoDB\nAndaazSeRecipes (PAY_PER_REQUEST On-Demand)")]
        Polly["Amazon Polly Neural\nVoice: Kajal (en-IN)"]
        Transcribe["Amazon Transcribe / Whisper int8\nBilingual Word Timestamps"]
    end

    User -->|HTTPS| NextApp
    NextApp -->|REST / JSON| APIGW --> ApiFn
    NextApp -->|Direct Presigned PUT / GET| S3
    ECR -.->|Container Image| ApiFn
    ECR -.->|Container Image| SFN3
    ApiFn -->|StartExecution| SFN1
    ApiFn <-->|Read / Write Recipes & Pan Verify| DDB
    ApiFn -->|Live Q&A Audio| Polly
    SFN1 & SFN2 <--> Transcribe
    SFN3 <-->|Read Video / Write 6-Frame Strips| S3
    SFN3 -->|Save Calibrated Recipe| DDB
    SFN4 -->|Synthesize Step Guides| Polly
    SFN4 -->|Store Audio & Mark READY| S3 & DDB
```

### Deployed AWS Services Breakdown
* **AWS Amplify Hosting:** Builds and serves the Next.js 15 editorial UI over AWS CloudFront HTTPS (`amplify.yml`).
* **Amazon API Gateway (HTTP API v2):** Routes REST calls with CORS preflight to `AndaazApiFunction`.
* **AWS Lambda (5 Container Functions via Amazon ECR):** Runs one shared Linux `amd64` container image pre-baked with static `ffmpeg`/`ffprobe`, `AWS Strands Agents`, `FastAPI`, and `faster-whisper` (`/tmp` ephemeral storage).
* **AWS Step Functions (`AndaazSeMultimodalCompiler`):** Orchestrates asynchronous multi-stage video compilation with visual execution tracking and DynamoDB stage checkpointing.
* **Amazon S3:** Stores raw cooking uploads (50 MB cap + 14-day auto-expiration lifecycle rule), extracted 6-frame filmstrips, sensory checkpoint frames, and Polly MP3 voice guides served via presigned URLs.
* **Amazon DynamoDB (`AndaazSeRecipes`):** On-Demand (`PAY_PER_REQUEST`) single-table store with `$0.00` idle cost.
* **Amazon Polly Neural (`Kajal`):** Generates warm Indian English/Hindi hands-free voice guidance for every cooking step and pan check.
* **AWS CDK (`infra/andaaz_stack.py`):** 100% reproducible Infrastructure-as-Code stack.

---

## 3. Local Development Setup

```powershell
# 1. Backend (FastAPI + AWS Strands Agents on :8000)
cd backend
uv sync
.\.venv\Scripts\python.exe scripts/setup_aws_resources.py
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000

# 2. Frontend (Next.js 15 on :3000)
cd ../frontend
npm install
npm run dev
```

---

## 4. Reproducible Cloud Deployment (AWS CDK + Amplify)

```powershell
cd infra
uv venv .venv
uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt
$env:AWS_REGION="ap-southeast-2"
$env:BUILDX_NO_DEFAULT_ATTESTATIONS="1"
npx aws-cdk bootstrap
npx aws-cdk deploy
```
