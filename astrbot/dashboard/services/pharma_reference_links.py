"""Read-only availability checks for public references in saved drafts."""

from __future__ import annotations

import asyncio
import re
from typing import Any

import httpx

# Only contact known academic sites, including after each redirect. Never accept
# arbitrary network targets from an uploaded document or the requesting client.
_HOSTS = {
    "doi.org",
    "dx.doi.org",
    "pubmed.ncbi.nlm.nih.gov",
    "pmc.ncbi.nlm.nih.gov",
    "link.cnki.net",
    "kns.cnki.net",
    "kns.cnki.com.cn",
    "www.cnki.com.cn",
    "d.wanfangdata.com.cn",
    "med.wanfangdata.com.cn",
    "www.cqvip.com",
    "www.sciencedirect.com",
    "link.springer.com",
    "www.nature.com",
    "onlinelibrary.wiley.com",
    "academic.oup.com",
    "www.frontiersin.org",
    "www.mdpi.com",
    "journals.plos.org",
    "www.bmj.com",
    "www.nejm.org",
    "jamanetwork.com",
    "www.thelancet.com",
    "www.tandfonline.com",
}
_ERROR_PAGE = re.compile(
    r"<title[^>]*>[^<]*(?:404|not found|access denied|just a moment|sign in|captcha|"
    r"无法访问|页面不存在|文献不存在|访问验证|安全验证|登录|验证码)",
    re.I,
)


def _allowed(url: httpx.URL) -> bool:
    return (
        url.scheme == "https"
        and url.host in _HOSTS
        and url.port in (None, 443)
        and not url.userinfo
        and bool(url.path.strip("/"))
        and not re.search(r"/(?:login|signin|captcha|error|404)\b", url.path, re.I)
    )


async def _available(client: httpx.AsyncClient, raw: str) -> bool:
    try:
        url = httpx.URL(raw)
        for _ in range(5):
            if not _allowed(url):
                return False
            # Some publishers reject HEAD. Stream only the start of the page.
            async with client.stream("GET", url, follow_redirects=False) as response:
                if response.has_redirect_location:
                    url = url.join(response.headers["location"])
                    continue
                if response.status_code not in (200, 206):
                    return False
                mime = response.headers.get("content-type", "").split(";")[0].lower()
                if mime not in {
                    "text/html",
                    "application/xhtml+xml",
                    "application/pdf",
                }:
                    return False
                async for chunk in response.aiter_bytes(chunk_size=4096):
                    if mime == "application/pdf":
                        return chunk.startswith(b"%PDF-")
                    head = chunk.decode("utf-8", errors="ignore")
                    return bool(head.strip()) and not _ERROR_PAGE.search(head)
                return False
    except (httpx.HTTPError, httpx.InvalidURL, ValueError):
        return False
    return False


async def available_footnote_links(contents: list[dict[str, Any]]) -> list[str]:
    urls = dict.fromkeys(
        url.strip()
        for item in contents
        for note in item.get("footnotes") or []
        if isinstance(note, dict)
        and isinstance(url := note.get("url"), str)
        and re.fullmatch(r"https://[^\s\\]{1,2048}", url.strip(), re.I)
    )
    if not urls:
        return []
    limit = asyncio.Semaphore(4)
    available: set[str] = set()
    async with httpx.AsyncClient(timeout=3.0, trust_env=False) as client:

        async def check(url: str) -> None:
            async with limit:
                if await _available(client, url):
                    available.add(url)

        try:
            async with asyncio.timeout(8):
                await asyncio.gather(*(check(url) for url in list(urls)[:64]))
        except TimeoutError:
            pass  # A slow source must not hide other successful results.
    return [url for url in urls if url in available]
