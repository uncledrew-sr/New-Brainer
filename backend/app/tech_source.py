"""Read version metadata from approved open-source official repositories."""
import hashlib
import re
from datetime import datetime, timezone
import httpx

SOURCE_URL = "https://raw.githubusercontent.com/vercel/ai/main/packages/ai/package.json"
SOURCE_PAGE = "https://github.com/vercel/ai/blob/main/packages/ai/package.json"


def _read_github_latest_release(repo: str, title_prefix: str, topic_key: str, attribution: str) -> dict:
    """Read the latest published non-draft release from a verified public GitHub repository."""
    response = httpx.get(f"https://api.github.com/repos/{repo}/releases/latest", timeout=15, follow_redirects=False)
    response.raise_for_status()
    data = response.json()
    tag = data.get("tag_name") or "latest"
    body = (data.get("body") or "").strip()
    clean_body = re.sub(r"^#{1,6}\s*", "", body, flags=re.M)[:1800] or "공식 릴리스 노트가 등록되었습니다."
    published_at = data.get("published_at")
    url = data.get("html_url") or f"https://github.com/{repo}/releases"
    return {
        "title": f"{title_prefix} {tag} official release",
        "url": url,
        "summary": f"{title_prefix} 공식 저장소 최신 릴리스({tag}).\n{clean_body}",
        "version_key": f"{tag}:{hashlib.sha256(clean_body.encode()).hexdigest()[:16]}",
        "package_version": tag,
        "topic_key": topic_key,
        "published_at": published_at,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "collection_scope": "official GitHub latest release",
        "attribution": attribution,
    }


def read_genai_sdk() -> dict:
    """Read latest official release from googleapis/python-genai (Apache-2.0)."""
    return _read_github_latest_release(
        "googleapis/python-genai",
        "Google GenAI SDK",
        "googleapis/python-genai",
        "Google, Apache-2.0",
    )


def read_nextjs_release() -> dict:
    """Read latest official release from vercel/next.js (MIT)."""
    return _read_github_latest_release(
        "vercel/next.js",
        "Next.js",
        "vercel/next.js",
        "Vercel, MIT",
    )


def read_release() -> dict:
    """Read public official published releases, bounded to the first 30 entries."""
    response = httpx.get("https://api.github.com/repos/vercel/ai/releases?per_page=30", timeout=15, follow_redirects=False)
    response.raise_for_status()
    if len(response.content) > 2_000_000:
        raise ValueError("Release response exceeds collection limit")
    releases = response.json()
    if not isinstance(releases, list):
        raise ValueError("Unexpected release response")
    return {
        "releases": [
            {
                "tag": item["tag_name"],
                "published_at": item.get("published_at"),
                "prerelease": item.get("prerelease"),
                "url": item["html_url"],
                "summary": (item.get("body") or "")[:2000],
            }
            for item in releases
            if not item.get("draft")
        ]
    }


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
    excerpt = match.group(1).strip()[:2000] if match else "해당 버전 변경 기록을 찾지 못했습니다."
    clean_excerpt = re.sub(r"^#{1,6}\s*", "", excerpt, flags=re.M)
    return {
        "title": f"Vercel AI SDK {package['version']} official changelog",
        "url": f"https://github.com/vercel/ai/blob/{sha}/packages/ai/CHANGELOG.md",
        "summary": f"Vercel 공식 저장소 관측 버전 {package['version']}.\n{clean_excerpt}",
        "version_key": package["version"] + ":" + hashlib.sha256(excerpt.encode()).hexdigest()[:16],
        "package_version": package["version"],
        "topic_key": "vercel/ai/packages/ai",
        "published_at": None,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "commit_sha": sha,
        "collection_scope": "package version and matching changelog section",
        "attribution": "Vercel, Apache-2.0",
    }
