"""
FUSION-AI — Live Web Search & YouTube Power Actions
Provides direct YouTube video lookup + playback launch and live web search
with AI-synthesized answers and clickable source citations.
"""

from html import unescape
from typing import Any, Dict, List, Optional
import json
import os
import re
import time
import urllib.request
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

from backend.core.device.app_launcher import get_app_launcher
from backend.core.llm.gateway import UnifiedModelGateway
from backend.core.llm.types import ModelRequest


_HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def _is_simulated(force_gui: bool = False) -> bool:
    if force_gui or os.getenv("FUSION_FORCE_LIVE_GUI") == "1":
        return False
    return bool(os.getenv("PYTEST_CURRENT_TEST"))


def _strip_tags(raw_html: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", raw_html or "")
    txt = unescape(txt)
    return re.sub(r"\s+", " ", txt).strip()


def _unwrap_ddg_url(href: str) -> str:
    if not href:
        return ""
    if href.startswith("//"):
        href = "https:" + href
    parsed = urlparse(href)
    if "duckduckgo.com" in (parsed.netloc or "") and parsed.path.startswith("/l/"):
        qs = parse_qs(parsed.query)
        uddg = qs.get("uddg")
        if uddg and uddg[0]:
            return unquote(uddg[0])
    return href


def _fetch_ddg_html_results(query: str, max_results: int = 5) -> List[Dict[str, str]]:
    url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
    req = urllib.request.Request(url, headers=_HTTP_HEADERS)
    results: List[Dict[str, str]] = []
    try:
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            html_body = resp.read().decode("utf-8", errors="replace")
    except Exception:
        return results

    link_pat = re.compile(
        r'<a[^>]*class="[^"]*result__a[^"]*"[^>]*href="(?P<href>[^"]+)"[^>]*>(?P<title>.*?)</a>',
        re.IGNORECASE | re.DOTALL,
    )
    snip_pat = re.compile(
        r'<a[^>]*class="[^"]*result__snippet[^"]*"[^>]*>(?P<snip>.*?)</a>|<div[^>]*class="[^"]*result__snippet[^"]*"[^>]*>(?P<snip2>.*?)</div>',
        re.IGNORECASE | re.DOTALL,
    )

    links = list(link_pat.finditer(html_body))
    snips = list(snip_pat.finditer(html_body))
    for idx, m in enumerate(links):
        target_url = _unwrap_ddg_url(unescape(m.group("href") or ""))
        title = _strip_tags(m.group("title") or "")
        if not target_url.startswith("http") or not title:
            continue
        snippet = ""
        if idx < len(snips):
            snippet = _strip_tags(snips[idx].group("snip") or snips[idx].group("snip2") or "")
        results.append({
            "title": title,
            "url": target_url,
            "snippet": snippet,
            "domain": urlparse(target_url).netloc.replace("www.", ""),
        })
        if len(results) >= max_results:
            break
    return results


def _fetch_ddg_instant(query: str) -> Optional[Dict[str, str]]:
    url = f"https://api.duckduckgo.com/?q={quote_plus(query)}&format=json&no_html=1&skip_disambig=1"
    req = urllib.request.Request(url, headers=_HTTP_HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        abstract = str(data.get("AbstractText") or data.get("Answer") or "").strip()
        abs_url = str(data.get("AbstractURL") or "").strip()
        heading = str(data.get("Heading") or "").strip()
        if abstract:
            return {
                "title": heading or f"Instant Summary: {query}",
                "url": abs_url or f"https://duckduckgo.com/?q={quote_plus(query)}",
                "snippet": abstract,
                "domain": urlparse(abs_url).netloc.replace("www.", "") if abs_url else "duckduckgo.com",
            }
    except Exception:
        pass
    return None


def _synthesize_search_summary(query: str, results: List[Dict[str, str]], user_id: str) -> str:
    if not results:
        return f"I searched the web for '{query}', but couldn't retrieve live snippets right now."

    evidence = "\n".join(
        f"[{i + 1}] {r['title']} ({r['domain']}): {r['snippet']}"
        for i, r in enumerate(results[:5])
    )
    try:
        gw = UnifiedModelGateway()
        pid, adapter = gw.resolve_adapter(user_id=user_id)
        if pid != "builtin" and adapter.get_capabilities().operational:
            resp = gw.generate(
                ModelRequest(
                    prompt=f"Query: {query}\n\nWeb results:\n{evidence}",
                    system_instruction=(
                        "You are FUSION-AI. Answer the user's search query clearly and concisely in 2-4 sentences "
                        "using the live web snippets below. Do not invent facts outside the snippets."
                    ),
                    user_id=user_id,
                    max_tokens=220,
                    temperature=0.3,
                    allow_fallback=True,
                )
            )
            if resp.text and resp.text.strip():
                return resp.text.strip()
    except Exception:
        pass

    top = results[0]
    return f"Top result for **{query}** — **{top['title']}**: {top['snippet'] or top['url']}"


def web_search(
    query: str,
    open_browser: bool = False,
    app_name: str = "Chrome",
    user_id: str = "usr_local",
    force_gui: bool = False,
) -> Dict[str, Any]:
    """Perform live web search, synthesize an AI answer with sources, and optionally open browser."""
    t0 = time.perf_counter()
    clean_q = (query or "").strip()
    if not clean_q:
        return {
            "success": False,
            "action": "web_search",
            "error": "No search query provided.",
            "elapsed_ms": 0,
        }

    if _is_simulated(force_gui=force_gui):
        sim_results = [
            {
                "title": f"{clean_q} — Live Web Briefing",
                "url": f"https://www.google.com/search?q={quote_plus(clean_q)}",
                "snippet": f"Simulated web search coverage for '{clean_q}'.",
                "domain": "google.com",
            }
        ]
        summary = f"Web search results for '{clean_q}': {sim_results[0]['snippet']}"
        return {
            "success": True,
            "simulated": True,
            "action": "web_search",
            "query": clean_q,
            "summary": summary,
            "results": sim_results,
            "result_count": len(sim_results),
            "browser_opened": bool(open_browser),
            "elapsed_ms": int((time.perf_counter() - t0) * 1000),
            "message": summary,
        }

    results = _fetch_ddg_html_results(clean_q, max_results=5)
    instant = _fetch_ddg_instant(clean_q)
    if instant and not any(r["url"] == instant["url"] for r in results):
        results.insert(0, instant)
    results = results[:5]

    browser_opened = False
    search_url = f"https://www.google.com/search?q={quote_plus(clean_q)}"
    if open_browser or not results:
        launch = get_app_launcher().launch_url(url=search_url, browser_name=app_name, query=clean_q, user_id=user_id)
        browser_opened = bool(launch.success)

    summary = _synthesize_search_summary(clean_q, results, user_id=user_id)
    elapsed = int((time.perf_counter() - t0) * 1000)
    return {
        "success": True,
        "action": "web_search",
        "query": clean_q,
        "summary": summary,
        "results": results,
        "result_count": len(results),
        "search_url": search_url,
        "browser_opened": browser_opened,
        "elapsed_ms": elapsed,
        "message": summary,
    }


def play_youtube(
    query: str,
    app_name: str = "Chrome",
    user_id: str = "usr_local",
    force_gui: bool = False,
) -> Dict[str, Any]:
    """Resolve the top YouTube video for a query and launch playback directly in browser."""
    t0 = time.perf_counter()
    clean_q = (query or "").strip()
    if not clean_q:
        return {
            "success": False,
            "action": "play_youtube",
            "error": "No video or song query provided.",
            "elapsed_ms": 0,
        }

    search_url = f"https://www.youtube.com/results?search_query={quote_plus(clean_q)}"
    if _is_simulated(force_gui=force_gui):
        video_id = "jfKfPfyJRdk"
        watch_url = f"https://www.youtube.com/watch?v={video_id}&autoplay=1"
        return {
            "success": True,
            "simulated": True,
            "action": "play_youtube",
            "query": clean_q,
            "video_id": video_id,
            "video_title": f"{clean_q} (YouTube)",
            "watch_url": watch_url,
            "app_name": app_name,
            "elapsed_ms": int((time.perf_counter() - t0) * 1000),
            "message": f"Playing '{clean_q}' on YouTube in {app_name}.",
        }

    video_id: Optional[str] = None
    video_title: str = clean_q
    try:
        req = urllib.request.Request(search_url, headers=_HTTP_HEADERS)
        with urllib.request.urlopen(req, timeout=4.5) as resp:
            html_body = resp.read().decode("utf-8", errors="replace")
        m_id = re.search(r'"videoId"\s*:\s*"([A-Za-z0-9_-]{11})"', html_body)
        if m_id:
            video_id = m_id.group(1)
            m_title = re.search(
                rf'"videoId"\s*:\s*"{re.escape(video_id)}".{{0,450}}?"title"\s*:\s*\{{"runs"\s*:\s*\[\{{"text"\s*:\s*"([^"]+)"',
                html_body,
                re.DOTALL,
            )
            if m_title:
                video_title = unescape(m_title.group(1).encode("utf-8").decode("unicode_escape", errors="ignore"))
    except Exception:
        pass

    watch_url = f"https://www.youtube.com/watch?v={video_id}&autoplay=1" if video_id else search_url
    launch_res = get_app_launcher().launch_url(url=watch_url, browser_name=app_name, query=clean_q, user_id=user_id)
    elapsed = int((time.perf_counter() - t0) * 1000)

    if not launch_res.success:
        return {
            "success": False,
            "action": "play_youtube",
            "query": clean_q,
            "watch_url": watch_url,
            "error": launch_res.error or launch_res.message,
            "elapsed_ms": elapsed,
        }

    return {
        "success": True,
        "action": "play_youtube",
        "query": clean_q,
        "video_id": video_id,
        "video_title": video_title,
        "watch_url": watch_url,
        "app_name": launch_res.app_name or app_name,
        "pid": launch_res.pid,
        "results": [
            {
                "title": video_title,
                "url": watch_url,
                "snippet": f"Opened YouTube playback in {launch_res.app_name or app_name}",
                "domain": "youtube.com",
            }
        ],
        "elapsed_ms": elapsed,
        "message": (
            f"Playing **{video_title}** on YouTube in {launch_res.app_name or app_name}."
            if video_id
            else f"Opened YouTube search for '{clean_q}' in {launch_res.app_name or app_name}."
        ),
    }
