# Frame & Light — Hard \$0.00 Autonomous Setup Guide (GitHub Actions)

This setup runs your entire autonomous pipeline in the cloud for **strictly \$0.00/month with NO credit card required**—making surprise cloud bills impossible.

---

## Why This Stays Strictly \$0.00 Forever

| Component | Free Allowance | Our Monthly Usage (4 Videos/Week) | Monthly Cost |
| :--- | :--- | :--- | :---: |
| **GitHub Actions (Private Repo)** | `2,000` Linux minutes / month | ~`68` min / month (**3.4%**) | **\$0.00** |
| **GitHub Repository Secrets** | Unlimited encrypted secrets | 12–16 secrets | **\$0.00** |
| **State Machine (`state` branch)** | Included in Git repo | < 1 MB JSON state & reports | **\$0.00** |
| **Neural Voiceover (`edge-tts`)** | Free (`en-US-AndrewNeural`) | 17 voiceovers / month | **\$0.00** |
| **LLM & Search (Gemini AI Studio)** | Free tier (`gemini-2.5-flash`) | ~25 calls / month | **\$0.00** |
| **Instagram Reels Staging (Supabase Free)** | `1 GB` storage, no card required | **0 MB steady-state** (auto-deleted right after upload!) | **\$0.00** |
| **Email Alerts (Gmail SMTP)** | Free via App Password | Failure/quota/token alerts only | **\$0.00** |

---

## Step 1 — Push Repository to a Private GitHub Repo

1. Create a new **private** repository on [github.com/new](https://github.com/new) (e.g., `frame-and-light-pipeline`).
2. Push this codebase:
   ```bash
   cd photo-pipeline
   git init -b main
   git add .
   git commit -m "Initial Frame & Light autonomous pipeline (Vox photo style)"
   git remote add origin https://github.com/<YOUR_USERNAME>/frame-and-light-pipeline.git
   git push -u origin main
   ```
3. In GitHub: go to **Settings → Actions → General → Workflow permissions** and select **Read and write permissions** (so workflows can commit idempotent state updates to the orphan `state` branch).

---

## Step 2 — Set Repository Variables (Safe Dry-Run Start + 1-Click Kill Switch)

Go to **Settings → Secrets and variables → Actions → Variables** and create:

| Variable Name | Initial Value | Purpose |
| :--- | :--- | :--- |
| `PIPELINE_ENABLED` | `true` | **1-click global kill switch** — set to `false` anytime to halt all scheduled jobs immediately |
| `DRY_RUN` | `true` | Keep `true` until you verify your first cloud run, then change to `false` to enable live publishing |
| `SUPABASE_BUCKET` | `reels-staging` | Name of your private Supabase Storage bucket (only needed for Instagram Reels) |

---

## Step 3 — Add Repository Secrets (Zero-Card APIs)

Go to **Settings → Secrets and variables → Actions → Secrets** and add only the credentials you want enabled:

### 3.1 Gemini Free-Tier API Key (Research & Script Agents)
- Go to [aistudio.google.com/apikey](https://aistudio.google.com/apikey) → **Create API key** (no billing needed).
- Add secret: `GEMINI_API_KEY`

### 3.2 YouTube Shorts (Data API v3 + Analytics API)
1. In [Google Cloud Console](https://console.cloud.google.com/) (**no billing required for YouTube Data API v3!**), enable **YouTube Data API v3** and **YouTube Analytics API**.
2. Go to **Google Auth Platform → Audience / OAuth consent screen**, add scopes (`youtube.upload`, `youtube.readonly`, `yt-analytics.readonly`), and click **Publish App ("In Production")** so refresh tokens never expire every 7 days.
3. Create a **Desktop OAuth Client ID**, download `client_secret.json`, and run once locally:
   ```bash
   python3 deploy/get_youtube_token.py client_secret.json
   ```
4. Add secrets: `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN`.

### 3.3 Instagram Reels (Meta Graph API + Free Supabase Staging)
1. **Free Temporary HTTPS Staging (no credit card):**
   - Sign up at [supabase.com](https://supabase.com/) → Create a free project → **Storage → New bucket** named `reels-staging` (keep it **Private**).
   - Copy **Project URL** (`SUPABASE_URL`) and **service_role key** (`SUPABASE_SERVICE_ROLE_KEY`) from **Project Settings → API**.
   - *(The pipeline uploads `video.mp4`, gives Instagram a 2-hour signed URL, and immediately deletes the file after Instagram finishes processing—keeping storage at 0 MB!)*
2. **Meta Developer App:**
   - Convert your Instagram account to Business/Creator, link a Facebook Page, create a Business app on [developers.facebook.com](https://developers.facebook.com/) with `instagram_basic`, `instagram_content_publish`, `instagram_manage_insights`, and `pages_show_list`.
   - Add secrets: `META_APP_ID`, `META_APP_SECRET`, `IG_USER_ID`, `IG_LONG_LIVED_TOKEN`.

### 3.4 TikTok (Official Content Posting API — Inbox Draft Mode)
- Register an app at [developers.tiktok.com](https://developers.tiktok.com/) with Content Posting API (`video.upload`) + Display API (`user.info.basic`, `video.list`), complete OAuth once, and add:
  - `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`, `TIKTOK_REFRESH_TOKEN`
- *(Because unaudited TikTok apps cannot post publicly via Direct Post, the pipeline safely uploads clean MP4 drafts straight to your TikTok app Inbox.)*

### 3.5 Zero-Cost Email Alerts (Gmail SMTP)
- Enable Google 2FA → create an App Password at [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).
- Add secrets: `ALERT_EMAIL_TO`, `GMAIL_SMTP_USER`, `GMAIL_APP_PASSWORD`.

---

## Step 4 — Test in GitHub Actions & Go Live

1. Open the **Actions** tab in your GitHub repository.
2. Click **Produce, QA & Publish (4x/week Europe/Athens)** → **Run workflow** with `dry_run: true`.
3. Download the `video-run-1` artifact from the completed run to confirm the MP4 and `qa_report.json` passed inside GitHub's cloud runner.
4. When ready for autonomous publishing, go to **Settings → Actions → Variables** and change `DRY_RUN` from `true` to `false`.

### Autonomous Schedule (`Europe/Athens`, DST-Adjusted Automatically)
- **Weekly Research:** Mondays `06:00 Europe/Athens` (`.github/workflows/weekly-research.yml`)
- **4×/Week Produce, QA & Publish:** Mon / Wed / Fri / Sun `19:00 Europe/Athens` (`.github/workflows/produce-and-publish.yml`)
- **Daily Analytics & Weight Feedback:** Daily `05:00 Europe/Athens` (`.github/workflows/daily-analytics.yml`)
