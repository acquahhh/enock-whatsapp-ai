# Enock WhatsApp AI Assistant

A personal WhatsApp AI assistant that replies to incoming messages as
**Enock's disclosed AI assistant**, using only information Enock has approved.
It never impersonates Enock, and escalates sensitive or uncertain messages
to him for a personal response.

> **Status:** Phase 1 complete — local frontend + backend scaffold with a
> working health-check connection. WhatsApp, Gemini, and Supabase are added
> in later phases.

---

## Tech Stack

| Layer     | Technology                                  |
| --------- | ------------------------------------------- |
| Frontend  | React, TypeScript, Vite, Tailwind CSS       |
| Backend   | Python, FastAPI, Uvicorn                    |
| Database  | Supabase (later phase)                      |
| AI        | Google Gemini API (later phase)             |
| Messaging | Meta WhatsApp Cloud API (later phase)       |
| Hosting   | Vercel (frontend) + free-tier host (backend)|

---

## Project Structure


---

## Prerequisites

- Python 3.10+
- Node.js 18+ and npm
- Git

---

## Local Setup

### 1. Backend

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload
```

Backend runs at **http://localhost:8000**.
Health check: **http://localhost:8000/api/health**

### 2. Frontend

Open a **second terminal**:

```powershell
cd frontend
npm install
npm run dev
```

Frontend runs at **http://localhost:5173**.

### 3. Environment files

```powershell
# backend
copy backend\.env.example backend\.env

# frontend
copy frontend\.env.example frontend\.env.local
```

Fill in real values in later phases. **Never commit real `.env` files.**
The backend also needs `ADMIN_API_KEY` (a long random string); the dashboard
asks for the same value once.

### Deploying online

See [docs/DEPLOY.md](docs/DEPLOY.md) for the free Render setup (backend,
dashboard and a keep-awake pinger).

### Keys and secrets

- Real keys go only in `backend/.env` (local) or in your host's environment
  settings (deployed). Both `.env` files are ignored by git.
- The `.env.example` files are public and must hold placeholders only.
- The backend reads every key with `os.getenv(...)` and stops with a clear
  error if one is missing.
- If a key ever lands in a commit, treat it as leaked: create a new key
  with the provider and turn the old one off. Deleting the file is not enough,
  because old commits keep it.

---

## Verifying the Connection

With both servers running, open the dashboard at
**http://localhost:5173**. The System Status card should show a green dot
and **"Backend online"**.

---

## Security Notes

- All secrets live in backend environment variables — never in frontend code.
- Only `VITE_`-prefixed, non-secret values go in frontend env files.
- Real `.env` files are git-ignored; only `.env.example` templates are committed.

---

## Roadmap

- **Phase 1** — Local scaffold + health check ✅
- **Phase 2** — Supabase schema + Row Level Security
- **Phase 3** — Gemini-powered replies over approved knowledge base
- **Phase 4** — Meta WhatsApp Cloud API webhook (receive + send)
- **Phase 5** — Admin dashboard: reply modes, human takeover, escalation
- **Phase 6** — Deployment (Vercel + backend host)