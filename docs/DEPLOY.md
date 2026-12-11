# Deploying the WhatsApp AI online

This guide puts the **backend** (FastAPI) on [Fly.io](https://fly.io) and the
**dashboard** (React) on [Vercel](https://vercel.com), so the assistant answers
WhatsApp messages all day without your laptop. Every step is yours to do; the
commands are for Windows PowerShell, like the README.

## What you get, and what it costs

| Part | Where | Cost | Limits to know |
| --- | --- | --- | --- |
| Backend | Fly.io, one `shared-cpu-1x` machine with 512 MB in Amsterdam | About $3.80 a month, covered by Fly's free $5 of usage each month | Fly needs a card on file before it gives the $5. The machine never sleeps. If a month's usage goes over $5, Fly bills the difference instead of stopping the app. |
| Dashboard | Vercel Hobby plan | $0 | 100 GB of data transfer a month, far more than a personal dashboard uses. |

Why these choices:

- The backend has to be awake whenever WhatsApp sends a message. Fly's
  machine stays on all the time (`auto_stop_machines = "off"` in
  `backend/fly.toml`), so there's no pinger to set up and no wake-up delay.
- 512 MB is enough because the backend now uses **fastembed** (the same
  `all-MiniLM-L6-v2` model, run through ONNX Runtime) instead of PyTorch.
- The `Dockerfile` in `backend/` is a standard container, so the same backend
  can later move to any host that runs Docker images.

## Environment variables

The backend reads these. Secrets are set with `fly secrets set` and never go
in git.

| Name | Secret? | What it is |
| --- | --- | --- |
| `SUPABASE_URL` | yes | Supabase > Project Settings > API (`https://<ref>.supabase.co`, no slash at the end) |
| `SUPABASE_SERVICE_ROLE_KEY` | yes | Supabase service role (secret) key |
| `OPENROUTER_API_KEY` | yes | OpenRouter key |
| `WHATSAPP_VERIFY_TOKEN` | yes | The verify token you use with Meta now |
| `WHATSAPP_ACCESS_TOKEN` | yes | Meta app > WhatsApp > API Setup |
| `WHATSAPP_PHONE_NUMBER_ID` | yes | Meta app > WhatsApp > API Setup |
| `WHATSAPP_APP_SECRET` | yes | Meta app > App settings > Basic > App secret. When set, the backend rejects webhook calls that Meta did not sign. Leave it empty locally so `simulate_whatsapp.py` keeps working. |
| `ADMIN_API_KEY` | yes | A long random string. Every dashboard route needs it, and the dashboard asks for it once per browser. |
| `ALLOWED_ORIGINS` | no | The dashboard's URL, e.g. `https://enock-whatsapp-ai.vercel.app` |
| `OPENROUTER_MODEL`, `EMBEDDING_BACKEND` | no | Already set in `backend/fly.toml` |

The dashboard reads one value, `VITE_API_BASE_URL` (the backend's URL), which
you set in Vercel.

---

## Step 0. Rotate the keys that were exposed earlier

The Supabase service role key and the OpenRouter key that were once in
`backend/.env.example` are still in old commits. Before going live, make new
ones and turn the old ones off:

- **Supabase:** Project Settings > API Keys > create or roll the service role
  (secret) key.
- **OpenRouter:** openrouter.ai > Keys > create a new key, then delete the old
  one.

Put the new values in your local `backend/.env`.

## Step 1. Get the latest code

```powershell
cd path\to\enock-whatsapp-ai
git checkout main
git pull
```

`git pull` downloads what was merged on GitHub (including this guide).

## Step 2. Check the new embeddings match the old ones

Run this in your **existing** backend venv, which still has
sentence-transformers installed:

```powershell
cd backend
.\venv\Scripts\Activate.ps1
pip install fastembed==0.9.1
python compare_embeddings.py
```

- `pip install fastembed==0.9.1` adds the new, lighter embedding library.
- `compare_embeddings.py` embeds four sample messages with both libraries and
  prints how similar the two vectors are.

Every line should start with **0.9999** or higher. If any line is lower,
don't deploy yet: the knowledge already in Supabase would need re-embedding
first (re-saving each document in the dashboard does that).

## Step 3. Run it locally with the new setup

```powershell
pip install -r requirements.txt
python download_model.py
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

- The new `requirements.txt` is much shorter (no PyTorch).
- `download_model.py` saves the model in `backend\.model_cache` (git ignores
  this folder).
- The last command prints a random string. Open `backend\.env` and add it as
  `ADMIN_API_KEY=...`. Leave `WHATSAPP_APP_SECRET=` empty locally.

Start the backend:

```powershell
uvicorn main:app --reload
```

In a **second terminal**, check the dashboard builds and runs:

```powershell
cd frontend
npm install
npm run build
npm run dev
```

Open http://localhost:5173, paste your `ADMIN_API_KEY` into the **Admin key**
box and press **Unlock dashboard**. The panels should load as before, and the
Assistant Tester should still find knowledge.

## Step 4. Set up Fly.io and deploy the backend

Install the Fly command line tool (official installer), then close and reopen
PowerShell so the `fly` command is found:

```powershell
iwr https://fly.io/install.ps1 -useb | iex
```

Create your account and sign in (this opens the browser):

```powershell
fly auth signup
```

In the Fly dashboard, go to **Billing** and add a card. Fly gives the $5 of
free usage each month only after a card is on file.

Create the app. The name must be unique on Fly:

```powershell
cd path\to\enock-whatsapp-ai\backend
fly apps create enock-whatsapp-ai
```

If it says the name is taken, pick another (for example
`enock-whatsapp-ai-acq`), run the command again with it, and change the
`app = "..."` line at the top of `backend/fly.toml` to the same name.

Make a **new** admin key for the live server (different from your local one):

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Set the secrets. Replace each `...` with the real value; quotes keep special
characters safe:

```powershell
fly secrets set SUPABASE_URL="..." SUPABASE_SERVICE_ROLE_KEY="..." OPENROUTER_API_KEY="..."
fly secrets set WHATSAPP_VERIFY_TOKEN="..." WHATSAPP_ACCESS_TOKEN="..." WHATSAPP_PHONE_NUMBER_ID="..." WHATSAPP_APP_SECRET="..."
fly secrets set ADMIN_API_KEY="..."
```

`fly secrets set` stores each value encrypted on Fly; it never goes into git or
the image. (PowerShell keeps a history of typed commands. If you'd rather not
leave keys there, you can add the same secrets on the app's **Secrets** page in
the Fly dashboard instead.)

Deploy:

```powershell
fly deploy --ha=false
```

- `fly deploy` builds the `Dockerfile`, downloads the model into the image
  and starts the machine. The first build takes several minutes.
- `--ha=false` makes **one** machine. Without it, Fly starts two for
  redundancy, which doubles the cost and goes past the free $5.

Check it:

```powershell
fly status
curl.exe https://enock-whatsapp-ai.fly.dev/api/health
curl.exe https://enock-whatsapp-ai.fly.dev/api/keepalive
```

Both `curl.exe` lines should print `"status":"ok"` (use your app name in the
URL if you changed it). `curl.exe` and not `curl`, because in PowerShell
`curl` is a different command. `fly status` should show **one** machine,
`started`. If something fails, `fly logs` shows what the server printed.

## Step 5. Deploy the dashboard on Vercel

1. Go to https://vercel.com and sign up with your GitHub account
   (**acquahhh**). Choose the free Hobby plan.
2. Click **Add New** > **Project**, and import `acquahhh/enock-whatsapp-ai`.
3. Next to **Root Directory**, click **Edit** and choose `frontend`.
   Vercel reads `frontend/vercel.json` for the build settings.
4. Open **Environment Variables** and add
   `VITE_API_BASE_URL` = `https://enock-whatsapp-ai.fly.dev` (your app's URL,
   no slash at the end).
5. Click **Deploy**. When it finishes, Vercel shows the dashboard's address,
   such as `https://enock-whatsapp-ai.vercel.app`.

Now allow that address to call the backend:

```powershell
cd path\to\enock-whatsapp-ai\backend
fly secrets set ALLOWED_ORIGINS="https://enock-whatsapp-ai.vercel.app"
```

Use the exact address Vercel showed, with no slash at the end. Fly restarts
the machine with the new setting.

Open the dashboard address, paste the **live** `ADMIN_API_KEY` from step 4
into the **Admin key** box and unlock. You do this once per browser.

If you change `VITE_API_BASE_URL` later, redeploy the dashboard in Vercel
(**Deployments** > **...** > **Redeploy**), because Vite bakes it into the
files at build time.

## Step 6. Point the Meta webhook at the new backend

1. Go to https://developers.facebook.com > **My Apps** > your app >
   **WhatsApp** > **Configuration**.
2. Under **Webhook**, click **Edit**.
3. **Callback URL:** `https://enock-whatsapp-ai.fly.dev/api/whatsapp/webhook`
4. **Verify token:** the same value as the `WHATSAPP_VERIFY_TOKEN` secret.
5. Click **Verify and save**. If Meta can't verify, check the token matches
   exactly and that the health check in step 4 passed.
6. Under **Webhook fields**, make sure **messages** is still subscribed.

From now on your laptop's uvicorn no longer receives messages, so you can stop
starting it every day.

## Step 7. Test end to end

1. From another phone, send your WhatsApp number a message the assistant
   knows about.
2. Run `fly logs` in the `backend` folder. You should see the
   `POST /api/whatsapp/webhook` request and the reply being sent.
3. In the dashboard, check the message shows up (contacts, drafts or
   escalations, depending on your reply mode).

## Step 8 (optional). Stop Supabase pausing in quiet weeks

Supabase's free plan pauses a project after about a week with little database
activity. If the bot might go a week without messages, add a free
[UptimeRobot](https://uptimerobot.com) **HTTP(s)** monitor for
`https://enock-whatsapp-ai.fly.dev/api/keepalive` every 5 minutes. That
endpoint makes one tiny database read and returns no data.

## Updating later

After you push new backend code to GitHub, deploy it with:

```powershell
cd backend
fly deploy --ha=false
```

Vercel rebuilds the dashboard on its own whenever `main` changes.

---

## If something goes wrong

- **Dashboard says "Backend offline":** check `VITE_API_BASE_URL` in Vercel and
  that you redeployed after changing it. `fly status` shows whether the
  machine is running.
- **Browser console shows a CORS error:** `ALLOWED_ORIGINS` must be the
  dashboard address exactly, starting with `https://` and with no slash at
  the end.
- **"That key was not accepted":** set the key again with
  `fly secrets set ADMIN_API_KEY="..."` and paste the same value.
- **Meta webhook calls get 403 "Bad signature":** `WHATSAPP_APP_SECRET` is
  wrong. Copy it again from App settings > Basic.
- **Replies stop after a day:** the access token from API Setup is temporary
  (about 24 hours). For an always-on bot, create a permanent token with a
  System User in Meta Business Settings and set it as `WHATSAPP_ACCESS_TOKEN`.
- **`fly logs` shows "Out of memory" and the machine restarts:** give it 1 GB
  with `fly scale memory 1024`. That costs more than the free $5 (Fly's
  pricing lists 1 GB in Frankfurt at $7.73 a month), so expect a small bill.
- **`fly status` shows two machines:** remove the extra one with
  `fly scale count 1`, or the cost doubles.
