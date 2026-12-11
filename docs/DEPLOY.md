# Deploying the WhatsApp AI online (free)

This guide puts the **backend** (FastAPI) and the **dashboard** (React) on
[Render](https://render.com), so the assistant answers WhatsApp messages all
day without your laptop. Every step is yours to do; the commands are for
Windows PowerShell, like the README.

## What you get, and what it costs

| Part | Where | Cost | Limits to know |
| --- | --- | --- | --- |
| Backend | Render free web service | $0 | 512 MB RAM. Sleeps after 15 minutes with no traffic and takes about a minute to wake. 750 free hours a month per Render workspace. |
| Dashboard | Render static site | $0 | Static sites are always free and are served from Render's CDN. |
| Keep-awake pinger | UptimeRobot free | $0 | 50 monitors, one check every 5 minutes. |

Why these choices:

- A sleeping backend would miss or delay WhatsApp messages. UptimeRobot calls
  `/api/keepalive` every 5 minutes, so the backend never reaches 15 idle
  minutes. One always-awake service uses about 744 of the 750 free hours in a
  31-day month, so **don't run a second free web service in the same Render
  workspace** with a pinger on it.
- `/api/keepalive` also makes one tiny database read, because Supabase's free
  plan pauses a project after about a week with little activity.
- The old embedding setup (PyTorch + sentence-transformers) needs more than
  512 MB of RAM. This branch switches to **fastembed**, which runs the same
  `all-MiniLM-L6-v2` model through ONNX Runtime with much less memory. The
  vectors should match the ones already stored in Supabase; step 2 checks it.
- If you ever outgrow the free plan, Render's smallest paid instance is
  $7/month (512 MB, never sleeps), and you can then delete the UptimeRobot
  monitor.

## New environment variables in this branch

| Name | What it is |
| --- | --- |
| `ADMIN_API_KEY` | Long random string. Every dashboard route now needs it in the `X-Admin-Key` header, and the dashboard asks for it once. Without this, anyone who found the backend URL could read your contacts or approve and send drafts. |
| `WHATSAPP_APP_SECRET` | Your Meta app secret. When set, the backend rejects webhook calls that Meta did not sign. Leave it empty locally so `simulate_whatsapp.py` keeps working. |
| `ALLOWED_ORIGINS` | The dashboard URL(s) allowed to call the API from a browser, comma separated. Locally it defaults to `http://localhost:5173,http://localhost:5174`. |
| `EMBEDDING_BACKEND` | `fastembed` (default) or `sentence-transformers` (the old library, only if you install it yourself). |

---

## Step 0. Rotate the keys that were exposed earlier

The Supabase service role key and the OpenRouter key that were once in
`backend/.env.example` are still in old commits. Before going live, make new
ones and turn the old ones off:

- **Supabase:** Project Settings > API Keys > create or roll the service role
  (secret) key.
- **OpenRouter:** openrouter.ai > Keys > create a new key, then delete the old
  one.

Put the new values in your local `backend/.env`. You'll paste them into
Render in step 4.

## Step 1. Get the branch on your laptop

```powershell
cd path\to\enock-whatsapp-ai
git fetch origin
git checkout deploy/render-hosting
```

`git fetch` downloads the new branch from GitHub, and `git checkout` switches
your folder to it.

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
don't deploy yet: the knowledge already in Supabase would then need
re-embedding first (re-saving each document in the dashboard does that).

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
  `ADMIN_API_KEY=...` (this is your **local** admin key; keep it private).
  Also leave `WHATSAPP_APP_SECRET=` empty locally.

Start the backend:

```powershell
uvicorn main:app --reload
```

In a **second terminal**, check the dashboard still builds and runs:

```powershell
cd frontend
npm install
npm run build
npm run dev
```

- `npm run build` runs the TypeScript check and makes the production build,
  which is what Render will do (Render skips the type check, but it's good to
  know it passes).
- Open http://localhost:5173. The dashboard now shows an **Admin key** box.
  Paste the same `ADMIN_API_KEY` and press **Unlock dashboard**. Your panels
  should load as before, and the Assistant Tester should still find knowledge.

## Step 4. Merge, then create the services on Render

1. On GitHub, open the pull request for `deploy/render-hosting`, mark it
   ready, and merge it into `main`.
2. Go to https://render.com and sign up with your GitHub account (choose
   **acquahhh**). Allow Render to see the `enock-whatsapp-ai` repo.
3. In Render, click **New** > **Blueprint**, pick `acquahhh/enock-whatsapp-ai`,
   branch `main`. Render reads `render.yaml` and shows two services:
   `enock-whatsapp-ai-backend` and `enock-whatsapp-ai-dashboard`.
4. Render asks for every value marked `sync: false`. Fill them in:

   | Name | Where to find it |
   | --- | --- |
   | `SUPABASE_URL` | Supabase > Project Settings > API (`https://<ref>.supabase.co`, no slash at the end) |
   | `SUPABASE_SERVICE_ROLE_KEY` | The **new** key from step 0 |
   | `OPENROUTER_API_KEY` | The **new** key from step 0 |
   | `WHATSAPP_VERIFY_TOKEN` | The same verify token you use with Meta now (from your local `.env`) |
   | `WHATSAPP_ACCESS_TOKEN` | Meta app > WhatsApp > API Setup (see the note on token expiry below) |
   | `WHATSAPP_PHONE_NUMBER_ID` | Meta app > WhatsApp > API Setup |
   | `WHATSAPP_APP_SECRET` | Meta app > App settings > Basic > App secret > Show |
   | `ALLOWED_ORIGINS` | `https://enock-whatsapp-ai-dashboard.onrender.com` |
   | `VITE_API_BASE_URL` | `https://enock-whatsapp-ai-backend.onrender.com` |

   `ADMIN_API_KEY` isn't asked: Render generates it for you.

5. Click **Apply**. The first backend build takes several minutes because it
   downloads the model.

If Render gives a service a different URL (it adds a few letters when a name
is taken), open each service's **Environment** page, fix `ALLOWED_ORIGINS`
and `VITE_API_BASE_URL` to the real URLs, and click **Manual Deploy** >
**Deploy latest commit** on both services. The dashboard needs a new build
after any change to `VITE_API_BASE_URL`, because Vite bakes it into the files.

## Step 5. Check the backend is live

```powershell
curl.exe https://enock-whatsapp-ai-backend.onrender.com/api/health
curl.exe https://enock-whatsapp-ai-backend.onrender.com/api/keepalive
```

Both should print `"status":"ok"`. (`curl.exe` and not `curl`, because in
PowerShell `curl` is a different command.)

Then get the admin key Render generated: backend service > **Environment** >
`ADMIN_API_KEY` > reveal and copy it. Open
https://enock-whatsapp-ai-dashboard.onrender.com, paste it into the
**Admin key** box and unlock. You'll do this once per browser.

## Step 6. Point the Meta webhook at the new backend

1. Go to https://developers.facebook.com > **My Apps** > your app >
   **WhatsApp** > **Configuration**.
2. Under **Webhook**, click **Edit**.
3. **Callback URL:** `https://enock-whatsapp-ai-backend.onrender.com/api/whatsapp/webhook`
4. **Verify token:** the same value as `WHATSAPP_VERIFY_TOKEN` on Render.
5. Click **Verify and save**. Meta calls the backend once; if it says it
   couldn't verify, check the token matches exactly and that step 5 passed.
6. Under **Webhook fields**, make sure **messages** is still subscribed.

From now on your laptop's uvicorn no longer receives messages, so you can stop
starting it every day.

## Step 7. Keep the backend awake with UptimeRobot

1. Sign up at https://uptimerobot.com (free plan).
2. **New monitor** > type **HTTP(s)**.
3. **URL:** `https://enock-whatsapp-ai-backend.onrender.com/api/keepalive`
4. **Interval:** 5 minutes. Save.

UptimeRobot also emails you if the backend goes down.

## Step 8. Test end to end

1. From another phone, send your WhatsApp number a message the assistant
   knows about.
2. In Render, open the backend > **Logs**. You should see the
   `POST /api/whatsapp/webhook` request and the reply being sent.
3. In the dashboard, check the message shows up (contacts, drafts or
   escalations, depending on your reply mode).

---

## If something goes wrong

- **Dashboard says "Backend offline":** the backend may still be waking or
  building. Wait a minute and refresh. If it stays offline, check
  `VITE_API_BASE_URL` and that you redeployed the dashboard after changing it.
- **Browser console shows a CORS error:** `ALLOWED_ORIGINS` must be the
  dashboard URL exactly, starting with `https://` and with no slash at the end.
- **"That key was not accepted":** paste `ADMIN_API_KEY` again from the
  backend's Environment page, with no spaces.
- **Meta webhook calls get 403 "Bad signature":** `WHATSAPP_APP_SECRET` is
  wrong. Copy it again from App settings > Basic.
- **Replies stop after a day:** the access token from API Setup is temporary
  (about 24 hours). For an always-on bot, create a permanent token with a
  System User in Meta Business Settings and put that in
  `WHATSAPP_ACCESS_TOKEN`.
- **Render shows "Ran out of memory":** the free 512 MB wasn't enough. Either
  move the backend to Render's $7/month instance (Settings > Instance Type),
  or look at trimming memory further.
- **The backend fell asleep anyway:** check the UptimeRobot monitor is active
  and pointing at `/api/keepalive`, and that no other free web service in
  the workspace used up the 750 hours this month.
