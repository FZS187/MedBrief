from pathlib import Path

from .indexes import canonical_url, make_index


# Automatic routing may use only these free sources, without paid tools or browsers.
FREE_SEARCH_OPTIONS = {
    "action_classes": ("READ_PUBLIC",),
    "provider": "http",
    "allow_paid_fallbacks": False,
    "allow_local_browser": False,
    "allow_real_browser": False,
    "search_source_allow": (
        "searxng", "duckduckgo_html", "bing_rss", "bing_news_rss",
        "google_news_rss", "wikipedia", "hacker_news", "stack_exchange",
        "github", "arxiv", "open_library",
    ),
    "search_paid_parallel": False,
    "search_date_reads": 0,
    "provider_max_attempts_per_candidate": 1,
    "completeness_escalation": False,
    "use_egress_pool": False,
    "rescue_not_found": False,
    "sign_requests": False,
}


async def search_source(web, query: str, source: str | None, engine_config: dict | None) -> dict:
    """Return the search answer; None lets Frankensurf choose the sources."""
    import frankensurf as fs

    # Automatic routing needs access to the fixed local SearXNG service too.
    # Article reads must use a separate policy with private-network blocking enabled.
    policy = fs.WebPolicy(**FREE_SEARCH_OPTIONS,
                          block_private_network=source not in (None, "searxng"))
    # Without an explicit source, Frankensurf manages fallback between allowed sources.
    response = await web.search(query, source=source, limit=20,
                                engine_config=engine_config, policy=policy)
    return response



async def search_query(query: str) -> dict:   # -> nije obavezno da vrati dict,nego je hint bukvalno
    """Run automatic free search and prepare its results for the application."""
    import frankensurf as fs

    # Keep internal state on the Linux filesystem under the current user's home.
    state_dir = Path.home() / ".local" / "share" / "medbrief" / "frankensurf"
    async with fs.Runtime(state_dir=state_dir) as web: #we pass the state location to fs
        # No source or engine restriction: let the library route within our free allowlist.
        response = await search_source(web, query, None, None)
        print("Search source:", response.get("source"))
        print("Search receipt:", response.get("receipt"))

    index = make_index(query, response, 20)
    # The library records its own source attempts, including unsuccessful ones.
    index["attempts"] = response["receipt"].get("search_attempts", [])
    return index


def open_article_runtime():
    """Keep the worker's HTTP artifacts in a separate Linux state directory."""
    import frankensurf as fs

    return fs.Runtime(state_dir=Path.home() / ".local/share/medbrief/frankensurf-export")


async def read_article(web, url: str) -> dict:
    """Read a public HTML, Markdown, or text article over free HTTP."""
    import asyncio

    import frankensurf as fs

    canonical_url(url)
    policy = fs.WebPolicy(
        action_classes=("READ_PUBLIC",), provider="http", block_private_network=True,
        allow_paid_fallbacks=False, allow_local_browser=False, allow_real_browser=False,
        allow_archive=False, use_egress_pool=False, sign_requests=False,
        completeness_escalation=False, rescue_not_found=False,
        main_content=True, prefer_markdown=True, timeout_seconds=20,
    )
    try:
        response = await asyncio.wait_for(
            web.read(url, provider="http", policy=policy, module=False), timeout=30,
        )
    except TimeoutError:
        return {"status": "failed", "reason": "The article read timed out."}
    return article_content(response)


def article_content(response: dict) -> dict:
    """Translate the pinned Frankensurf response into an export outcome."""
    receipt = response["receipt"]
    failure = receipt.get("failure")
    if failure:
        attempts = receipt.get("attempts") or []
        detail = attempts[-1].get("message") if attempts else None
        return {"status": "failed", "reason": f"{failure['code']}: {detail or failure['message']}"}

    content_type = response["content_type"].partition(";")[0].strip().lower()
    if content_type not in {"text/html", "application/xhtml+xml", "text/markdown", "text/plain"}:
        return {"status": "failed", "reason": f"Unsupported content type: {content_type or 'unknown'}."}

    markdown = content_type == "text/markdown"
    main_text = response.get("main_text") or ""
    text = response["content"] if markdown else (main_text or response["text"])
    body = (text or "").strip()
    if not body:
        return {"status": "failed", "reason": "The page contained no readable article text."}

    # Some access screens return HTTP 200. Only use text clues on short pages.
    if len(body) < 1200:
        preview = body.lower()
        if any(phrase in preview for phrase in ("verify you are human", "checking your browser", "complete the captcha")):
            return {"status": "failed", "reason": "CAPTCHA: The page showed a verification challenge."}
        if any(phrase in preview for phrase in ("sign in to continue", "log in to continue", "sign in to read")):
            return {"status": "failed", "reason": "AUTH_REQUIRED: The page requires a sign-in."}

    reason = None
    if receipt["status"] != "observed":
        reason = f"The provider reported {receipt['status']} content."
    elif content_type in {"text/html", "application/xhtml+xml"} and not main_text.strip():
        reason = "Only general page text was available. Review it for navigation and other extra text."

    return {
        "status": "partial" if reason else "saved",
        "reason": reason,
        "title": response.get("title"),
        "final_url": response.get("url"),
        "provider": "http",
        "format": "Markdown" if markdown else "Plain text",
        "body": body,
    }
