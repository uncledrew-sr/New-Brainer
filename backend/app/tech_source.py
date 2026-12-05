"""Read version metadata from the Apache-2.0 licensed official AI SDK repository."""
import httpx
import re
import hashlib
from datetime import datetime, timezone

SOURCE_URL = "https://raw.githubusercontent.com/vercel/ai/main/packages/ai/package.json"
SOURCE_PAGE = "https://github.com/vercel/ai/blob/main/packages/ai/package.json"
GOOGLE_GENAI_PAGE = "https://github.com/googleapis/python-genai"


def read_google_genai_release() -> dict:
    """Read public official published releases from googleapis/python-genai, Apache-2.0 licensed."""
    response = httpx.get("https://api.github.com/repos/googleapis/python-genai/releases?per_page=10", timeout=15, follow_redirects=False)
    response.raise_for_status()
    if len(response.content) > 2_000_000:
        raise ValueError("Google GenAI release response exceeds limit")
    releases = response.json()
    if not isinstance(releases, list):
        raise ValueError("Unexpected Google GenAI release response")
    items = [r for r in releases if not r.get("draft")]
    latest = items[0] if items else None
    if not latest:
        raise ValueError("No published Google GenAI releases found")
    tag = latest.get("tag_name", "")
    body = (latest.get("body") or "")[:4000]
    return {
        "title": f"Google GenAI Python SDK {tag} official release",
        "url": latest.get("html_url", GOOGLE_GENAI_PAGE),
        "summary": f"Google 공식 저장소(googleapis/python-genai) 관측 릴리스 {tag}.\n{body}",
        "version_key": f"google-genai:{tag}",
        "package_version": tag,
        "topic_key": "googleapis/python-genai",
        "published_at": latest.get("published_at"),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "commit_sha": None,
        "collection_scope": "GitHub official published releases",
        "attribution": "Google LLC, Apache-2.0",
    }



def read_release() -> dict:
    """Read public official published releases, bounded to the first 30 entries."""
    response = httpx.get("https://api.github.com/repos/vercel/ai/releases?per_page=30", timeout=15, follow_redirects=False)
    response.raise_for_status()
    if len(response.content) > 2_000_000:
        raise ValueError("Release response exceeds collection limit")
    releases = response.json()
    if not isinstance(releases, list):
        raise ValueError("Unexpected release response")
    return {"releases": [{"tag": item["tag_name"], "published_at": item.get("published_at"), "prerelease": item.get("prerelease"), "url": item["html_url"], "summary": (item.get("body") or "")[:2000]} for item in releases if not item.get("draft")]}


def read_package() -> dict:
    with httpx.Client(timeout=15, follow_redirects=False) as client:
        commit = client.get("https://api.github.com/repos/vercel/ai/commits/main")
        commit.raise_for_status()
        sha = commit.json()["sha"]
        if not re.fullmatch(r"[a-f0-9]{40}", sha):
            raise ValueError("Invalid commit identifier")
        base = f"https://raw.githubusercontent.com/vercel/ai/{sha}/packages/ai"
        response = client.get(base + "/package.json")
        response.raise_for_status()
        package = response.json()
        with client.stream("GET", base + "/CHANGELOG.md") as changes:
            changes.raise_for_status()
            content = bytearray()
            for chunk in changes.iter_bytes():
                content.extend(chunk)
                if len(content) > 2_000_000:
                    raise ValueError("Changelog exceeds approved collection limit")
        changelog = content.decode("utf-8")
    if package.get("name") != "ai" or not isinstance(package.get("version"), str):
        raise ValueError("Unexpected official package metadata")
    match = re.search(r"^## " + re.escape(package["version"]) + r"\s*\n(.*?)(?=^## |\Z)", changelog, re.M | re.S)
    excerpt = match.group(1).strip()[:4000] if match else "해당 버전 변경 기록을 찾지 못했습니다."
    return {
        "title": f"Vercel AI SDK {package['version']} official changelog",
        "url": f"https://github.com/vercel/ai/blob/{sha}/packages/ai/CHANGELOG.md",
        "summary": f"Vercel 공식 저장소 관측 버전 {package['version']}. 안정 배포·호환성은 미확인.\n{excerpt}",
        "version_key": package["version"] + ":" + hashlib.sha256(excerpt.encode()).hexdigest()[:16],
        "package_version": package["version"],
        "topic_key": "vercel/ai/packages/ai",
        "published_at": None,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "commit_sha": sha,
        "collection_scope": "package version and matching changelog section",
        "attribution": "Vercel, Apache-2.0",
    }
