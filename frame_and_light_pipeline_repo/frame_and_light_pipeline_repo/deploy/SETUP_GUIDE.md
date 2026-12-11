# Frame & Light — Step-by-Step Cloud Deployment & Credential Setup Guide

This guide walks you through deploying the autonomous **Frame & Light** pipeline to **Google Cloud Platform (GCP)** configured for **strict \$0.00 / Always Free operation**, plus obtaining official credentials for Gemini, ElevenLabs (optional), YouTube Shorts, Instagram Reels, TikTok, and Gmail SMTP alerting.

---

## 1. Zero-Cost Architecture Breakdown (4 Videos / Week ≈ 17 Videos / Month)

| Component | GCP / External Always Free Allowance | Pipeline Usage (17 Videos/mo) | Est. Monthly Cost |
| :--- | :--- | :--- | :---: |
| **Cloud Run Jobs (`us-central1`)** | `180,000` vCPU-sec & `360,000` GiB-sec / mo | ~`6,120` vCPU-sec & `12,240` GiB-sec (~3.4%) | **\$0.00** |
| **Cloud Scheduler** | **3 free jobs** per billing account | Exactly **3 jobs** (`research`, `produce`, `analytics`) | **\$0.00** |
| **Firestore Native (`us-central1`)** | 1 GiB storage, 50k reads & 20k writes/day | < 5 MB storage, < 200 ops/day | **\$0.00** |
| **Cloud Storage (`us-central1`)** | 5 GB Standard, 1 GB egress/mo | ~360 MB/mo with **30-day auto-delete** | **\$0.00** |
| **Secret Manager** | **6 active secret versions** + 10k ops/mo | **1 packed JSON secret** (`PIPELINE_SECRETS_JSON`) | **\$0.00** |
| **Cloud Build** | 120 build-minutes / day | ~5 min per deploy | **\$0.00** |
| **Voiceover (`edge-tts`)** | Free neural voices (`en-US-AndrewNeural`) | 17 voiceovers/mo (ElevenLabs optional) | **\$0.00** |
| **LLM & Search (`Gemini API`)** | Free tier via Google AI Studio (`gemini-2.5-flash`) | ~25 requests/mo | **\$0.00** |
| **Email Alerts (`Gmail SMTP`)** | Free via Gmail App Password | Failure/quota/token alerts only | **\$0.00** |
| **Artifact Registry (`us-central1`)** | 500 MB free (`$0.10/GB-mo` overage) | ~1.8–2.2 GB Playwright Chromium image (1 tag kept) | **~\$0.15** *(covered by \$300 trial credit or \$0 via public GHCR)* |

> [!TIP]
> **Critical Always-Free Rule:** Always keep `GCP_REGION=us-central1` (Iowa). Deploying Cloud Run, Firestore, or GCS to a European region immediately leaves the Always Free tier. Your **Cloud Scheduler cron triggers still run in `Europe/Athens` timezone** regardless of the compute region!

---

## 2. Step-by-Step GCP Project Setup

1. **Create a GCP Project:** Go to [Google Cloud Console](https://console.cloud.google.com/) → New Project (e.g., `frame-and-light-prod`).
2. **Attach Billing Account (required for Always Free services as of 2026):**
   - Go to **Billing → Link a billing account**.
   - **Immediately create a \$1.00 Budget Alert:** Billing → **Budgets & alerts → Create Budget**, set target amount `\$1.00` with email notifications at `50%`, `90%`, `100%`.
3. **Install & Authenticate `gcloud` CLI** on your local machine:
   ```bash
   gcloud auth login
   gcloud auth application-default login
   export GCP_PROJECT_ID="your-gcp-project-id"
   ```

---

## 3. External API Credentials Setup

Copy `deploy/secrets.template.json` to a temporary file outside the repo (e.g. `/tmp/secrets.json`) and fill in each section below. **Never commit `/tmp/secrets.json` to Git.**

### 3.1 Google Gemini API (Free Tier — \$0.00)
1. Visit [Google AI Studio](https://aistudio.google.com/apikey) and click **Create API key**.
2. Paste into `"GEMINI_API_KEY"` in `/tmp/secrets.json`.
   *(With `DAILY_SPEND_CAP_USD=0.0`, the pipeline uses free-tier Gemini for Research + Script generation and falls back cleanly if quota is ever hit.)*

### 3.2 Voiceover — Zero-Cost `edge-tts` (Default) vs. Optional ElevenLabs
- **\$0.00 Default:** Leave `"ELEVENLABS_API_KEY": ""` empty. The pipeline automatically uses `edge-tts` (`en-US-AndrewNeural`) with exact `WordBoundary` timestamps at **\$0.00**.
- **Optional Paid Upgrade (ElevenLabs):**
  1. Create an account at [elevenlabs.io](https://elevenlabs.io/), open **Profile → API Keys**, and copy your key into `"ELEVENLABS_API_KEY"`.
  2. Pick a narrator voice ID from the Voice Library (e.g., `pNInz6obpgDQGcFmaJgB`) and set `"ELEVENLABS_VOICE_ID"`.
  3. Raise Firestore `config/system.daily_spend_cap_usd` above `0.0` (e.g., `1.0`) so the guardrail permits paid ElevenLabs calls (`stability: 0.45`, `similarity_boost: 0.78`, `style: 0.35` via `/with-timestamps`).

### 3.3 YouTube Shorts (YouTube Data API v3 & Analytics API)
1. In Google Cloud Console (**APIs & Services → Library**), enable:
   - **YouTube Data API v3**
   - **YouTube Analytics API**
2. Go to **Google Auth Platform → Audience / OAuth consent screen**:
   - Choose **External** (or Internal if using Google Workspace), fill app name (`Frame & Light Uploader`), and add scopes:
     - `https://www.googleapis.com/auth/youtube.upload`
     - `https://www.googleapis.com/auth/youtube.readonly`
     - `https://www.googleapis.com/auth/yt-analytics.readonly`
   - **CRITICAL:** Click **Publish App ("In Production")**! If left in *"Testing"* mode, Google revokes your OAuth refresh token every **7 days**.
   - *(Note: Per YouTube's late-2026 policy update, unverified projects are no longer locked to private uploads on `videos.insert`—`public` uploads work immediately within the 100 `videos.insert`/day quota bucket.)*
3. Go to **Credentials → Create Credentials → OAuth client ID → Desktop app**, download `client_secret.json`, and run:
   ```bash
   python3 deploy/get_youtube_token.py /path/to/client_secret.json
   ```
4. Sign into your brand-new YouTube channel in the browser and copy `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, and `YOUTUBE_REFRESH_TOKEN` into `/tmp/secrets.json`.

### 3.4 Instagram Reels (Meta Graph API)
1. Convert your brand-new Instagram account to a **Professional (Business or Creator)** account and link it to a **Facebook Page**.
2. Create an app at [developers.facebook.com](https://developers.facebook.com/) → **App Type: Business** → add **Instagram Graph API**.
3. Request/grant permissions on your own account:
   - `instagram_basic`
   - `instagram_content_publish`
   - `instagram_manage_insights`
   - `pages_show_list`
   - `pages_read_engagement`
4. Generate a **Long-Lived Token** (60-day expiry) via Graph API Explorer (or create a **Meta Business System User** non-expiring token in Business Settings → System Users — strongly recommended for unattended automation!).
5. Query `GET https://graph.facebook.com/v23.0/me/accounts` → fetch linked `instagram_business_account.id` and fill `META_APP_ID`, `META_APP_SECRET`, `IG_USER_ID`, and `IG_LONG_LIVED_TOKEN` in `/tmp/secrets.json`.
   - *Limits:* 100 API-published posts per rolling 24h window. The pipeline uploads `video.mp4` to GCS and passes a 2-hour v4 signed HTTPS URL to Meta's container endpoint automatically.

### 3.5 TikTok (Official Content Posting API — Inbox Draft Mode)
1. Register your app at [developers.tiktok.com](https://developers.tiktok.com/).
2. Add **Login Kit**, **Content Posting API** (`video.upload` scope), and **Display API** (`user.info.basic`, `video.list` scopes).
3. Complete OAuth2 authorization once for your brand-new TikTok account to obtain a refresh token (`365-day` lifetime; access tokens auto-refresh every 24h).
4. Fill `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`, and `TIKTOK_REFRESH_TOKEN` in `/tmp/secrets.json`.
   - **Why `inbox_draft` is default:** Unaudited TikTok clients cannot post publicly via Direct Post (forced to `SELF_ONLY`). With `TIKTOK_MODE=inbox_draft`, the pipeline uses `/v2/post/publish/inbox/video/init/` (limit: 5 pending shares/24h) so every finished MP4 lands cleanly in your TikTok app Inbox ready for a 1-tap publish.
   - **Optional Audited Direct Posting:** If you later connect an audited third-party scheduler API, set `TIKTOK_MODE=audited_scheduler` and populate `TIKTOK_AUDITED_SCHEDULER_URL` + `TIKTOK_AUDITED_SCHEDULER_KEY`.

### 3.6 Zero-Cost Email Alerting (Gmail SMTP)
1. Enable **2-Step Verification** on your Google account.
2. Create an **App Password** at [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords) (name: `Frame & Light Pipeline`).
3. Populate `ALERT_EMAIL_TO`, `GMAIL_SMTP_USER`, and `GMAIL_APP_PASSWORD` in `/tmp/secrets.json`.

---

## 4. Deploy to Google Cloud

From the root of `/home/antigravity/photo-pipeline`:

```bash
# 1. Provision GCP resources, build Docker image, deploy 3 Cloud Run Jobs + 3 Cloud Schedulers
export GCP_PROJECT_ID="your-gcp-project-id"
./deploy/deploy.sh

# 2. Upload single packed secret bundle (1 Secret Manager version = $0.00) & seed Firestore config
./deploy/init_secrets.sh /tmp/secrets.json
rm -f /tmp/secrets.json
```

---

## 5. Verification & Operations

### Verify Each Cloud Run Job Manually
```bash
# 1. Run weekly Research Agent in the cloud
gcloud run jobs execute photo-pipeline-research --region=us-central1 --wait

# 2. Inspect Firestore topics collection, then trigger one Production + QA + Publish run
gcloud run jobs execute photo-pipeline-produce --region=us-central1 --wait

# 3. Run Analytics & Weekly Report job
gcloud run jobs execute photo-pipeline-analytics --region=us-central1 --wait
```

### Emergency Global Kill Switch
Immediately pause or resume all scheduled cloud executions via Firestore `config/system.enabled`:
```bash
./deploy/kill_switch.sh off   # Halts all scheduled runs cleanly
./deploy/kill_switch.sh on    # Resumes scheduled runs
```

### Schedule Summary (`Europe/Athens`)
- **Weekly Research:** Mondays `06:00` (`photo-pipeline-weekly-research`)
- **4×/Week Produce, QA & Publish:** Mon / Wed / Fri / Sun `19:00` (`photo-pipeline-publish-4x`)
- **Daily Analytics & Token Health:** Daily `05:00` (`photo-pipeline-daily-analytics`)
