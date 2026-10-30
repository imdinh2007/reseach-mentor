"""Fetch and inspect open full text only after an explicit student action."""

from __future__ import annotations

import ipaddress
import re
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

import httpx

from mentor.scholar import arxiv
from mentor.scholar.base import Paper, user_agent


@dataclass
class FullText:
    kind: str
    data: bytes | str


def _public_host(host, resolver=socket.getaddrinfo):
    try:
        addresses = resolver(host, None)
        validated = []
        for item in addresses:
            address = ipaddress.ip_address(item[4][0])
            if (
                isinstance(address, ipaddress.IPv6Address)
                and address.ipv4_mapped is not None
            ):
                address = address.ipv4_mapped
            if (
                not address.is_global or address.is_private or address.is_loopback or address.is_link_local
                or address.is_reserved or address.is_multicast or address.is_unspecified
            ):
                return None
            validated.append(address)
        return validated[0] if validated else None
    except (OSError, ValueError):
        return False


def _fetch(url, client, cap, resolver, cfg, max_redirects=3):
    current = url
    for _ in range(max_redirects + 1):
        try:
            parsed = urlparse(current)
            host = parsed.hostname
            _port = parsed.port
        except (ValueError, httpx.InvalidURL):
            return None
        if (
            parsed.scheme not in {"http", "https"}
            or not host
            or parsed.username is not None
            or parsed.password is not None
            or not (address := _public_host(host, resolver))
        ):
            return None
        try:
            pinned = httpx.URL(current).copy_with(host=str(address))
            host_header = parsed.netloc
            headers = {"User-Agent": user_agent(cfg), "Host": host_header}
            extensions = {"sni_hostname": host.encode("idna")} if parsed.scheme == "https" else {}

            def consume(request_url=pinned, request_headers=headers, request_extensions=extensions):
                with client.stream(
                    "GET", request_url, follow_redirects=False, headers=request_headers,
                    extensions=request_extensions
                ) as response:
                    if response.status_code in {301, 302, 303, 307, 308}:
                        return response.status_code, response.headers.get("location"), b""
                    if response.status_code >= 400:
                        return response.status_code, None, b""
                    chunks = []
                    size = 0
                    for chunk in response.iter_bytes():
                        size += len(chunk)
                        if size > cap:
                            return 413, None, b""
                        chunks.append(chunk)
                    return response.status_code, None, b"".join(chunks)

            status, location, body = (
                arxiv.RATE_GATE.request(consume)
                if host.casefold().endswith("arxiv.org")
                else consume()
            )
            if status in {301, 302, 303, 307, 308}:
                if not location:
                    return None
                try:
                    current = urljoin(current, location)
                    httpx.URL(current)
                except (ValueError, httpx.InvalidURL):
                    return None
                continue
            if status >= 400:
                return None
        except (httpx.HTTPError, httpx.InvalidURL, ValueError, UnicodeError, OSError):
            return None
        sample = body[:1000].lstrip().lower()
        if body.startswith(b"%PDF-"):
            return FullText("pdf", body)
        if b"<html" in sample or b"<!doctype html" in sample:
            return FullText("html", body)
        if b"<article" in sample or b"<?xml" in sample:
            root = re.search(rb"<(?:[a-z0-9_-]+:)?article\b([^>]*)>", sample)
            root_attrs = root.group(1) if root else b""
            xhtml = b"xhtml" in root_attrs or b"1999/xhtml" in root_attrs
            jats = not xhtml and (
                b"jats" in root_attrs or b"<front" in sample or b"<body" in sample
            )
            return FullText("jats" if jats else "html", body)
        if b"<body" in sample:
            return FullText("html", body)
        return None
    return None


def fetch_fulltext(
    paper: Paper, cfg, client: httpx.Client, *, resolver=socket.getaddrinfo
) -> FullText | None:
    urls = []
    if paper.pmcid:
        urls.append((f"https://www.ebi.ac.uk/europepmc/webservices/rest/{paper.pmcid}/fullTextXML", "jats"))
    if paper.arxiv_id:
        urls.extend(
            (
                (f"https://arxiv.org/html/{paper.arxiv_id}", "html"),
                (f"https://arxiv.org/pdf/{paper.arxiv_id}", "pdf"),
            )
        )
    if paper.fulltext_url:
        urls.append((paper.fulltext_url, paper.fulltext_kind))
    seen = set()
    for url, kind in urls:
        if url in seen:
            continue
        seen.add(url)
        result = _fetch(url, client, cfg.scholar.fulltext_max_bytes, resolver, cfg)
        if result:
            if kind == "jats" and result.kind != "pdf":
                result.kind = "jats"
            elif kind == "arxiv" and result.kind == "html":
                result.kind = "html"
            return result
    return None
