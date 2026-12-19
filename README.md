# Andaaz Se (अंदाज़ से) — Agentic Multimodal Winter Heirloom Recipe Compiler on AWS

> **Built for WeMakeDevs × AWS Winter Hack 2026**  
> *Record your Dadi making winter Gajar ka Halwa, and **Andaaz Se** aligns her Hinglish commentary with adaptive 6-frame video bursts using **AWS Strands Agents** & **Amazon Bedrock Nova Pro**—turning "bas thoda sa ghee daalo" into exact utensils, lab-grade weights, visual doneness checkpoints, and a hands-free Amazon Polly kitchen companion.*

---

## 1. The Winter Problem & Human Story

Every December, students living in chilly hostels or first apartments call home asking how to make *Gajar ka Halwa*, *Adrak-Gud Kadha*, or *Gond ke Laddu*. Elders know these recipes in their hands—not in grams:
- *"Andaaz se thoda sa desi ghee daal lo"* (Put a little ghee by feel)
- *"Jab aisa gehra laal rang dikhe tab doodh daalna"* (Pour milk only when it looks like *this*)

A microphone alone misses the hand gesture, ladle size, and visual sheen in the *kadhai*. **Andaaz Se** solves **The Hard Part**: multimodal temporal alignment between vague Hinglish speech and visual kitchen evidence.

---

## 2. How We Solve "The Hard Part" on AWS

```mermaid
flowchart LR
    Upload["Phone / Webcam Clip"] -->|Presigned PUT| S3[("Amazon S3")]
    S3 --> SFN["AWS Step Functions"]
    SFN --> T["1. Amazon Transcribe\n(hi-IN + en-IN word timestamps)"]
    T --> FF["2. Cue Scanner + FFmpeg Lambda\n(6-frame bursts ±2s @ 'thoda sa' / 'dekho')"]
    FF --> SA["3. AWS Strands Agent\n(Amazon Bedrock Nova Pro Vision Tools)"]
    SA --> P["4. Amazon Polly Neural 'Kajal'\n(Ghee-Hands Step Voice Guides)"]
    SA --> DDB[("Amazon DynamoDB")]
    P --> S3
    DDB --> UI["Next.js Heirloom Studio\n(AWS Amplify)"]
```

1. **Bilingual Hinglish Trigger Scanner (`Amazon Transcribe` + `cue_detector.py`):** Flags word-level timestamps for imprecise measure cues (`थोड़ा / thoda`, `अंदाज़ / andaaz`, `इतना / itna`, `कटोरी / katori`, `मुट्ठी / mutthi`) and sensory cues (`देखो / dekho`, `सूख / sookh`, `घी छोड़ने / ghee chhodne`).
2. **Adaptive 6-Frame Filmstrip Sampling (`FFmpeg` + `Pillow`):** Instead of dumping 300 uniform frames into an LLM, we composite annotated **3×2 timestamped filmstrips** spanning $[t_c - 1.2\text{s},\, t_c + 2.8\text{s}]$ around each cue—cutting vision token cost by **~86%** while capturing pour duration and motion in a single pass.
3. **Utensil-Anchored Visual Calibration (`AWS Strands Agents` + `Amazon Nova Pro`):** Custom Strands `@tool` functions (`inspect_cue_filmstrip`, `register_calibrated_ingredient`, `register_sensory_checkpoint`) anchor scoops and pours against standard Indian vessels (*26 cm kadhai*, *150 ml steel katori*, *15 ml eating chammach*, *240 ml chai tumbler*).
4. **Ghee-Hands Voice Mode & Live "Check My Kadhai" Verifier:** Hands covered in ghee? **Amazon Polly (`Kajal` bilingual voice)** guides every step aloud, answers spoken questions via **Bedrock Nova Lite**, and compares a live photo of your pan side-by-side against Dadi's extracted reference frame.

---

## 3. Quick Start (Local Dev + Real AWS Cloud Services)

### Prerequisites
- Python 3.11+ (`uv`), Node.js 20+, `ffmpeg`, and AWS CLI v2 configured (`ap-southeast-2`).

### Step 1 — Install Dependencies & Generate Demo Videos/Filmstrips
```powershell
# Backend
cd backend
uv sync
uv run python scripts/generate_demo_media.py

# Frontend
cd ../frontend
npm install
```

### Step 2 — Connect Your AWS Account (S3 + DynamoDB + Strands Agents + Polly Kajal)
```powershell
aws configure   # Enter your IAM Access Key, Secret Key, and region: ap-southeast-2
cd backend
.\.venv\Scripts\python.exe scripts/setup_aws_resources.py
```

### Step 3 — Run Locally
```powershell
# Terminal 1 (FastAPI + Strands Agent server on :8000)
cd backend
uv run uvicorn app.main:app --reload --port 8000

# Terminal 2 (Next.js Winter Heirloom Studio on :3000)
cd frontend
npm run dev
```

---

## 4. Full Serverless Cloud Deployment (AWS CDK + AWS Amplify)

Deploy the entire **AWS Step Functions + Lambda Container + API Gateway + DynamoDB + S3** stack:
```powershell
cd infra
pip install -r requirements.txt
cdk bootstrap
cdk deploy
```
Then connect the repository to **AWS Amplify Hosting** (uses root `amplify.yml`) and set environment variable `NEXT_PUBLIC_API_URL` to the `ApiUrl` output from `cdk deploy`.
