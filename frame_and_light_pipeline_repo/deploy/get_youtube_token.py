#!/usr/bin/env python3
"""One-time local helper to generate a YouTube Data & Analytics OAuth2 refresh token.

Prerequisites:
  pip install google-auth-oauthlib
  Download your Desktop OAuth client JSON from Google Cloud Console -> Credentials.

Usage:
  python3 deploy/get_youtube_token.py path/to/client_secret.json
"""

from __future__ import annotations

import json
import sys

from google_auth_oauthlib.flow import InstalledAppFlow  # type: ignore

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python3 deploy/get_youtube_token.py <client_secret.json>", file=sys.stderr)
        sys.exit(1)

    flow = InstalledAppFlow.from_client_secrets_file(sys.argv[1], SCOPES)
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
    print("\nCopy these into your temporary secrets JSON (never commit to git):\n")
    print(
        json.dumps(
            {
                "YOUTUBE_CLIENT_ID": creds.client_id,
                "YOUTUBE_CLIENT_SECRET": creds.client_secret,
                "YOUTUBE_REFRESH_TOKEN": creds.refresh_token,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
