from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import urllib.request
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
README_PATH = ROOT / "README.md"
USERNAME = os.environ.get("GITHUB_USERNAME", "erict16")
FEATURED_REPO = "ragdoll-mail"
DISPLAY_NAME = "Ragdoll Mail"
MAX_RELEASES = 5


def get_token() -> str:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    if token:
        return token.strip()
    try:
        out = subprocess.check_output(["gh", "auth", "token"], text=True, stderr=subprocess.DEVNULL)
        return out.strip()
    except Exception:
        return ""


def api_get(url: str, token: str) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-profile-builder",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_ragdoll_releases(token: str) -> list[dict[str, str]]:
    items = api_get(
        f"https://api.github.com/repos/{USERNAME}/{FEATURED_REPO}/releases?per_page=15",
        token,
    )
    if not isinstance(items, list):
        return []

    releases: list[dict[str, str]] = []
    for rel in items:
        if rel.get("draft") or rel.get("prerelease"):
            continue
        tag = (rel.get("tag_name") or "").strip()
        published = (rel.get("published_at") or "")[:10]
        if not tag or tag.lower() == "nightly" or not published:
            continue
        releases.append(
            {
                "tag": tag,
                "url": rel["html_url"],
                "published_at": published,
            }
        )
        if len(releases) >= MAX_RELEASES:
            break
    return releases


def render_releases(releases: list[dict[str, str]]) -> str:
    if not releases:
        return "• No releases yet"
    return "<br>".join(
        f"• [{DISPLAY_NAME} {rel['tag']}]({rel['url']}) - {rel['published_at']}"
        for rel in releases
    )


def replace_chunk(content: str, marker: str, chunk: str) -> str:
    pattern = re.compile(
        rf"<!-- {re.escape(marker)} starts -->.*?<!-- {re.escape(marker)} ends -->",
        re.DOTALL,
    )
    replacement = f"<!-- {marker} starts -->\n{chunk}\n<!-- {marker} ends -->"
    return pattern.sub(replacement, content, count=1)


def main() -> None:
    token = get_token()
    content = README_PATH.read_text(encoding="utf-8")

    try:
        releases = fetch_ragdoll_releases(token)
    except Exception as exc:
        print(f"Skipping update due to GitHub API error: {exc}")
        return

    if releases:
        content = replace_chunk(content, "recent_releases", render_releases(releases))

    README_PATH.write_text(content, encoding="utf-8")
    print(f"Updated README: {len(releases)} Ragdoll Mail releases.")


if __name__ == "__main__":
    main()
