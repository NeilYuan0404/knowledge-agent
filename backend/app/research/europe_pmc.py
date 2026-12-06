"""Bounded public lookups through the Europe PMC REST API."""

import asyncio
import json
import re
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from typing import Literal
from urllib.parse import quote, urlsplit
from uuid import UUID
from xml.etree import ElementTree

import httpx
from pydantic import BaseModel, ConfigDict

from app.core.config import settings
from app.models import get_datetime_utc

SEARCH_PARAMETERS = {"resultType": "core", "format": "json", "pageSize": "5"}
MAX_RESPONSE_BYTES = 2_000_000
MAX_FULL_TEXT_READS = 3
CC_BY_4 = "https://creativecommons.org/licenses/by/4.0/"
PMCID = re.compile(r"PMC[1-9][0-9]{0,15}")
PMID = re.compile(r"[1-9][0-9]{0,15}")
DOI = re.compile(r"10\.\d{4,9}/\S{1,220}", re.ASCII)
EXTERNAL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,119}")
ARTICLE_SOURCES = frozenset(
    {"AGR", "CBA", "CIT", "CTX", "ETH", "HIR", "MED", "NBK", "PAT", "PMC", "PPR"}
)
SECTION_ID = re.compile(r"[A-Za-z][A-Za-z0-9._-]{0,99}")

Access = Literal["metadata", "abstract", "full_text"]
Limitation = Literal[
    "abstract_link_only",
    "full_text_not_available",
    "full_text_not_read",
    "full_text_unavailable",
    "full_text_malformed",
    "full_text_rights_unverified",
    "full_text_no_passage",
]
SearchStatus = Literal[
    "completed", "empty", "partial", "unavailable", "rate_limited", "malformed"
]


class LiteratureRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str
    external_id: str
    title: str
    url: str
    pmid: str | None = None
    pmcid: str | None = None
    doi: str | None = None
    authors: str | None = None
    journal: str | None = None
    published: str | None = None
    version: str | None = None
    is_preprint: bool = False
    access_level: Access = "metadata"
    locators: list[str] = ["metadata"]
    limitations: list[Limitation] = []
    license: str | None = None
    reuse_allowed: bool = False
    excerpt: str | None = None
    excerpt_locator: str | None = None
    section_title: str | None = None


class LiteratureSourceView(LiteratureRecord):
    id: UUID


class SearchReceipt(BaseModel):
    query: str
    service: Literal["Europe PMC"] = "Europe PMC"
    parameters: dict[str, str] = SEARCH_PARAMETERS
    searched_at: datetime
    status: SearchStatus
    total_hits: int | None = None
    omitted_records: int = 0


class SearchResult(SearchReceipt):
    sources: list[LiteratureRecord] = []


class ResponseError(Exception):
    def __init__(
        self,
        status: Literal["unavailable", "rate_limited", "malformed"],
        *,
        retryable: bool = False,
        retry_after: datetime | None = None,
    ) -> None:
        self.status = status
        self.retryable = retryable
        self.retry_after = retry_after


class SearchError(Exception):
    def __init__(self, result: SearchResult, error: ResponseError) -> None:
        self.result = result
        self.retryable = error.retryable
        self.retry_after = error.retry_after


class PlainText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:  # noqa: ARG002
        if tag in ("p", "br", "div", "li"):
            self.parts.append(" ")


def cleaned(value: object, limit: int) -> str | None:
    if not isinstance(value, str):
        return None
    parser = PlainText()
    try:
        parser.feed(value[: limit * 4])
        parser.close()
    except AssertionError:
        return None
    result = " ".join("".join(parser.parts).split())
    return result[:limit] or None


def matching(value: object, pattern: re.Pattern[str]) -> str | None:
    return value if isinstance(value, str) and pattern.fullmatch(value) else None


def parse_record(value: object) -> tuple[LiteratureRecord, bool] | None:
    if not isinstance(value, dict):
        return None
    source = value.get("source")
    identifier = matching(value.get("id"), EXTERNAL_ID)
    title = cleaned(value.get("title"), 800)
    if (
        not isinstance(source, str)
        or source not in ARTICLE_SOURCES
        or not identifier
        or not title
    ):
        return None
    if source == "MED" and not PMID.fullmatch(identifier):
        return None

    pmcid = matching(value.get("pmcid"), PMCID)
    pmid = matching(value.get("pmid"), PMID)
    if source == "MED":
        if pmid is not None and pmid != identifier:
            return None
        pmid = identifier
    if source == "PMC":
        if not PMCID.fullmatch(identifier) or (
            pmcid is not None and pmcid != identifier
        ):
            return None
        pmcid = identifier

    has_abstract = cleaned(value.get("abstractText"), 4000) is not None
    limitations: list[Limitation] = []
    if has_abstract:
        limitations.append("abstract_link_only")
    can_read_full_text = pmcid is not None and value.get("isOpenAccess") == "Y"
    if not can_read_full_text:
        limitations.append("full_text_not_available")

    journal_info = value.get("journalInfo")
    journal = journal_info.get("journal") if isinstance(journal_info, dict) else None
    journal_title = (
        cleaned(journal.get("title"), 160) if isinstance(journal, dict) else None
    )
    return LiteratureRecord(
        source=source,
        external_id=identifier,
        title=title,
        url=f"https://europepmc.org/article/{source}/{quote(identifier, safe='')}",
        pmcid=pmcid,
        pmid=pmid,
        doi=matching(value.get("doi"), DOI),
        authors=cleaned(value.get("authorString"), 800),
        journal=journal_title or cleaned(value.get("journalTitle"), 160),
        published=cleaned(value.get("firstPublicationDate"), 32)
        or cleaned(value.get("pubYear"), 8),
        version=cleaned(value.get("versionNumber"), 40),
        is_preprint=source == "PPR",
        access_level="abstract" if has_abstract else "metadata",
        locators=["metadata", "abstract"] if has_abstract else ["metadata"],
        limitations=limitations,
    ), can_read_full_text


def retry_at(value: str | None) -> datetime | None:
    if value is None:
        return None
    try:
        if value.isascii() and value.isdigit() and len(value) <= 9:
            return get_datetime_utc() + timedelta(seconds=int(value))
        date = parsedate_to_datetime(value)
        return date if date.tzinfo is not None else None
    except ValueError, OverflowError:
        return None


async def fetch(
    client: httpx.AsyncClient, path: str, *, params: dict[str, str] | None = None
) -> bytes:
    try:
        async with (
            asyncio.timeout(8),
            client.stream("GET", path, params=params) as response,
        ):
            if response.status_code == 429:
                retry_after = retry_at(response.headers.get("Retry-After"))
                raise ResponseError(
                    "rate_limited",
                    retryable=retry_after is None,
                    retry_after=retry_after,
                )
            if response.status_code >= 500:
                raise ResponseError("unavailable", retryable=True)
            if response.status_code != 200:
                raise ResponseError("unavailable")
            if (
                response.headers.get("content-encoding", "identity").lower()
                != "identity"
            ):
                raise ResponseError("malformed")
            data = bytearray()
            async for chunk in response.aiter_bytes(chunk_size=32768):
                if len(data) + len(chunk) > MAX_RESPONSE_BYTES:
                    raise ResponseError("malformed")
                data.extend(chunk)
            return bytes(data)
    except (httpx.HTTPError, TimeoutError) as error:
        raise ResponseError("unavailable", retryable=True) from error


def search_page(data: bytes) -> tuple[int, list[object]]:
    try:
        payload = json.loads(data)
        count = payload["hitCount"]
        records = payload["resultList"]["result"]
        if (
            type(count) is not int
            or count < 0
            or not isinstance(records, list)
            or len(records) > count
        ):
            raise ValueError
        return count, records
    except (UnicodeError, ValueError, TypeError, KeyError, RecursionError) as error:
        raise ResponseError("malformed") from error


def license_url(value: str) -> str | None:
    if not re.fullmatch(
        r"https?://creativecommons\.org/licenses/[a-z-]+/[0-9]+\.[0-9]+/?",
        value,
    ):
        return None
    return f"https://creativecommons.org{urlsplit(value).path.rstrip('/')}/"


def article_license(metadata: ElementTree.Element) -> tuple[str | None, bool]:
    licenses = metadata.findall("./permissions/license")
    if not licenses:
        return None, False
    recognized: set[str] = set()
    for license_element in licenses:
        links = [
            raw
            for element in license_element.iter()
            for attribute, raw in element.attrib.items()
            if attribute.rsplit("}", 1)[-1] == "href"
        ]
        declared_urls = {url for link in links if (url := license_url(link))}
        if declared_urls:
            recognized.update(declared_urls)
        else:
            text = " ".join("".join(license_element.itertext()).casefold().split())
            if re.search(r"creativecommons\.org/licenses/by-[a-z-]+/", text):
                return None, False
            if "creative commons attribution 4.0 international license" in text:
                recognized.add(CC_BY_4)
            else:
                return None, False
    if len(recognized) != 1:
        return None, False
    license_identifier = recognized.pop()
    return license_identifier, license_identifier == CC_BY_4


def body_passage(body: ElementTree.Element) -> tuple[str, str, str] | None:
    # JATS sections without stable IDs use their document order in the stored snapshot.
    for position, section in enumerate(body.iter("sec"), start=1):
        title = section.findtext("title")
        if not title or not title.strip():
            continue
        identifier = matching(section.get("id"), SECTION_ID) or f"section-{position}"
        for paragraph in section.findall("p"):
            if any(
                child.tag
                in {"fig", "table-wrap", "permissions", "supplementary-material"}
                for child in paragraph.iter()
            ):
                continue
            passage = " ".join("".join(paragraph.itertext()).split())
            if 1 <= len(passage) <= 1100:
                return identifier, " ".join(title.split())[:160], passage
    # Some JATS documents omit sections and place paragraphs directly in <body>.
    for paragraph in body.findall("p"):
        if list(paragraph):
            continue
        passage = " ".join((paragraph.text or "").split())
        if 1 <= len(passage) <= 1100:
            return "body", "Body", passage
    return None


def inspect_full_text(data: bytes, record: LiteratureRecord) -> Limitation | None:
    try:
        # The external JATS doctype is ignored by ElementTree. Reject inline entities.
        xml = data.decode("utf-8-sig")
        if "<!ENTITY" in xml:
            return "full_text_malformed"
        article = ElementTree.fromstring(xml)
    except UnicodeError, ElementTree.ParseError:
        return "full_text_malformed"
    metadata = article.find("./front/article-meta")
    if article.tag != "article" or metadata is None:
        return "full_text_malformed"
    article_ids = {
        f"PMC{value}" if PMID.fullmatch(value) else value
        for element in metadata.findall("article-id")
        if element.get("pub-id-type") in {"pmc", "pmcid"}
        and (value := (element.text or "").strip())
    }
    if article_ids != {record.pmcid}:
        return "full_text_malformed"
    record.license, allows_reuse = article_license(metadata)
    if not allows_reuse:
        return "full_text_rights_unverified"

    body = article.find("body")
    passage = body_passage(body) if body is not None else None
    if passage is None:
        return "full_text_no_passage"
    identifier, record.section_title, record.excerpt = passage
    record.excerpt_locator = f"full_text:{identifier}"
    record.locators.append(record.excerpt_locator)
    record.access_level = "full_text"
    record.reuse_allowed = True
    return None


async def read_records(
    client: httpx.AsyncClient, count: int, records: list[object]
) -> tuple[list[LiteratureRecord], int, bool]:
    sources: list[LiteratureRecord] = []
    seen: set[tuple[str, str]] = set()
    omitted = 0
    partial = False
    remaining_reads = MAX_FULL_TEXT_READS
    for raw in records[: int(SEARCH_PARAMETERS["pageSize"])]:
        parsed = parse_record(raw)
        if parsed is None:
            omitted += 1
            continue
        record, can_read = parsed
        key = (record.source, record.external_id)
        if key in seen:
            omitted += 1
            continue
        seen.add(key)
        if can_read:
            limitation: Limitation | None = "full_text_not_read"
            if remaining_reads:
                remaining_reads -= 1
                await asyncio.sleep(1)
                try:
                    data = await fetch(client, f"{record.pmcid}/fullTextXML")
                    limitation = inspect_full_text(data, record)
                except ResponseError as error:
                    limitation = (
                        "full_text_malformed"
                        if error.status == "malformed"
                        else "full_text_unavailable"
                    )
                    if error.status == "rate_limited":
                        remaining_reads = 0
                partial |= limitation in {
                    "full_text_malformed",
                    "full_text_unavailable",
                }
            if limitation is not None:
                record.limitations.append(limitation)
        sources.append(record)
    return sources, omitted, partial or omitted > 0 or (count > 0 and not sources)


async def search(query: str) -> SearchResult:
    started = get_datetime_utc()
    try:
        async with httpx.AsyncClient(
            base_url=str(settings.EUROPE_PMC_BASE_URL).rstrip("/") + "/",
            follow_redirects=False,
            headers={"Accept-Encoding": "identity"},
        ) as client:
            count, records = search_page(
                await fetch(
                    client, "search", params={"query": query, **SEARCH_PARAMETERS}
                )
            )
            sources, omitted, partial = await read_records(client, count, records)
    except ResponseError as error:
        raise SearchError(
            SearchResult(query=query, searched_at=started, status=error.status),
            error,
        ) from error
    status: SearchStatus = "completed"
    if partial:
        status = "partial"
    elif count == 0:
        status = "empty"
    return SearchResult(
        query=query,
        searched_at=started,
        status=status,
        total_hits=count,
        omitted_records=omitted,
        sources=sources,
    )
