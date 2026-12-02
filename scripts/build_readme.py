from __future__ import annotations

import html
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
MAX_RELEASES = 4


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


def extract_highlight(body: str) -> str:
    for raw_line in (body or "").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith(("- ", "* ")):
            text = line[2:].strip()
            text = re.sub(r"\s+by\s+@[\w-]+\s+in\s+https?://\S+$", "", text)
            text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
            first_sentence = re.split(r"(?<=[.!?。])\s+", text)[0].strip()
            candidate = first_sentence if len(first_sentence) >= 20 else text
            candidate = candidate.rstrip(".")
            if len(candidate) > 68:
                comma_cut = candidate.rfind(",", 24, 68)
                candidate = candidate[:comma_cut].strip() if comma_cut != -1 else candidate[:67].rstrip() + "…"
            return candidate
    return ""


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
                "highlight": extract_highlight(rel.get("body") or ""),
                "published_at": published,
            }
        )
        if len(releases) >= MAX_RELEASES:
            break
    return releases


def render_releases_table(releases: list[dict[str, str]]) -> str:
    if not releases:
        return "_No releases yet._"

    repo_url = f"https://github.com/{USERNAME}/{FEATURED_REPO}"
    rows = [
        '<table width="1200px">',
        "  <thead>",
        "    <tr>",
        '      <th align="left" colspan="2">Latest Releases</th>',
        f'      <th align="right"><a href="{repo_url}">Ragdoll&nbsp;Mail</a></th>',
        "    </tr>",
        "  </thead>",
        "  <tbody>",
    ]
    for rel in releases:
        tag_esc = html.escape(rel["tag"])
        note_esc = html.escape(rel["highlight"]) if rel["highlight"] else "Release"
        date_esc = html.escape(rel["published_at"]).replace("-", "&#8209;")
        rows.extend(
            [
                "    <tr>",
                f'      <td width="100px"><a href="{rel["url"]}"><code>{tag_esc}</code></a></td>',
                f'      <td width="960px">{note_esc}</td>',
                f'      <td width="140px" align="right"><code>{date_esc}</code></td>',
                "    </tr>",
            ]
        )
    rows.extend(["  </tbody>", "</table>"])
    return "\n".join(rows)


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
        content = replace_chunk(content, "recent_releases", render_releases_table(releases))

    README_PATH.write_text(content, encoding="utf-8")
    print(f"Updated README: {len(releases)} Ragdoll Mail releases.")


if __name__ == "__main__":
    main()
