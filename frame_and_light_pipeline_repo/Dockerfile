# Cloud Run Job image for Frame & Light Autonomous Photography Pipeline
# Base image includes pre-installed Chromium + all OS shared libraries.
ARG PLAYWRIGHT_VERSION=1.64.1
FROM mcr.microsoft.com/playwright/python:v${PLAYWRIGHT_VERSION}-noble

ARG PLAYWRIGHT_VERSION=1.64.1
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIPELINE_ENV=cloud \
    DRY_RUN=false \
    STATE_BACKEND=firestore \
    DAILY_SPEND_CAP_USD=0.0 \
    AI_DISCLOSURE_ENABLED=true \
    OUTPUT_DIR=/tmp/photo-pipeline-out \
    ASSETS_DIR=/app/assets

# Install FFmpeg 6.1+ and crisp editorial Inter & DejaVu fonts
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
        fonts-inter \
        fonts-dejavu-core \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && fc-cache -f

WORKDIR /app

# Install Python package + cloud extras (pinning playwright to match base image Chromium revision)
COPY pyproject.toml AGENTS.md ./
COPY src ./src
COPY skills ./skills
COPY assets ./assets

RUN pip install --upgrade pip \
    && pip install "playwright==${PLAYWRIGHT_VERSION}" ".[cloud]"

# Run as non-root user (pwuser is bundled in mcr.microsoft.com/playwright/python)
RUN mkdir -p /tmp/photo-pipeline-out && chown -R pwuser:pwuser /app /tmp/photo-pipeline-out
USER pwuser

ENTRYPOINT ["photo-pipeline"]
CMD ["produce"]
