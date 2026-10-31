"""Shared paper types and safe helpers used by the scholarly API adapters."""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass
from functools import wraps
from urllib.parse import urlparse

import httpx


@dataclass
class Paper:
    key: str
    title: str
    year: int | None = None
    venue: str = ""
    issns: tuple[str, ...] = ()
    doi: str = ""
    arxiv_id: str = ""
    pmcid: str = ""
    citations: int | None = None
    link: str = ""
    fulltext_url: str = ""
    fulltext_kind: str = ""
    license: str = ""
    is_preprint: bool = False
    abstract: str = ""
    sources: tuple[str, ...] = ()
    venue_impact: float | None = None
    authors: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Keep author names in a bounded, display-ready shape at construction time."""
        self.authors = clean_authors(self.authors)


def clean_authors(values) -> tuple[str, ...]:
    """Keep the first ten useful display names after whitespace cleanup."""
    if not isinstance(values, (list, tuple)):
        return ()
    result = []
    for value in values:
        if isinstance(value, dict):
            value = value.get("display_name") or value.get("name")
        if not isinstance(value, str):
            continue
        name = " ".join(value.split())[:100]
        if name:
            result.append(name)
        if len(result) == 10:
            break
    return tuple(result)


class SourceError(Exception):
    """A safe, source-specific failure; it never contains response or credential data."""

    def __init__(self, source: str, kind: str):
        if kind not in {"rate_limited", "timeout", "needs_key", "http", "bad_response"}:
            kind = "bad_response"
        self.source = source
        self.kind = kind
        super().__init__(f"{source}:{kind}")


def http_get(client: httpx.Client, url: str, *, params=None, headers=None, source="Scholar"):
    """Make one bounded API request and convert transport failures to safe errors."""
    try:
        response = client.get(url, params=params, headers=headers)
    except httpx.TimeoutException as exc:
        raise SourceError(source, "timeout") from exc
    except httpx.RequestError as exc:
        raise SourceError(source, "http") from exc
    if response.status_code == 429:
        raise SourceError(source, "rate_limited")
    if response.status_code >= 400:
        raise SourceError(source, "http")
    try:
        return response.json()
    except (ValueError, UnicodeDecodeError) as exc:
        raise SourceError(source, "bad_response") from exc


def normalise_doi(value: str | None) -> str:
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", (value or "").strip(), flags=re.I).lower()


def normalise_title(value: str) -> str:
    return " ".join(re.findall(r"\w+", value.casefold()))


def clean_query(value: str) -> str:
    """Keep plain searchable words and remove query-language operators."""
    value = " ".join(value.split())[:200]
    safe = "".join(
        char if char.isalpha() or char.isdigit() or char.isspace() or char in "-'’" else " " for char in value
    )
    return " ".join(safe.split())[:200]


def user_agent(cfg=None) -> str:
    """Identify this app politely, adding the configured contact when available."""
    contact = getattr(getattr(cfg, "scholar", None), "contact_email", "")
    return "ResearchPaperMentor/1.0" + (f" (mailto:{contact})" if contact else "")


def usable_url(value: str) -> bool:
    try:
        return urlparse(value).scheme in {"http", "https"} and bool(urlparse(value).hostname)
    except ValueError:
        return False


class RateGate:
    """Serialize a source's calls and leave the required interval between them."""

    def __init__(self, min_interval: float, *, sleep=time.sleep, clock=time.monotonic):
        self.min_interval = min_interval
        self.sleep = sleep
        self.clock = clock
        self.lock = threading.Lock()
        self.last_call: float | None = None

    def wait(self) -> None:
        with self.lock:
            now = self.clock()
            if self.last_call is not None:
                delay = self.min_interval - (now - self.last_call)
                if delay > 0:
                    self.sleep(delay)
                    now = self.clock()
            self.last_call = now

    def request(self, callback):
        """Hold the process-wide gate from spacing check through completion of a request."""
        with self.lock:
            now = self.clock()
            if self.last_call is not None:
                delay = self.min_interval - (now - self.last_call)
                if delay > 0:
                    self.sleep(delay)
            self.last_call = self.clock()
            # Start spacing is measured from starts; the lock serializes the complete transfer.
            return callback()


def safe_search(source: str):
    """Guarantee malformed source data never leaks an unexpected adapter exception."""

    def decorate(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            try:
                return function(*args, **kwargs)
            except SourceError:
                raise
            except httpx.TimeoutException as exc:
                raise SourceError(source, "timeout") from exc
            except httpx.RequestError as exc:
                raise SourceError(source, "http") from exc
            except Exception as exc:
                raise SourceError(source, "bad_response") from exc

        return wrapped

    return decorate
