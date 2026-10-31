"""Synthetic regressions for reference search, safe fetching, and structural analysis."""

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from threading import Lock

import httpx
import pytest

from mentor.config import load_config
from mentor.scholar import arxiv, core, doaj, europepmc, openalex, semantic_scholar
from mentor.scholar.base import Paper, SourceError, clean_query
from mentor.scholar.fulltext import _fetch, _public_host
from mentor.scholar.ranking import _citation_signal, _venue_signal, rank
from mentor.scholar.search import search_all
from mentor.scholar.structure import analyse, parse_html, parse_jats, parse_pdf_text, structure_for, summarise

FIXTURES = Path(__file__).parent / "fixtures" / "scholar"


class NoWait:
    def wait(self):
        pass

    def request(self, callback):
        return callback()


def test_query_sanitizer_keeps_unicode_words_and_strips_operators_and_underscores():
    assert clean_query('crop_health "学生/engagement?') == "crop health 学生 engagement"


def _client(payload, *, status=200, headers=None):
    body = payload if isinstance(payload, bytes) else __import__("json").dumps(payload).encode()

    def handler(request):
        return httpx.Response(status, content=body, headers=headers)

    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.mark.parametrize(
    "module,payload,key,expected_license",
    [
        (
            openalex,
            {
                "results": [
                    {
                        "id": "W1",
                        "title": "Crop health paper",
                        "publication_year": 2024,
                        "open_access": {"is_oa": True},
                        "best_oa_location": {"landing_page_url": "https://x.test/a", "license": "cc-by"},
                    }
                ]
            },
            "oa-secret",
            "cc-by",
        ),
        (
            core,
            {
                "results": [
                    {
                        "id": "C1",
                        "title": "Crop health paper",
                        "yearPublished": 2024,
                        "downloadUrl": "https://x.test/a",
                        "abstract": "invented",
                    }
                ]
            },
            "core-secret",
            "",
        ),
        (
            doaj,
            {
                "results": [
                    {
                        "bibjson": {
                            "title": "Crop health paper",
                            "year": "2024",
                            "link": [{"type": "fulltext", "url": "https://x.test/a"}],
                        }
                    }
                ]
            },
            "",
            "Open access (DOAJ journal) — check license on the page",
        ),
        (
            semantic_scholar,
            {
                "data": [
                    {
                        "title": "Crop health paper",
                        "year": 2024,
                        "openAccessPdf": {"url": "https://x.test/a", "license": "cc-by"},
                    }
                ]
            },
            "s2-secret",
            "cc-by",
        ),
        (
            arxiv,
            b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>https://arxiv.org/abs/2401.00001</id>'
            b"<title>Crop health paper</title><published>2024-01-01</published>"
            b"<summary>invented</summary></entry></feed>",
            "",
            "arXiv — see license on the abstract page",
        ),
        (
            europepmc,
            {
                "resultList": {
                    "result": [
                        {
                            "id": "1",
                            "pmcid": "PMC123",
                            "title": "Crop health paper",
                            "pubYear": "2024",
                            "isOpenAccess": "Y",
                            "license": "cc by",
                        }
                    ]
                }
            },
            "",
            "cc by",
        ),
    ],
)
def test_each_adapter_maps_oa_item_and_headers(module, payload, key, expected_license, monkeypatch):
    if module is arxiv:
        monkeypatch.setattr(arxiv, "RATE_GATE", NoWait())
    if module is doaj:
        monkeypatch.setattr(doaj, "RATE_GATE", NoWait())
    seen = []

    def handler(request):
        seen.append(request)
        content = payload if isinstance(payload, bytes) else __import__("json").dumps(payload).encode()
        return httpx.Response(200, content=content)

    cfg = load_config()
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        papers = module.search(client, "crop health", cfg, from_year=2021, api_key=key)
    assert len(papers) == 1
    assert papers[0].title == "Crop health paper"
    assert papers[0].license == expected_license
    assert "ResearchPaperMentor/" in seen[0].headers["user-agent"]
    if key:
        assert key not in str(seen[0].url)
    assert ("authorization" in seen[0].headers or "x-api-key" in seen[0].headers) == bool(key)
    if key:
        assert key not in str(papers)


@pytest.mark.parametrize(
    "module,payload,key",
    [
        (
            openalex,
            {
                "results": [
                    {
                        "title": "Old crop paper",
                        "publication_year": 2010,
                        "open_access": {"is_oa": True},
                        "best_oa_location": {"landing_page_url": "https://x.test"},
                    }
                ]
            },
            "",
        ),
        (
            core,
            {
                "results": [
                    {"title": "Old crop paper", "yearPublished": 2010, "downloadUrl": "https://x.test"}
                ]
            },
            "key",
        ),
        (
            doaj,
            {
                "results": [
                    {
                        "bibjson": {
                            "title": "Old crop paper",
                            "year": "2010",
                            "link": [{"type": "fulltext", "url": "https://x.test"}],
                        }
                    }
                ]
            },
            "",
        ),
        (
            semantic_scholar,
            {"data": [{"title": "Old crop paper", "year": 2010, "openAccessPdf": {"url": "https://x.test"}}]},
            "",
        ),
        (
            arxiv,
            b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>https://arxiv.org/abs/1001.00001</id>'
            b"<title>Old crop paper</title><published>2010-01-01</published></entry></feed>",
            "",
        ),
        (
            europepmc,
            {
                "resultList": {
                    "result": [{"id": "1", "title": "Old crop paper", "pubYear": "2010", "isOpenAccess": "Y"}]
                }
            },
            "",
        ),
    ],
)
def test_each_adapter_filters_old_years_and_tolerates_missing_optional_fields(
    module, payload, key, monkeypatch
):
    if module is arxiv:
        monkeypatch.setattr(arxiv, "RATE_GATE", NoWait())
    if module is doaj:
        monkeypatch.setattr(doaj, "RATE_GATE", NoWait())

    def handler(request):
        content = payload if isinstance(payload, bytes) else __import__("json").dumps(payload).encode()
        return httpx.Response(200, content=content)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        papers = module.search(client, "crop health", load_config(), from_year=2021, api_key=key)
    assert papers == []


@pytest.mark.parametrize(
    "module,key",
    [(openalex, ""), (core, "key"), (doaj, ""), (semantic_scholar, ""), (arxiv, ""), (europepmc, "")],
)
@pytest.mark.parametrize("failure", ["429", "timeout", "500", "json"])
def test_each_adapter_maps_transport_failures(module, key, failure, monkeypatch):
    if module is arxiv:
        monkeypatch.setattr(arxiv, "RATE_GATE", NoWait())
    if module is doaj:
        monkeypatch.setattr(doaj, "RATE_GATE", NoWait())

    def handler(request):
        if failure == "timeout":
            raise httpx.ReadTimeout("secret details", request=request)
        if failure == "json":
            return httpx.Response(200, content=b"not json")
        return httpx.Response(429 if failure == "429" else 500)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SourceError) as caught:
            module.search(client, "crop health", load_config(), from_year=2021, api_key=key)
    assert (
        caught.value.kind
        == {"429": "rate_limited", "timeout": "timeout", "500": "http", "json": "bad_response"}[failure]
    )
    if key:
        assert key not in str(caught.value)


def test_core_skips_client_without_key(monkeypatch):
    client = _client({})
    calls = []
    monkeypatch.setattr(client, "get", lambda *args, **kwargs: calls.append(args))
    with pytest.raises(SourceError) as caught:
        core.search(client, "crop health", load_config(), from_year=2021)
    assert caught.value.kind == "needs_key"
    assert calls == []
    client.close()


def test_openalex_drops_non_oa_and_extracts_pmcid_from_ids():
    payload = {
        "results": [
            {
                "title": "Paywalled crop paper",
                "publication_year": 2024,
                "open_access": {"is_oa": False},
                "best_oa_location": {"landing_page_url": "https://publisher.test/paywall"},
            },
            {
                "title": "Free crop paper",
                "publication_year": 2024,
                "open_access": {"is_oa": True},
                "ids": {"pmcid": "https://www.ncbi.nlm.nih.gov/pmc/articles/PMC987/"},
                "best_oa_location": {"landing_page_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC987/"},
            },
        ]
    }
    with _client(payload) as client:
        papers = openalex.search(client, "crop", load_config(), from_year=2021)
    assert len(papers) == 1
    assert papers[0].pmcid == "PMC987"


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://www.ncbi.nlm.nih.gov/pmc/articles/9111674", "PMC9111674"),
        ("https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9111674", "PMC9111674"),
        ("https://pmc.ncbi.nlm.nih.gov/articles/9111674", "PMC9111674"),
        ("https://pmc.ncbi.nlm.nih.gov/articles/PMC9111674", "PMC9111674"),
    ],
)
def test_openalex_maps_both_pmc_url_forms_to_europe_pmc_id(url, expected):
    payload = {
        "results": [
            {
                "title": "Crop health paper",
                "publication_year": 2024,
                "open_access": {"is_oa": True},
                "best_oa_location": {"landing_page_url": url},
            }
        ]
    }
    with _client(payload) as client:
        paper = openalex.search(client, "crop", load_config(), from_year=2021)[0]
    assert paper.pmcid == expected
    assert paper.fulltext_url == url
    assert paper.fulltext_kind == "html"


def test_openalex_uses_best_oa_copy_instead_of_paywalled_primary_location():
    payload = {
        "results": [
            {
                "title": "Crop health paper",
                "publication_year": 2024,
                "open_access": {"is_oa": True},
                "primary_location": {"landing_page_url": "https://publisher.test/paywall"},
                "best_oa_location": {"landing_page_url": "https://repository.test/paper", "license": "cc-by"},
            }
        ]
    }
    with _client(payload) as client:
        paper = openalex.search(client, "crop", load_config(), from_year=2021)[0]
    assert paper.link == "https://repository.test/paper"
    assert paper.license == "cc-by"


def test_europe_pmc_ignores_subscription_fulltext_links():
    payload = {
        "resultList": {
            "result": [
                {
                    "id": "1",
                    "pmcid": "PMC123",
                    "title": "Crop health paper",
                    "pubYear": "2024",
                    "isOpenAccess": "Y",
                    "fullTextUrlList": {
                        "fullTextUrl": [
                            {
                                "availability": "Subscription",
                                "documentStyle": "html",
                                "url": "https://paywall.test/paper",
                            }
                        ]
                    },
                }
            ]
        }
    }
    with _client(payload) as client:
        paper = europepmc.search(client, "crop", load_config(), from_year=2021)[0]
    assert paper.link == "https://europepmc.org/article/PMC/PMC123"
    assert paper.fulltext_url.endswith("/PMC123/fullTextXML")


def test_openalex_and_semantic_scholar_send_no_keyless_auth_headers():
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={"results": [], "data": []})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        openalex.search(client, "crop", load_config(), from_year=2021)
        semantic_scholar.search(client, "crop", load_config(), from_year=2021)
    for request in requests:
        assert "authorization" not in request.headers
        assert "x-api-key" not in request.headers


def test_semantic_scholar_retry_requires_valid_short_interval():
    cfg = load_config()
    for header, expected_calls, expected_sleeps in [
        ("1.25", 2, [1.25]),
        ("-1", 1, []),
        ("bad", 1, []),
        ("3.1", 1, []),
        (None, 1, []),
    ]:
        calls, sleeps = [], []

        def handler(request, header=header, calls=calls):
            calls.append(request)
            return httpx.Response(429, headers={"Retry-After": header} if header is not None else {})

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(SourceError):
                semantic_scholar.search(client, "crop health", cfg, from_year=2021, sleep=sleeps.append)
        assert len(calls) == expected_calls
        assert sleeps == expected_sleeps


def test_semantic_scholar_adapter_maps_cross_source_ids_and_preprint_status(monkeypatch):
    monkeypatch.setattr(arxiv, "RATE_GATE", NoWait())
    payload = {
        "data": [
            {
                "title": "A preprint title",
                "year": 2024,
                "venue": "arXiv",
                "externalIds": {"ArXiv": "2401.00001", "PubMedCentral": "987"},
                "openAccessPdf": {"url": "https://papers.test/a.pdf"},
            }
        ]
    }
    with _client(payload) as client:
        paper = semantic_scholar.search(client, "crop", load_config(), from_year=2021)[0]
    assert paper.arxiv_id == "2401.00001"
    assert paper.pmcid == "PMC987"
    assert paper.is_preprint


def test_actual_semantic_and_europe_pmc_adapters_dedupe_by_shared_pmcid(monkeypatch):
    from mentor.scholar import search as search_module

    monkeypatch.setattr(arxiv, "RATE_GATE", NoWait())
    monkeypatch.setattr(doaj, "RATE_GATE", NoWait())
    monkeypatch.setattr(search_module, "rank", lambda papers, *args, **kwargs: papers)

    def handler(request):
        if request.url.host == "api.semanticscholar.org":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "title": "A differently titled preprint",
                            "year": 2024,
                            "venue": "arXiv",
                            "externalIds": {"ArXiv": "2401.00001", "PubMedCentral": "987"},
                            "openAccessPdf": {"url": "https://papers.test/a.pdf"},
                        }
                    ]
                },
            )
        if request.url.host == "www.ebi.ac.uk":
            return httpx.Response(
                200,
                json={
                    "resultList": {
                        "result": [
                            {
                                "id": "1",
                                "pmcid": "PMC987",
                                "title": "A journal article title",
                                "pubYear": "2024",
                                "isOpenAccess": "Y",
                                "license": "cc-by",
                                "journalInfo": {"journal": {"title": "Example Journal"}},
                            }
                        ]
                    }
                },
            )
        if request.url.host == "doaj.org":
            return httpx.Response(200, json={"results": []})
        if request.url.host == "export.arxiv.org":
            return httpx.Response(200, content=b'<feed xmlns="http://www.w3.org/2005/Atom"/>')
        return httpx.Response(200, json={"results": []})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = search_all("crop", load_config(), keys={}, today=date(2026, 10, 30), client=client)
    assert len(result.papers) == 1
    paper = result.papers[0]
    assert paper.arxiv_id == "2401.00001" and paper.pmcid == "PMC987"
    assert paper.fulltext_kind == "jats"
    assert paper.venue == "Example Journal" and not paper.is_preprint


@pytest.mark.parametrize("reverse", [False, True])
def test_merge_replaces_doaj_fallback_license_with_stated_selected_copy(reverse):
    from mentor.scholar.search import _merge

    doaj_paper = Paper(
        "1",
        "Crop health article",
        2024,
        link="https://doaj.test/article",
        license="Open access (DOAJ journal) — check license on the page",
        sources=("DOAJ",),
    )
    epmc_paper = Paper(
        "2",
        "Crop health article",
        2024,
        link="https://europepmc.org/article/PMC/PMC1",
        fulltext_url="https://europepmc.test/PMC1/fullTextXML",
        fulltext_kind="jats",
        pmcid="PMC1",
        license="cc-by",
        sources=("Europe PMC",),
    )
    first, second = (epmc_paper, doaj_paper) if reverse else (doaj_paper, epmc_paper)
    merged = _merge(first, second)
    assert merged.license == "cc-by"
    assert merged.fulltext_kind == "jats"
    assert merged.link == epmc_paper.link


@pytest.mark.parametrize("reverse", [False, True])
def test_merge_keeps_license_with_preferred_copy_when_license_is_unknown(reverse):
    from mentor.scholar.search import _merge

    repository = Paper(
        "repo",
        "Crop health article",
        2024,
        link="https://repository.test/paper.pdf",
        fulltext_url="https://repository.test/paper.pdf",
        fulltext_kind="pdf",
        license="cc-by-nc",
    )
    europe_pmc = Paper(
        "pmc",
        "Crop health article",
        2024,
        link="https://europepmc.org/article/PMC/PMC42",
        fulltext_url="https://europepmc.test/PMC42/fullTextXML",
        fulltext_kind="jats",
        pmcid="PMC42",
    )
    first, second = (europe_pmc, repository) if reverse else (repository, europe_pmc)
    merged = _merge(first, second)

    assert merged.link == europe_pmc.link
    assert merged.fulltext_url == europe_pmc.fulltext_url
    assert merged.fulltext_kind == "jats"
    assert merged.license == ""


def test_arxiv_gate_serializes_slow_requests_and_spaces_starts(monkeypatch):
    from mentor.scholar.base import RateGate

    now = [0.0]
    active = [0]
    maximum = [0]
    starts = []
    guard = Lock()

    def handler(request):
        with guard:
            active[0] += 1
            maximum[0] = max(maximum[0], active[0])
            starts.append(now[0])
        time.sleep(0.02)
        with guard:
            active[0] -= 1
        return httpx.Response(200, content=b'<feed xmlns="http://www.w3.org/2005/Atom"/>')

    monkeypatch.setattr(
        arxiv,
        "RATE_GATE",
        RateGate(3.0, sleep=lambda delay: now.__setitem__(0, now[0] + delay), clock=lambda: now[0]),
    )
    cfg = load_config()
    with httpx.Client(transport=httpx.MockTransport(handler)) as client, ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(arxiv.search, client, "crop health", cfg, from_year=2021) for _ in range(2)]
        [future.result() for future in futures]
    assert maximum[0] == 1
    assert starts[1] - starts[0] >= 3


def test_doaj_gate_applies_half_second_spacing_with_fake_clock(monkeypatch):
    from mentor.scholar.base import RateGate

    now = [0.0]
    starts = []
    gate = RateGate(0.5, sleep=lambda delay: now.__setitem__(0, now[0] + delay), clock=lambda: now[0])
    monkeypatch.setattr(doaj, "RATE_GATE", gate)

    def handler(request):
        starts.append(now[0])
        return httpx.Response(200, json={"results": []})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        doaj.search(client, "crop health", load_config(), from_year=2021)
        doaj.search(client, "crop health", load_config(), from_year=2021)
    assert starts == [0.0, 0.5]


def test_search_merges_any_shared_identifier_and_prefers_epmc_bundle(monkeypatch):
    from mentor.scholar import search as search_module

    paper1 = Paper(
        "1",
        "Crop health paper",
        2024,
        doi="10.5555/x",
        link="https://x.test/oa",
        fulltext_url="https://x.test/a.pdf",
        fulltext_kind="pdf",
        sources=("OpenAlex",),
    )
    paper2 = Paper(
        "2",
        "Different title",
        2024,
        pmcid="PMC123",
        link="https://europepmc.org/article/PMC/PMC123",
        fulltext_url="https://e.test/jats",
        fulltext_kind="jats",
        doi="10.5555/x",
        sources=("Europe PMC",),
    )
    paper3 = Paper(
        "3",
        "Different preprint title",
        2024,
        arxiv_id="2401.00001",
        link="https://arxiv.org/abs/2401.00001",
        fulltext_url="https://arxiv.org/html/2401.00001",
        fulltext_kind="arxiv",
        sources=("arXiv",),
    )
    paper4 = Paper("4", "Crop health paper", 2024, link="https://doaj.test/article", sources=("DOAJ",))
    paper5 = Paper(
        "5",
        "Elsewhere titled preprint",
        2024,
        arxiv_id="2401.00001",
        doi="10.5555/arxiv",
        link="https://s2.test/paper",
        sources=("Semantic Scholar",),
    )
    monkeypatch.setattr(search_module.openalex, "search", lambda *a, **k: [paper1])

    def core_failure(*args, **kwargs):
        raise SourceError("CORE", "needs_key")

    monkeypatch.setattr(search_module.core, "search", core_failure)
    monkeypatch.setattr(search_module.doaj, "search", lambda *a, **k: [])
    monkeypatch.setattr(search_module.semantic_scholar, "search", lambda *a, **k: [paper5])
    monkeypatch.setattr(search_module.arxiv, "search", lambda *a, **k: [paper3, paper4])
    monkeypatch.setattr(search_module.europepmc, "search", lambda *a, **k: [paper2])
    monkeypatch.setattr(search_module, "rank", lambda papers, *a, **k: papers)
    with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(500))) as client:
        result = search_all("crop health", load_config(), keys={}, today=date(2026, 10, 30), client=client)
    assert len(result.papers) == 2
    merged = next(p for p in result.papers if p.doi == "10.5555/x")
    assert merged.fulltext_kind == "jats"
    assert merged.link == paper2.link and merged.fulltext_url == paper2.fulltext_url
    assert merged.doi and merged.pmcid and not merged.arxiv_id
    assert set(merged.sources) == {"OpenAlex", "Europe PMC", "DOAJ"}
    arxiv_merged = next(p for p in result.papers if p.arxiv_id)
    assert arxiv_merged.doi == "10.5555/arxiv"
    assert set(arxiv_merged.sources) == {"arXiv", "Semantic Scholar"}


def test_search_request_budget_venue_lookup_and_source_isolation(monkeypatch):
    from mentor.scholar import search as search_module

    many = [
        Paper(
            str(i),
            f"Crop health paper {i}",
            2024,
            issns=(f"1234-{i:04d}",),
            link=f"https://papers.test/{i}",
            sources=("OpenAlex",),
        )
        for i in range(60)
    ]
    many.append(Paper("bad", "Not OA", 2024, link="ftp://papers.test/private"))
    monkeypatch.setattr(
        search_module.openalex,
        "search",
        lambda client, *a, **k: client.get("https://api.openalex.test/works") and many,
    )

    def failing_source(client, *args, **kwargs):
        client.get("https://api.example.test/source")
        raise SourceError("source", "http")

    def empty_source(client, *args, **kwargs):
        client.get("https://api.example.test/source")
        return []

    monkeypatch.setattr(search_module.core, "search", failing_source)
    monkeypatch.setattr(search_module.doaj, "search", empty_source)
    monkeypatch.setattr(search_module.semantic_scholar, "search", empty_source)
    monkeypatch.setattr(search_module.arxiv, "search", empty_source)
    monkeypatch.setattr(search_module.europepmc, "search", empty_source)
    monkeypatch.setattr(search_module, "rank", lambda papers, *args, **kwargs: papers)
    venue_requests = []
    requests = []

    def handler(request):
        requests.append(request)
        if request.url.path == "/sources":
            venue_requests.append(request)
            return httpx.Response(500)
        return httpx.Response(200, json={})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = search_all("crop health", load_config(), keys={}, today=date(2026, 10, 30), client=client)
    assert len(result.papers) == 15
    assert all(p.link.startswith("https://") for p in result.papers)
    assert result.statuses["CORE"].error == "http"
    assert len(venue_requests) == 1
    assert venue_requests[0].url.params["per_page"] == "50"
    assert len(venue_requests[0].url.params["filter"].split("|")[1:]) == 49
    assert len(requests) <= 7


def test_search_request_budget_includes_real_semantic_retry_and_venue_lookup(monkeypatch):
    from mentor.scholar import search as search_module

    monkeypatch.setattr(arxiv, "RATE_GATE", NoWait())
    monkeypatch.setattr(doaj, "RATE_GATE", NoWait())
    monkeypatch.setattr(search_module, "rank", lambda papers, *args, **kwargs: papers)
    original_search = semantic_scholar.search.__wrapped__
    retry_sleeps = []

    def retry_without_wait(client, query, cfg, **kwargs):
        return original_search(client, query, cfg, sleep=retry_sleeps.append, **kwargs)

    monkeypatch.setattr(semantic_scholar, "search", retry_without_wait)
    requests = []
    semantic_calls = []
    venue_calls = []

    def handler(request):
        requests.append(request)
        if request.url.host == "api.semanticscholar.org":
            semantic_calls.append(request)
            if len(semantic_calls) == 1:
                return httpx.Response(429, headers={"Retry-After": "0.25"})
            return httpx.Response(200, json={"data": []})
        if request.url.host == "api.openalex.org" and request.url.path == "/sources":
            venue_calls.append(request)
            return httpx.Response(200, json={"results": []})
        if request.url.host == "api.openalex.org":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "id": "W1",
                            "title": "Crop health paper",
                            "publication_year": 2024,
                            "open_access": {"is_oa": True},
                            "best_oa_location": {"landing_page_url": "https://papers.test/oa"},
                            "primary_location": {"source": {"issn": ["1234-5678"]}},
                        }
                    ]
                },
            )
        if request.url.host == "doaj.org":
            return httpx.Response(200, json={"results": []})
        if request.url.host == "export.arxiv.org":
            return httpx.Response(200, content=b'<feed xmlns="http://www.w3.org/2005/Atom"/>')
        return httpx.Response(200, json={"resultList": {"result": []}})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = search_all("crop health", load_config(), keys={}, today=date(2026, 10, 30), client=client)
    assert len(result.papers) == 1
    assert len(semantic_calls) == 2
    assert retry_sleeps == [0.25]
    assert len(venue_calls) == 1
    assert len(requests) <= 7


def test_fulltext_pins_validated_ip_and_preserves_tls_name_and_host():
    from socket import AF_INET, SOCK_STREAM

    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, content=b"%PDF-1.7 synthetic")

    def resolver(host, port):
        return [(AF_INET, SOCK_STREAM, 6, "", ("8.8.8.8", 0))]

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = _fetch("https://papers.example.test/file.pdf", client, 1000, resolver, load_config())
    assert result.kind == "pdf"
    assert str(seen[0].url.host) == "8.8.8.8"
    assert seen[0].headers["host"] == "papers.example.test"
    assert seen[0].extensions["sni_hostname"] == b"papers.example.test"


def test_fulltext_blocks_all_nonpublic_ip_classes_and_redirects():
    from socket import AF_INET, SOCK_STREAM

    for value in [
        "10.0.0.1",
        "127.0.0.1",
        "169.254.1.2",
        "224.0.0.1",
        "0.0.0.0",
        "::1",
        "fe80::1",
        "ff02::1",
        "::ffff:127.0.0.1",
    ]:

        def resolver(host, port, value=value):
            return [(AF_INET, SOCK_STREAM, 6, "", (value, 0))]

        assert _public_host("sample.test", resolver) is None

    def public(host, port):
        address = "127.0.0.1" if host == "127.0.0.1" else "224.0.0.1" if host == "224.0.0.1" else "8.8.8.8"
        return [(2, 1, 6, "", (address, 0))]

    for location in ["http://127.0.0.1/private", "http://224.0.0.1/private"]:
        requests = []
        with httpx.Client(
            transport=httpx.MockTransport(
                lambda request, location=location, requests=requests: (
                    requests.append(request) or httpx.Response(302, headers={"Location": location})
                )
            )
        ) as client:
            assert _fetch("https://sample.test/a", client, 1000, public, load_config()) is None
        assert len(requests) == 1


def test_fulltext_redirect_cap_bytes_sniffing_and_malformed_location():
    from socket import AF_INET, SOCK_STREAM

    def resolver(host, port):
        return [(AF_INET, SOCK_STREAM, 6, "", ("8.8.8.8", 0))]

    calls = []

    def redirect(request):
        calls.append(request)
        return httpx.Response(302, headers={"Location": f"/hop{len(calls)}"})

    with httpx.Client(transport=httpx.MockTransport(redirect)) as client:
        assert _fetch("https://sample.test/a", client, 1000, resolver, load_config(), max_redirects=3) is None
    assert len(calls) == 4
    with httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(302, headers={"Location": "http://["}))
    ) as client:
        assert _fetch("https://sample.test/a", client, 1000, resolver, load_config()) is None
    with httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, content=b"%PDF-" + b"x" * 20))
    ) as client:
        assert _fetch("https://sample.test/a", client, 10, resolver, load_config()) is None
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, content=b"<html><article>not jats</article></html>")
        )
    ) as client:
        assert _fetch("https://sample.test/a", client, 1000, resolver, load_config()).kind == "html"
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200, content=b"<article><h2>Introduction</h2><p>HTML fragment</p></article>"
            )
        )
    ) as client:
        assert _fetch("https://sample.test/a", client, 1000, resolver, load_config()).kind == "html"
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                content=(
                    b'<?xml version="1.0"?><article xmlns="http://www.w3.org/1999/xhtml">'
                    b"<body><h2>Introduction</h2></body></article>"
                ),
            )
        )
    ) as client:
        assert _fetch("https://sample.test/a", client, 1000, resolver, load_config()).kind == "html"
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, content=b"<article><front/><body/></article>")
        )
    ) as client:
        assert _fetch("https://sample.test/a", client, 1000, resolver, load_config()).kind == "jats"


def test_structure_jats_nested_counts_backmatter_and_moves_are_clean():
    xml = b"""<article><body><p>Context paragraph with <xref ref-type="bibr">[1]</xref>.</p>
    <sec><title>Methodology</title><sec><title>Participants</title>
    <p>Many invented method words live here and these words fill the synthetic section to a visible count.
    More invented method details are added to ensure its parent count rounds upward beyond zero.</p>
    </sec></sec>
    <sec><title>Results</title><p>Invented findings and outcomes are described here with
    additional results details.
    More invented evidence makes the parent section's approximate count visible.</p>
    <sec><p>Untitled continuation belongs to results here and adds further invented result details.
    Additional synthetic result words are included.</p></sec></sec>
    <sec sec-type="ethics"><title>Ethics statement</title><p>Excluded words.</p></sec>
    <sec sec-type="supplementary-material"><title>Supplementary material</title></sec></body>
    <back><ack><title>Acknowledgements</title></ack><ref-list><title>References</title></ref-list></back></article>"""
    outline = parse_jats(xml)
    sections = analyse(outline, "").sections
    assert sections[0]["title"] == "Introduction"
    assert next(s for s in outline.sections if s.title == "Methodology").words > 0
    result = next(x for x in sections if x["title"] == "Results")
    assert result["words"] > 0
    assert all(x["title"] != "Section" and x["title"] != "Ethics statement" for x in sections)
    assert len(outline.back_matter) >= 3
    assert len(analyse(outline, "").back_matter) >= 3
    assert (
        "prior work"
        in analyse(
            parse_jats(
                b"<article><body><p>Prior research has however produced mixed findings in prior literature "
                b"with many citations (Smith, 2020) and more evidence [2].</p></body></article>"
            ),
            "",
        ).intro_moves
    )


def test_structure_html_pdf_abstract_moves_and_summary_limit():
    html = """<html><body><h1>Springer page title</h1><h2>Abstract</h2><p>Ignored abstract</p>
    <main><h1>Article title</h1><h2><span>1</span> Introduction</h2><p>Invented body text starts here.</p>
    <h2><span>2</span> Methodology</h2><p>Invented method body appears here.</p>
    <h2>Ethics declarations</h2><p>Exclude this boilerplate text.</p></main></body></html>"""
    outline = parse_html(html)
    assert [s.title for s in outline.sections] == ["Introduction", "Methodology"]
    assert "Ethics declarations" in outline.back_matter
    nested = parse_html(
        "<main><h2>Methods</h2><p>Own method words here.</p><h3>Participants</h3>"
        "<p>Subsection participant words are included in the parent.</p></main>"
    )
    assert nested.sections[0].words > nested.sections[1].words
    pdf = parse_pdf_text(
        "Journal Name\nAuthor Names\nABSTRACT\nArticle history:\n1 INTRODUCTION\n"
        "Invented introduction body here.\n2 METHOD\nInvented method body.\n"
        "2.1 Participants\nMany invented participant words make the subsection count visible.\n"
        "C : Conceptualization\nREFERENCES\nReferences body\n"
    )
    assert [s.title for s in pdf.sections] == ["INTRODUCTION", "METHOD", "Participants"]
    assert pdf.sections[1].words > pdf.sections[2].words
    assert pdf.sections[2].level == 2
    abstract = " ".join(["Context sentence." for _ in range(10)])
    structure = analyse(None, abstract)
    assert structure.intro_moves == "context (s1–10)"
    assert len(summarise(structure, 1000)) <= 1000
    assert "Invented body text starts here" not in summarise(analyse(outline, ""), 1000)
    assert "Springer page title" not in summarise(analyse(outline, ""), 1000)
    arxiv_outline = parse_html(
        '<section class="ltx_section"><h2 class="ltx_title ltx_title_section">'
        '<span>1</span> Introduction</h2><p class="ltx_p">Synthetic arXiv paragraph.</p></section>'
    )
    assert arxiv_outline.sections[0].title == "Introduction"
    assert arxiv_outline.sections[0].paragraphs == ["Synthetic arXiv paragraph."]


def test_structure_contribution_list_and_abstract_run_cap():
    xml = b"""<article><body><sec><title>Introduction</title>
    <p>Our findings are novel and this study provides two contributions.</p>
    <list><list-item><p>First synthetic contribution.</p></list-item>
    <list-item><p>Second synthetic contribution.</p></list-item></list></sec></body></article>"""
    result = analyse(parse_jats(xml), "")
    assert result.contribution == "end of introduction, as a list"
    abstract = (
        "Aim: we investigate. Context sentence. Prior studies [1]. This study investigates. "
        "Another context sentence. More prior work [2]. However, little is known. "
        "Context returns. Our findings are novel. Final context sentence."
    )
    moves = analyse(None, abstract).intro_moves
    assert len(moves.split(" → ")) <= 8
    assert moves.endswith("→ …")


def test_structured_abstract_labels_are_preserved_in_breakdown_and_summary():
    abstract = (
        "Background: Crop health varies across regions. "
        "Methods: Researchers sampled invented fields. "
        "Results: The synthetic measure increased. "
        "Conclusions: The approach may help growers."
    )

    structure = analyse(None, abstract)

    assert [section["title"] for section in structure.sections] == [
        "Background",
        "Methods",
        "Results",
        "Conclusions",
    ]
    summary = summarise(structure, 1000)
    assert all(label in summary for label in ("Background", "Methods", "Results", "Conclusions"))
    assert summary.startswith("Abstract only (full text unavailable): Sections:")


def test_jats_counts_each_nested_level_once_and_includes_list_paragraphs():
    xml = b"""<article><body><sec><title>Methods</title><p>one two</p>
    <sec><title>Collection</title><p>three four</p>
    <sec><title>Analysis</title><p>five six</p></sec></sec></sec>
    <sec><title>Introduction</title><list><list-item><p>This study makes a novel contribution.</p>
    <p>First point. Second point.</p></list-item></list></sec></body></article>"""
    outline = parse_jats(xml)
    method, collection, analysis = outline.sections[:3]
    assert (method.words, collection.words, analysis.words) == (6, 4, 2)
    structure = analyse(outline, "")
    assert structure.methods == "Collection; Analysis"
    assert structure.contribution == "end of introduction, as a list"
    intro = next(section for section in outline.sections if section.title == "Introduction")
    assert intro.words == 10
    assert "This study makes a novel contribution." in intro.paragraphs


@pytest.mark.parametrize(
    "section_title,expected_en,expected_vi",
    [
        ("Discussion", "End of discussion, in prose", "Cuối phần thảo luận, trình bày bằng văn xuôi"),
        ("Conclusion", "End of conclusion, in prose", "Cuối phần kết luận, trình bày bằng văn xuôi"),
    ],
)
def test_discussion_and_conclusion_contribution_locations_translate(
    section_title, expected_en, expected_vi, monkeypatch
):
    from mentor.i18n import translate
    from mentor.ui.references import _translated_contribution

    xml = (
        f"<article><body><sec><title>{section_title}</title>"
        "<p>Our findings make a novel contribution to this topic.</p></sec></body></article>"
    ).encode()
    detected = analyse(parse_jats(xml), "").contribution
    assert detected == f"end of {section_title.casefold()}, in prose"
    monkeypatch.setattr("mentor.ui.references.t", lambda key: translate("en", key))
    assert _translated_contribution(detected) == expected_en
    monkeypatch.setattr("mentor.ui.references.t", lambda key: translate("vi", key))
    assert _translated_contribution(detected) == expected_vi


def test_structure_for_dispatches_with_fake_fetch_and_expected_parse_failure(monkeypatch):
    from mentor.scholar import fulltext

    paper = Paper("paper", "Crop health", 2024, abstract="This study examines crop health.")
    monkeypatch.setattr(fulltext, "fetch_fulltext", lambda *args: fulltext.FullText("jats", b"<bad"))
    result = structure_for(paper, load_config(), object())
    assert result.level == "abstract"
    monkeypatch.setattr(
        fulltext,
        "fetch_fulltext",
        lambda *args: fulltext.FullText("html", "<h2>Introduction</h2><p>Invented paragraph.</p>"),
    )
    assert structure_for(paper, load_config(), object()).level == "full"


def test_structure_pdf_pypdf_limit_error_falls_back_to_abstract(monkeypatch):
    from io import BytesIO

    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    from mentor.scholar import fulltext

    malformed_pdf = b"%PDF-1.4\n4 0 obj << /Length 99999999 >> stream\nshort\nendstream\nendobj"
    paper = Paper("paper", "Crop health", 2024, abstract="This study examines crop health.")
    monkeypatch.setattr(fulltext, "fetch_fulltext", lambda *args: fulltext.FullText("pdf", malformed_pdf))
    with pytest.raises(PyPdfError):
        PdfReader(BytesIO(malformed_pdf))
    result = structure_for(paper, load_config(), object())

    assert result.level == "abstract"
    assert result.intro_moves


def test_rank_age_formula_and_shuffled_input_order():
    papers = [Paper("a", "Crop health", 2021, citations=100), Paper("b", "Crop health", 2025, citations=20)]
    papers.extend(
        [Paper("c", "Crop health", 2025, citations=20), Paper("d", "Crop health", 2025, citations=20)]
    )
    args = dict(today=date(2026, 10, 30), recent_years=5)
    first = rank(papers, "crop health", **args)
    second = rank(list(reversed(papers)), "crop health", **args)
    assert [p.key for p in first] == [p.key for p in second]
    assert [p.key for p in rank(papers, "crop health", **args)] == [
        p.key for p in rank([papers[3], papers[1], papers[0], papers[2]], "crop health", **args)
    ]
    assert rank([Paper("x", "Ocean currents", 2025)], "crop health", **args) == []
    old = Paper("old", "Crop health", 2021, citations=100)
    assert _citation_signal(old, args["today"]) == pytest.approx(__import__("math").log1p(100 / 5))
    assert _venue_signal(Paper("preprint", "Crop health", is_preprint=True)) == 0
    assert _venue_signal(Paper("journal", "Crop health")) == 0.3
