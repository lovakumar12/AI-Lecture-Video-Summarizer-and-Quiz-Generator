# AI Lecture Intelligence — Video Summarizer & Quiz Generator

A full-stack, zero-cost-focused AI SaaS platform for students, trainers, and college faculty to turn YouTube lectures or uploaded lecture videos/audio into transcripts, structured summaries, flashcards, study guides, interactive quizzes, and formatted PDF exports.

---

## Core Architecture

- **Frontend:** React + TypeScript + Vite + Tailwind CSS v4 + Recharts
- **Backend:** FastAPI + SQLAlchemy 2.0 + Alembic + ReportLab + FFmpeg (`imageio-ffmpeg`) + `yt-dlp` + `youtube-transcript-api`
- **Database:** SQLite by default (PostgreSQL-ready via `DATABASE_URL`)
- **Local LLM Policy:** Strictly zero local LLMs (no Ollama, no GPU required)
- **Zero-Cost Default:** `free_only_mode = true` by default — blocks paid endpoints and unverified models unless explicitly approved

### Multi-Provider AI Engine (`ai_provider_router.py`)
1. **Google Gemini** (`https://aistudio.google.com/`) — Flash / Flash-Lite / Gemma free-tier models + JSON mode
2. **Groq Cloud** (`https://console.groq.com/`) — Llama 3.3, GPT-OSS, Qwen models + **Groq Whisper** speech-to-text
3. **OpenRouter** (`https://openrouter.ai/`) — Auto-discovers `:free` models and strictly blocks paid models in Free-Only mode
4. **Hugging Face** (`https://huggingface.co/`) — Inference Router with explicit monthly credit availability warnings & user approval gate
5. **Cloudflare Workers AI** (`https://developers.cloudflare.com/workers-ai/`) — Account ID + Token, 10,000 free Neurons/day awareness
6. **NVIDIA NIM** (`https://build.nvidia.com/`) — Developer trial access with health verification

Routing supports **Mode A (Automatic)**, **Mode B (Manual)**, and **Mode C (Fallback)** with rate-limit cooldowns and usage logging.

---

## Quick Start (Local Development)

### 1. Configure Backend Environment
```bash
cd backend
cp .env.example .env
```
Edit `backend/.env` and set strong random values for:
- `SECRET_KEY` (JWT signing secret)
- `ENCRYPTION_MASTER_KEY` (Fernet key or passphrase used to encrypt stored AI provider keys at rest)

> **Security:** Never commit `.env` files or API keys to GitHub. All AI provider API keys are entered in the web UI **Settings** page and encrypted at rest in the database.

### 2. Run Backend
```bash
cd backend
# Create and activate venv, then:
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### 3. Run Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

---

## Configuring Your API Keys

1. Register / sign in on the web app.
2. Open **Settings** (from the sidebar or top-right profile dropdown).
3. For each provider you want to use:
   - Toggle **Enabled**.
   - Paste your API key (and **Account ID** for Cloudflare Workers AI).
   - Click **Test Connection** to verify credentials and dynamically fetch free-tier models.
   - Click **Save Configuration**.
4. Select **Mode A — Automatic** (recommended) with **Free-Only Enforcement** enabled.

---

## Running Tests

Automated unit & API tests (uses mocked HTTP responses via `respx`):
```bash
backend/.venv/Scripts/python.exe -m pytest tests -v
```

Optional live provider verification (skips automatically unless env keys are exported):
```bash
GROQ_API_KEY=... GEMINI_API_KEY=... pytest tests/test_live_providers_optional.py -v
```

---

## Docker & Free-Tier Cloud Deployment

### Docker Compose
```bash
cp backend/.env.example backend/.env
docker compose up --build
```

### Recommended Zero/Low-Cost Cloud Hosting
- **Frontend (`frontend/`):** Deploy to **Cloudflare Pages** or **Vercel** (free static hosting). Set `VITE_API_BASE_URL` to your backend HTTPS URL.
- **Backend (`backend/`):** Deploy the Docker container to **Render** (Free Web Service), **Fly.io**, or **Railway**.
  - *Note on Free Tiers:* Free container tiers often have ephemeral local disks and sleep after inactivity. For production persistence, connect a managed free PostgreSQL database (e.g., **Supabase** or **Neon**) via `DATABASE_URL=postgresql+psycopg://...` and run `alembic upgrade head`.
