from __future__ import annotations

import html
import json
import os
import pathlib
import re
import subprocess
import urllib.error
import urllib.request
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
README_PATH = ROOT / "README.md"
USERNAME = os.environ.get("GITHUB_USERNAME", "erict16")
MAX_RELEASES = 6

DISPLAY_NAMES = {
    "ragdoll-mail": "Ragdoll Mail",
    "oltc-selector": "OLTC Selector",
    "tuyi": "Tuyi · 图译",
    "500words": "500 Words",
    "avr-demo-cabinet": "AVR Demo Cabinet",
    "dwg-converter-pro": "DWG Converter Pro",
    "skills-vault": "Skills Vault",
}

SHORT_DESCRIPTIONS = {
    "ragdoll-mail": "AI-ready mail app & CLI for macOS and Windows",
    "oltc-selector": "Bilingual tap-changer selector & type designation tool",
    "tuyi": "DWG/DXF CAD drawing translator (36 languages, no AutoCAD)",
    "500words": "Private daily writing app — five hundred words a day",
}

EMOJI_RE = re.compile(
    "["
    "\U0001F1E0-\U0001F1FF"
    "\U0001F300-\U0001F5FF"
    "\U0001F600-\U0001F64F"
    "\U0001F680-\U0001F6FF"
    "\U0001F700-\U0001F77F"
    "\U0001F780-\U0001F7FF"
    "\U0001F800-\U0001F8FF"
    "\U0001F900-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\u2600-\u26FF"
    "\u2700-\u27BF"
    "\uFE0F"
    "\u200D"
    "]+",
    flags=re.UNICODE,
)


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


def fetch_all_repos(username: str, token: str) -> list[dict[str, Any]]:
    repos: list[dict[str, Any]] = []
    page = 1
    while page <= 5:
        url = f"https://api.github.com/users/{username}/repos?type=owner&per_page=100&page={page}"
        batch = api_get(url, token)
        if not isinstance(batch, list) or not batch:
            break
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return repos


def strip_emoji(text: str) -> str:
    return re.sub(r"\s+", " ", EMOJI_RE.sub("", text or "")).strip()


def extract_subtitle(repo_name: str, tag_name: str, raw_title: str) -> str:
    title = strip_emoji(raw_title)
    if not title:
        return ""

    display = DISPLAY_NAMES.get(repo_name, repo_name)
    candidates = [
        display,
        repo_name,
        repo_name.replace("-", " "),
        tag_name,
        tag_name.lstrip("vV"),
    ]
    # Also split bilingual display names like "Tuyi · 图译"
    for part in re.split(r"[·/|]+", display):
        part = part.strip()
        if part:
            candidates.append(part)

    cleaned = title
    for token in sorted(set(candidates), key=len, reverse=True):
        if not token:
            continue
        cleaned = re.sub(re.escape(token), "", cleaned, flags=re.IGNORECASE)

    cleaned = re.sub(r"^[\s\-–—·:|vV]+|[\s\-–—·:|]+$", "", cleaned).strip()
    return cleaned


def fetch_latest_releases(repos: list[dict[str, Any]], token: str) -> list[dict[str, str]]:
    releases: list[dict[str, str]] = []
    for repo in repos:
        if repo.get("fork") or repo.get("private") or repo.get("archived"):
            continue
        repo_name = repo["name"]
        try:
            items = api_get(
                f"https://api.github.com/repos/{USERNAME}/{repo_name}/releases?per_page=10",
                token,
            )
        except urllib.error.HTTPError:
            continue
        except Exception:
            continue

        if not isinstance(items, list):
            continue

        for rel in items:
            if rel.get("draft") or rel.get("prerelease"):
                continue
            tag = (rel.get("tag_name") or "").strip()
            if not tag or tag.lower() == "nightly":
                continue
            published = (rel.get("published_at") or "")[:10]
            if not published:
                continue

            releases.append(
                {
                    "repo": repo_name,
                    "display_name": DISPLAY_NAMES.get(repo_name, repo_name),
                    "description": SHORT_DESCRIPTIONS.get(
                        repo_name, strip_emoji(repo.get("description") or "")
                    ),
                    "repo_url": repo["html_url"],
                    "tag": tag,
                    "subtitle": extract_subtitle(repo_name, tag, rel.get("name") or ""),
                    "url": rel["html_url"],
                    "published_at": published,
                }
            )
            break  # Keep only the latest stable release per repo

    releases.sort(key=lambda r: r["published_at"], reverse=True)
    return releases[:MAX_RELEASES]


def render_releases_table(releases: list[dict[str, str]]) -> str:
    if not releases:
        return "_No public releases yet._"

    rows = [
        '<table width="100%">',
        "  <thead>",
        "    <tr>",
        '      <th align="left" width="180px">Project</th>',
        '      <th align="left" width="560px">Latest Release</th>',
        '      <th align="right" width="140px">Released</th>',
        "    </tr>",
        "  </thead>",
        "  <tbody>",
    ]
    for rel in releases:
        tag_esc = html.escape(rel["tag"])
        name_esc = html.escape(rel["display_name"]).replace(" ", "&nbsp;")
        date_esc = html.escape(rel["published_at"]).replace("-", "&#8209;")
        note = rel["subtitle"] or rel.get("description") or ""
        if len(note) > 68:
            note = note[:67].rstrip() + "…"
        release_cell = f'<a href="{rel["url"]}"><code>{tag_esc}</code></a>'
        if note:
            release_cell += f" &nbsp;<sub>{html.escape(note)}</sub>"
        rows.extend(
            [
                "    <tr>",
                f'      <td><a href="{rel["repo_url"]}"><strong>{name_esc}</strong></a></td>',
                f"      <td>{release_cell}</td>",
                f'      <td align="right"><code>{date_esc}</code></td>',
                "    </tr>",
            ]
        )
    rows.extend(["  </tbody>", "</table>"])
    return "\n".join(rows)


def replace_chunk(content: str, marker: str, chunk: str, inline: bool = False) -> str:
    pattern = re.compile(
        rf"<!-- {re.escape(marker)} starts -->.*?<!-- {re.escape(marker)} ends -->",
        re.DOTALL,
    )
    body = chunk if inline else f"\n{chunk}\n"
    replacement = f"<!-- {marker} starts -->{body}<!-- {marker} ends -->"
    return pattern.sub(replacement, content, count=1)


def main() -> None:
    token = get_token()
    content = README_PATH.read_text(encoding="utf-8")

    try:
        user = api_get(f"https://api.github.com/users/{USERNAME}", token)
        repos = fetch_all_repos(USERNAME, token)
    except Exception as exc:
        print(f"Skipping update due to GitHub API error: {exc}")
        return

    original_repos = [r for r in repos if not r.get("fork") and not r.get("private")]
    total_stars = sum(int(r.get("stargazers_count", 0)) for r in original_repos)
    followers = int(user.get("followers", 0))

    stats_text = f"{total_stars:,} stars · {followers:,} followers · {len(original_repos)} repos"
    content = replace_chunk(content, "github_stats", stats_text, inline=True)

    ragdoll_repo = next((r for r in original_repos if r.get("name") == "ragdoll-mail"), None)
    if ragdoll_repo is not None:
        ragdoll_stars = int(ragdoll_repo.get("stargazers_count", 0))
        content = replace_chunk(content, "ragdoll_stars", f"★ {ragdoll_stars:,}", inline=True)

    releases = fetch_latest_releases(original_repos, token)
    if releases:
        content = replace_chunk(content, "recent_releases", render_releases_table(releases))

    README_PATH.write_text(content, encoding="utf-8")
    print(f"Updated README: {stats_text}, {len(releases)} latest releases.")


if __name__ == "__main__":
    main()
