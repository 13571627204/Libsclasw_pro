import httpx
import pytest

from astrbot.dashboard.services import pharma_reference_links as links


@pytest.mark.asyncio
async def test_footnote_verification_deduplicates_and_checks_the_landing_page(
    monkeypatch,
):
    doi = "https://doi.org/10.1234/paper"
    paper = "https://link.springer.com/article/10.1234/paper"
    pmid = "https://pubmed.ncbi.nlm.nih.gov/12345/"
    requests = []

    def respond(request):
        url = str(request.url)
        requests.append(url)
        if url == doi:
            return httpx.Response(302, headers={"location": paper})
        if url == paper:
            return httpx.Response(200, html="<title>Article</title>")
        if url == pmid:
            return httpx.Response(200, html="<html>Abstract</html>")
        if url.endswith("/timeout"):
            raise httpx.ReadTimeout("timeout")
        if url.endswith("/missing"):
            return httpx.Response(404)
        if url.endswith("/unavailable"):
            return httpx.Response(200, html="<title>页面不存在</title>")
        if url.endswith("/redirect"):
            return httpx.Response(
                302, headers={"location": "https://example.org/other"}
            )
        pytest.fail("unexpected reference request")

    client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    monkeypatch.setattr(links.httpx, "AsyncClient", lambda **_: client)
    notes = [
        {"url": url}
        for url in (
            doi,
            pmid,
            "",
            None,
            "javascript:void(0)",
            "https://example.org/unrelated",
            "https://doi.org:1234/article",
            "https://doi.org/timeout",
            "https://doi.org/missing",
            "https://doi.org/unavailable",
            "https://doi.org/redirect",
            "http://doi.org/paper",
        )
    ]
    originals = [dict(note) for note in notes]
    urls = await links.available_footnote_links(
        [{"footnotes": notes}, {"footnotes": notes}]
    )
    assert urls == [doi, pmid]
    assert notes == originals
    assert requests.count(doi) == requests.count(paper) == requests.count(pmid) == 1
    assert len(requests) == 7
