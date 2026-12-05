"""Live official adapters for Finance (Open DART, Finnhub) and Career (data.go.kr ALIO)."""
from __future__ import annotations

import hashlib
import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import httpx


def read_finance_evidence() -> dict | None:
    """Fetch live verified Finance evidence from Open DART and Finnhub."""
    dart_key = os.getenv("DART_API_KEY", "").strip()
    finnhub_key = os.getenv("FINNHUB_API_KEY", "").strip()
    if not dart_key and not finnhub_key:
        return None

    sections: list[str] = []
    primary_url = "https://opendart.fss.or.kr"
    primary_title = "글로벌·국내 금융 시장 및 기업 공시 동향"
    version_parts: list[str] = []

    if dart_key:
        try:
            today_kst = datetime.now(ZoneInfo("Asia/Seoul")).date()
            bgn_de = (today_kst - timedelta(days=7)).strftime("%Y%m%d")
            end_de = today_kst.strftime("%Y%m%d")
            resp = httpx.get(
                "https://opendart.fss.or.kr/api/list.json",
                params={"crtfc_key": dart_key, "bgn_de": bgn_de, "end_de": end_de, "page_count": 5},
                timeout=12,
            )
            data = resp.json()
            items = data.get("list") or []
            if items:
                lines = [f"- {it.get('corp_name', '')}: {it.get('report_nm', '')} ({it.get('rcept_dt', '')})" for it in items[:5]]
                sections.append("국내 상장사 최근 공시 (Open DART):\n" + "\n".join(lines))
                first = items[0]
                primary_url = f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={first.get('rcept_no', '')}"
                primary_title = f"Open DART 공시: {first.get('corp_name', '')} - {first.get('report_nm', '')}"
                version_parts.append(first.get("rcept_no", end_de))
        except Exception as exc:
            sections.append(f"Open DART 조회 일시 오류 ({type(exc).__name__})")

    if finnhub_key:
        try:
            q_resp = httpx.get(
                "https://finnhub.io/api/v1/quote",
                params={"symbol": "NVDA", "token": finnhub_key},
                timeout=10,
            )
            q = q_resp.json()
            if isinstance(q, dict) and q.get("c"):
                sections.append(
                    f"미국 빅테크 주요 시세 (Finnhub · NVDA): 현재가 ${q['c']} (전일 대비 {q.get('dp', 0):+.2f}%)"
                )
                version_parts.append(str(q.get("t", "")))
            n_resp = httpx.get(
                "https://finnhub.io/api/v1/news",
                params={"category": "technology", "token": finnhub_key},
                timeout=10,
            )
            news = n_resp.json()
            if isinstance(news, list) and news:
                news_lines = [f"- {n.get('headline', '')[:120]}" for n in news[:3]]
                sections.append("글로벌 테크·금융 주요 뉴스 (Finnhub):\n" + "\n".join(news_lines))
                if not version_parts:
                    primary_url = news[0].get("url") or "https://finnhub.io"
                    primary_title = f"Finnhub 테크·금융 브리핑: {news[0].get('headline', '')[:70]}"
                    version_parts.append(str(news[0].get("id", "latest")))
        except Exception as exc:
            sections.append(f"Finnhub 조회 일시 오류 ({type(exc).__name__})")

    if not sections:
        return None

    summary = "\n\n".join(sections)
    ver = hashlib.sha256(("|".join(version_parts) + summary[:200]).encode()).hexdigest()[:16]
    return {
        "id": "official-finance",
        "domain": "finance",
        "title": primary_title,
        "url": primary_url,
        "summary": summary[:2500],
        "version_key": f"finance:{ver}",
        "topic_key": "finance/dart-finnhub",
        "published_at": datetime.now(timezone.utc).isoformat(),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "attribution": "Open DART / Finnhub",
    }


def read_career_evidence() -> dict | None:
    """Fetch live verified Career/Public Recruitment evidence from data.go.kr (ALIO)."""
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
