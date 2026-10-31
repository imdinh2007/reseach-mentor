"""No-network checks for local scholarly parsing and HTTP adapter safety."""

from datetime import date
from pathlib import Path

import httpx
import pytest

from mentor.config import load_config
from mentor.scholar import openalex
from mentor.scholar.base import SourceError
from mentor.scholar.ranking import rank
from mentor.scholar.structure import analyse, parse_jats, summarise

FIXTURES = Path(__file__).parent / "fixtures" / "scholar"


def test_openalex_uses_mock_transport_and_maps_oa_fields():
    fixture = (FIXTURES / "openalex.json").read_bytes()
    seen = {}

    def handler(request):
        seen.update(request.headers)
        assert "api_key" not in str(request.url)
        return httpx.Response(200, content=fixture)

    cfg = load_config()
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        papers = openalex.search(client, "crop health", cfg, from_year=2021, api_key="secret-value")
    assert len(papers) == 1
    assert papers[0].doi == "10.5555/fake.1"
    assert papers[0].link.endswith("fake.pdf")
    assert papers[0].license == "cc-by"
    assert papers[0].authors == ("Alex Researcher", "Bình Nguyễn")
    assert seen["authorization"] == "Bearer secret-value"


def test_openalex_rate_limit_is_safe_and_key_is_not_in_error():
    cfg = load_config()
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(429))) as client:
        with pytest.raises(SourceError) as error:
            openalex.search(client, "crop health", cfg, from_year=2021, api_key="private-token")
    assert error.value.kind == "rate_limited"
    assert "private-token" not in str(error.value)


def test_structure_analysis_is_local_and_summary_is_compact():
    outline = parse_jats((FIXTURES / "outline.xml").read_bytes())
    result = analyse(outline, "")
    text = summarise(result, 1000)
    assert [section["title"] for section in result.sections] == ["Introduction", "Methods", "Results"]
    assert "gap" in result.intro_moves
    assert len(text) <= 1000
    assert "Invented participant description" not in text


def test_ranking_drops_irrelevant_items_and_is_deterministic():
    from mentor.scholar.base import Paper

    relevant = Paper("a", "Crop health methods", 2024, citations=10, abstract="crop health")
    irrelevant = Paper("b", "Ocean currents", 2025, citations=1000)
    args = dict(today=date(2026, 10, 30), recent_years=5)
    assert rank([irrelevant, relevant], "crop health", **args) == [relevant]
    assert rank([relevant], "crop health", **args) == rank([relevant], "crop health", **args)


def test_semantic_scholar_retries_only_when_retry_after_is_short():
    from mentor.scholar import semantic_scholar

    cfg = load_config()
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(429, headers={"Retry-After": "10"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SourceError) as error:
            semantic_scholar.search(client, "crop health", cfg, from_year=2021)
    assert error.value.kind == "rate_limited"
    assert len(calls) == 1


def test_every_adapter_parses_authors_from_its_existing_response(monkeypatch):
    from mentor.scholar import arxiv, core, doaj, europepmc, semantic_scholar
    from mentor.scholar.base import RateGate

    cfg = load_config()

    class Client:
        def __init__(self, payload):
            self.payload = payload

        def get(self, *args, **kwargs):
            return httpx.Response(
                200, json=self.payload, request=httpx.Request("GET", "https://example.test")
            )

    assert europepmc.search(
        Client(
            {
                "resultList": {
                    "result": [
                        {
                            "pubYear": "2024",
                            "isOpenAccess": "Y",
                            "title": "T",
                            "id": "x",
                            "authorString": "A One, B Two",
                        }
                    ]
                }
            }
        ),
        "x",
        cfg,
        from_year=2020,
    )[0].authors == ("A One", "B Two")
    s2 = {
        "data": [
            {
                "title": "T",
                "year": 2024,
                "openAccessPdf": {"url": "https://example.test/p.pdf"},
                "authors": [{"name": "A One"}, {"name": "B Two"}],
            }
        ]
    }
    assert semantic_scholar.search(Client(s2), "x", cfg, from_year=2020, sleep=lambda _: None)[0].authors == (
        "A One",
        "B Two",
    )
    monkeypatch.setattr(doaj, "RATE_GATE", RateGate(0))
    dj = {
        "results": [
            {
                "bibjson": {
                    "title": "T",
                    "year": "2024",
                    "link": [{"type": "fulltext", "url": "https://example.test/p"}],
                    "author": [{"name": "A One"}, {"name": "B Two"}],
                }
            }
        ]
    }
    assert doaj.search(Client(dj), "x", cfg, from_year=2020)[0].authors == ("A One", "B Two")
    core_row = {
        "results": [
            {
                "id": "1",
                "title": "T",
                "yearPublished": 2024,
                "downloadUrl": "https://example.test/p",
                "authors": [{"name": "A One"}, {"name": "B Two"}],
            }
        ]
    }
    assert core.search(Client(core_row), "x", cfg, from_year=2020, api_key="key")[0].authors == (
        "A One",
        "B Two",
    )
    monkeypatch.setattr(arxiv, "RATE_GATE", RateGate(0))

    class AtomClient:
        def get(self, *args, **kwargs):
            body = (
                b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>T</title>'
                b"<id>https://arxiv.org/abs/1234.5678</id><published>2024-01-01</published>"
                b"<author><name>A One</name></author><author><name>B Two</name></author></entry></feed>"
            )
            return httpx.Response(200, content=body, request=httpx.Request("GET", "https://example.test"))

    assert arxiv.search(AtomClient(), "x", cfg, from_year=2020)[0].authors == ("A One", "B Two")


def test_author_names_collapse_whitespace_drop_empty_cap_and_merge_first_value():
    from mentor.scholar.base import Paper, clean_authors
    from mentor.scholar.search import _merge

    names = clean_authors(["  Ada   One ", "", "B" * 120, *[f"Author {i}" for i in range(12)]])
    assert len(names) == 10 and names[0] == "Ada One" and len(names[1]) == 100
    first = Paper("same", "Title", authors=())
    second = Paper("same", "Title", authors=("Later author",))
    third = Paper("same", "Title", authors=("First author",))
    assert _merge(_merge(first, second), third).authors == ("Later author",)


def test_rate_gate_uses_injected_clock_and_sleep():
    from mentor.scholar.base import RateGate

    now = [0.0]
    sleeps = []

    def sleep(delay):
        sleeps.append(delay)
        now[0] += delay

    gate = RateGate(3.0, sleep=sleep, clock=lambda: now[0])
    gate.wait()
    gate.wait()
    assert sleeps == [3.0]
    assert now[0] == 3.0


def test_fulltext_rechecks_redirect_hosts_and_sniffs_payloads():
    from socket import AF_INET, SOCK_STREAM

    from mentor.scholar.fulltext import _fetch

    cfg = load_config()
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(302, headers={"Location": "http://127.0.0.1/private"})

    def resolver(host, port):
        address = "8.8.8.8" if host == "public.example.test" else "127.0.0.1"
        return [(AF_INET, SOCK_STREAM, 6, "", (address, 0))]

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert _fetch("https://public.example.test/paper", client, 1000, resolver, cfg) is None
    assert len(requests) == 1

    body = b"%PDF-1.7 synthetic"
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body))) as client:
        result = _fetch("https://public.example.test/paper", client, 1000, resolver, cfg)
    assert result.kind == "pdf"
