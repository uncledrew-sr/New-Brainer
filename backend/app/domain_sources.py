"""Live official adapters for Finance (Open DART, Finnhub) and Career (data.go.kr ALIO)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import httpx


def read_dart_evidence() -> dict | None:
    """Fetch live corporate disclosures from Open DART."""
    dart_key = os.getenv("DART_API_KEY", "").strip()
    if not dart_key:
        return None
    today_kst = datetime.now(ZoneInfo("Asia/Seoul")).date()
    bgn_de = (today_kst - timedelta(days=7)).strftime("%Y%m%d")
    end_de = today_kst.strftime("%Y%m%d")
    resp = httpx.get(
        "https://opendart.fss.or.kr/api/list.json",
        params={"crtfc_key": dart_key, "bgn_de": bgn_de, "end_de": end_de, "page_count": 5},
        timeout=12,
    )
    resp.raise_for_status()
    data = resp.json()
    items = data.get("list") or []
    if not items:
        return None
    lines = [f"- {it.get('corp_name', '')}: {it.get('report_nm', '')} ({it.get('rcept_dt', '')})" for it in items[:5]]
    first = items[0]
    summary = "국내 상장사 최근 공시 (Open DART):\n" + "\n".join(lines)
    ver = hashlib.sha256((first.get("rcept_no", end_de) + summary[:200]).encode()).hexdigest()[:16]
    return {
        "id": "official-finance",
        "source_prefix": "finance-dart",
        "domain": "finance",
        "title": f"Open DART 공시: {first.get('corp_name', '')} - {first.get('report_nm', '')}",
        "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={first.get('rcept_no', '')}",
        "summary": summary[:2500],
        "version_key": f"dart:{ver}",
        "topic_key": "finance/open-dart",
        "published_at": datetime.now(timezone.utc).isoformat(),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "attribution": "Open DART",
    }


def read_finnhub_evidence(symbol: str = "NVDA") -> dict | None:
    """Fetch live US market quotes and tech/finance news from Finnhub."""
    finnhub_key = os.getenv("FINNHUB_API_KEY", "").strip()
    if not finnhub_key:
        return None
    sections: list[str] = []
    primary_url = "https://finnhub.io"
    primary_title = f"Finnhub 글로벌 증시·테크 동향 ({symbol})"
    ver_seed = ""

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_quote = pool.submit(
            httpx.get,
            "https://finnhub.io/api/v1/quote",
            params={"symbol": symbol, "token": finnhub_key},
            timeout=10,
        )
        f_news = pool.submit(
            httpx.get,
            "https://finnhub.io/api/v1/news",
            params={"category": "technology", "token": finnhub_key},
            timeout=10,
        )
        q_resp = f_quote.result()
        n_resp = f_news.result()

    q = q_resp.json()
    if isinstance(q, dict) and q.get("c"):
        sections.append(f"미국 빅테크 주요 시세 (Finnhub · {symbol}): 현재가 ${q['c']} (전일 대비 {q.get('dp', 0):+.2f}%)")
        ver_seed += str(q.get("t", ""))

    news = n_resp.json()
    if isinstance(news, list) and news:
        news_lines = [f"- {n.get('headline', '')[:120]}" for n in news[:4]]
        sections.append("글로벌 테크·금융 주요 뉴스 (Finnhub):\n" + "\n".join(news_lines))
        primary_url = news[0].get("url") or "https://finnhub.io"
        primary_title = f"Finnhub 테크·금융: {news[0].get('headline', '')[:75]}"
        ver_seed += "|" + str(news[0].get("id", "latest"))

    if not sections:
        return None

    summary = "\n\n".join(sections)
    ver = hashlib.sha256((ver_seed + summary[:200]).encode()).hexdigest()[:16]
    return {
        "id": "official-finance",
        "source_prefix": "finance-finnhub",
        "domain": "finance",
        "title": primary_title,
        "url": primary_url,
        "summary": summary[:2500],
        "version_key": f"finnhub:{ver}",
        "topic_key": "finance/finnhub",
        "published_at": datetime.now(timezone.utc).isoformat(),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "attribution": "Finnhub",
    }


def read_finance_evidence(enabled_prefixes: set[str] | None = None) -> list[dict]:
    """Fetch enabled Finance sources (Open DART and Finnhub) in parallel."""
    allow_dart = enabled_prefixes is None or "finance-dart" in enabled_prefixes
    allow_finnhub = enabled_prefixes is None or "finance-finnhub" in enabled_prefixes
    results: list[dict] = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = []
        if allow_dart:
            futures.append(pool.submit(read_dart_evidence))
        if allow_finnhub:
            futures.append(pool.submit(read_finnhub_evidence))
        for fut in futures:
            try:
                res = fut.result()
                if res:
                    results.append(res)
            except Exception:
                pass
    return results


def read_career_evidence(enabled_prefixes: set[str] | None = None) -> dict | None:
    """Fetch live verified Career/Public Recruitment evidence from data.go.kr (ALIO)."""
    if enabled_prefixes is not None and "career-alio" not in enabled_prefixes:
        return None
    api_key = os.getenv("DATA_GO_KR_API_KEY", "").strip()
    if not api_key:
        return None

    resp = httpx.get(
        "https://apis.data.go.kr/1051000/recruitment/list",
        params={"serviceKey": api_key, "numOfRows": 5, "pageNo": 1, "resultType": "json"},
        timeout=12,
    )
    resp.raise_for_status()
    data = resp.json()
    items = data.get("result") or []
    if not items:
        return None

    lines = []
    for it in items[:5]:
        inst = it.get("instNm", "")
        title = it.get("recrutPbancTtl", "")
        end_dt = it.get("pbancEndYmd", "")
        lines.append(f"- [{inst}] {title} (마감: {end_dt})")

    first = items[0]
    sn = str(first.get("recrutPblntSn", "latest"))
    summary = "공공기관 최신 채용 공고 (기획재정부 ALIO · 공공데이터포털):\n" + "\n".join(lines)
    ver = hashlib.sha256((sn + summary[:200]).encode()).hexdigest()[:16]
    return {
        "id": "official-career",
        "source_prefix": "career-alio",
        "domain": "career",
        "title": f"ALIO 공공채용: [{first.get('instNm', '')}] {first.get('recrutPbancTtl', '')}",
        "url": first.get("srcUrl") or "https://job.alio.go.kr/recruit.do",
        "summary": summary[:2500],
        "version_key": f"career:{ver}",
        "topic_key": "career/alio-public-recruitment",
        "published_at": datetime.now(timezone.utc).isoformat(),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "attribution": "공공데이터포털 ALIO",
    }
