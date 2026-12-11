#!/usr/bin/env python3
"""Official Meta / Instagram Graph API OAuth helper ($0.00).

Safely authorizes Instagram Reels publishing via Meta's official OAuth flow
(no password sharing, no headless browser login, zero ban risk):
  1. Generates an official Meta OAuth consent link, OR takes a short-lived EAA... token from Graph API Explorer.
  2. Exchanges a short-lived token for a 60-day long-lived token (when META_APP_ID + META_APP_SECRET are provided).
  3. Automatically discovers your real 178414... Instagram Business Account ID across linked Facebook Pages.
  4. Live-verifies GET /{ig_user_id}/content_publishing_limit (200 OK) so Reels publishing is guaranteed ready.
  5. Optionally saves IG_USER_ID + IG_LONG_LIVED_TOKEN to local .env (chmod 600, gitignored) for Antigravity runs.

Usage:
  # 1) Build official browser login URL:
  python3 deploy/get_instagram_token.py --login-url --app-id <META_APP_ID>

  # 2) Exchange token -> discover 178414... IG_USER_ID -> live-verify publishing -> save to .env:
  python3 deploy/get_instagram_token.py --token <EAA_TOKEN> [--app-id <ID> --app-secret <SECRET>] [--save-env]
"""

from __future__ import annotations

import argparse
import os
import sys
import urllib.parse
from pathlib import Path

import httpx

GRAPH_BASE = "https://graph.facebook.com/v23.0"
REQUIRED_SCOPES = [
    "instagram_basic",
    "instagram_content_publish",
    "pages_show_list",
    "pages_read_engagement",
]


def build_oauth_login_url(app_id: str, redirect_uri: str = "https://developers.facebook.com/tools/explorer/callback") -> str:
    params = {
        "client_id": app_id.strip(),
        "redirect_uri": redirect_uri,
        "scope": ",".join(REQUIRED_SCOPES),
        "response_type": "token",
    }
    return f"https://www.facebook.com/v23.0/dialog/oauth?{urllib.parse.urlencode(params)}"


def exchange_for_long_lived_token(short_token: str, app_id: str, app_secret: str) -> tuple[str, int | None]:
    """Exchange a 1-hour Meta user token for a 60-day long-lived token."""
    resp = httpx.get(
        f"{GRAPH_BASE}/oauth/access_token",
        params={
            "grant_type": "fb_exchange_token",
            "client_id": app_id.strip(),
            "client_secret": app_secret.strip(),
            "fb_exchange_token": short_token.strip(),
        },
        timeout=20.0,
    )
    if resp.is_error:
        raise RuntimeError(f"Long-lived token exchange failed ({resp.status_code}): {resp.text}")
    data = resp.json()
    return str(data["access_token"]), int(data["expires_in"]) if data.get("expires_in") else None


def discover_instagram_accounts(token: str) -> list[dict[str, str]]:
    """Find linked Instagram Business/Creator accounts via Direct Instagram Login (IGA...) or Facebook Pages (EAA...)."""
    if token.startswith("IGA"):
        resp = httpx.get(
            "https://graph.instagram.com/v23.0/me",
            params={"fields": "user_id,id,username,name,account_type", "access_token": token},
            timeout=20.0,
        )
        if resp.is_error:
            raise RuntimeError(f"GET graph.instagram.com/me failed ({resp.status_code}): {resp.text}")
        d = resp.json()
        ig_id = str(d.get("user_id") or d.get("id") or "")
        if not ig_id:
            return []
        return [
            {
                "page_id": "direct_instagram_login",
                "page_name": f"Direct Instagram Login ({d.get('account_type', 'PROFESSIONAL')})",
                "ig_user_id": ig_id,
                "ig_username": str(d.get("username", "")),
                "ig_name": str(d.get("name", "")),
            }
        ]

    resp = httpx.get(
        f"{GRAPH_BASE}/me/accounts",
        params={
            "fields": "id,name,instagram_business_account{id,username,name},connected_instagram_account{id,username,name}",
            "access_token": token,
        },
        timeout=20.0,
    )
    if resp.is_error:
        raise RuntimeError(f"GET /me/accounts failed ({resp.status_code}): {resp.text}")

    found: list[dict[str, str]] = []
    for page in resp.json().get("data", []):
        ig = page.get("instagram_business_account") or page.get("connected_instagram_account")
        if isinstance(ig, dict) and ig.get("id"):
            found.append(
                {
                    "page_id": str(page.get("id", "")),
                    "page_name": str(page.get("name", "")),
                    "ig_user_id": str(ig["id"]),
                    "ig_username": str(ig.get("username", "")),
                    "ig_name": str(ig.get("name", "")),
                }
            )
    return found


def verify_publishing_limit(ig_user_id: str, token: str) -> dict:
    """Confirm Instagram Reels publishing endpoint returns 200 OK."""
    base = "https://graph.instagram.com/v23.0" if token.startswith("IGA") else GRAPH_BASE
    resp = httpx.get(
        f"{base}/{ig_user_id}/content_publishing_limit",
        params={"fields": "quota_usage,config", "access_token": token},
        timeout=20.0,
    )
    if resp.is_error:
        raise RuntimeError(f"Publishing check failed ({resp.status_code}): {resp.text}")
    return resp.json()


def upsert_env_file(env_path: Path, updates: dict[str, str]) -> None:
    """Safely upsert key=value pairs into local .env with chmod 600 permissions."""
    lines: list[str] = []
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()

    remaining = dict(updates)
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        matched_key = None
        for k in list(remaining.keys()):
            if stripped.startswith(f"{k}="):
                matched_key = k
                break
        if matched_key is not None:
            new_lines.append(f"{matched_key}={remaining.pop(matched_key)}")
        else:
            new_lines.append(line)

    for k, v in remaining.items():
        new_lines.append(f"{k}={v}")

    env_path.write_text("\n".join(new_lines).rstrip() + "\n", encoding="utf-8")
    os.chmod(env_path, 0o600)


def main() -> int:
    parser = argparse.ArgumentParser(description="Official Instagram Graph API OAuth & verification helper.")
    parser.add_argument("--login-url", action="store_true", help="Print official Meta OAuth browser login URL.")
    parser.add_argument("--app-id", default=os.getenv("META_APP_ID", ""), help="Meta App ID.")
    parser.add_argument("--app-secret", default=os.getenv("META_APP_SECRET", ""), help="Meta App Secret (for 60-day exchange).")
    parser.add_argument("--token", default="", help="Access token from Meta OAuth or Graph API Explorer (EAA...).")
    parser.add_argument("--ig-user-id", default="", help="Optional explicit 178414... IG User ID.")
    parser.add_argument("--save-env", action="store_true", help="Save verified IG_USER_ID and IG_LONG_LIVED_TOKEN into ./.env (chmod 600).")
    parser.add_argument("--env-file", type=Path, default=Path(".env"), help="Target .env path.")
    args = parser.parse_args()

    if args.login_url:
        if not args.app_id:
            print("ERROR: --app-id is required for --login-url", file=sys.stderr)
            return 1
        print("\nOpen this official Meta OAuth login URL in your browser:\n")
        print(build_oauth_login_url(args.app_id))
        print("\nAfter clicking Allow, copy the access_token=EAA... from the URL bar (or Graph API Explorer).")
        return 0

    token = args.token.strip()
    if not token:
        print("ERROR: Provide --token <EAA_TOKEN> (or use --login-url --app-id <META_APP_ID>).", file=sys.stderr)
        return 1

    # Step 1: Exchange for 60-day long-lived token when App ID + Secret are available
    if args.app_id and args.app_secret and not token.startswith("IGA"):
        print("Exchanging short-lived token for 60-day long-lived token...")
        token, expires_in = exchange_for_long_lived_token(token, args.app_id, args.app_secret)
        days = round(expires_in / 86400, 1) if expires_in else 60.0
        print(f"OK: Long-lived token acquired (valid ~{days} days).")

    # Step 2: Discover linked 178414... Instagram Business Account ID
    ig_user_id = args.ig_user_id.strip()
    if not ig_user_id:
        accounts = discover_instagram_accounts(token)
        if not accounts:
            print(
                "\nNo linked Instagram Business Account found on /me/accounts.\n"
                "Fix:\n"
                "  1. Switch your Instagram account to Professional (Creator or Business) in the Instagram app.\n"
                "  2. Link it to a Facebook Page (Facebook Page -> Settings -> Linked accounts -> Instagram).\n"
                "  3. Re-run this script with your token.",
                file=sys.stderr,
            )
            return 2
        print("\nFound linked Instagram Business account(s):")
        for idx, acc in enumerate(accounts):
            print(f"  [{idx}] @{acc['ig_username']} ({acc['ig_name']}) | IG_USER_ID={acc['ig_user_id']} | Page={acc['page_name']}")
        ig_user_id = accounts[0]["ig_user_id"]

    # Step 3: Live-verify Reels publishing access
    limit_info = verify_publishing_limit(ig_user_id, token)
    usage = (limit_info.get("data") or [{}])[0].get("quota_usage", 0)
    print(f"\nLIVE VERIFICATION PASSED (200 OK)! IG_USER_ID={ig_user_id} | 24h publish quota used: {usage}/100")

    if args.save_env:
        updates = {
            "IG_USER_ID": ig_user_id,
            "IG_LONG_LIVED_TOKEN": token,
        }
        if args.app_id:
            updates["META_APP_ID"] = args.app_id.strip()
        if args.app_secret:
            updates["META_APP_SECRET"] = args.app_secret.strip()
        upsert_env_file(args.env_file, updates)
        print(f"Saved credentials securely to {args.env_file.resolve()} (chmod 600).")

    print("\nAlso update these 2 GitHub Secrets for 24/7 scheduled posting:")
    print(f"  IG_USER_ID           = {ig_user_id}")
    print(f"  IG_LONG_LIVED_TOKEN  = {token[:14]}...{token[-8:]} (full token printed below if not saved)")
    if not args.save_env:
        print(f"\nFull IG_LONG_LIVED_TOKEN:\n{token}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
