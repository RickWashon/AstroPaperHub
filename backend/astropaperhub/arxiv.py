import re
from datetime import datetime, timezone
from typing import Annotated, Literal

import httpx
from defusedxml.ElementTree import fromstring
from pydantic import AwareDatetime, BaseModel, Field, field_validator

Category = Literal["astro-ph.GA", "astro-ph.CO"]
Nonempty = Annotated[str, Field(min_length=1)]
ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV = "{http://arxiv.org/schemas/atom}"
ENDPOINT = "https://export.arxiv.org/api/query"


class ImportRequest(BaseModel):
    category: Category = "astro-ph.GA"
    limit: int = Field(default=5, ge=1, le=50)


class ArxivPaper(BaseModel):
    external_id: str = Field(pattern=r"^(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})$")
    version: int = Field(gt=0)
    title: Nonempty
    abstract: Nonempty
    authors: list[Nonempty] = Field(min_length=1)
    categories: list[Nonempty] = Field(min_length=1)
    primary_category: Nonempty
    doi: str | None
    published_at: AwareDatetime
    updated_at: AwareDatetime
    fetched_at: AwareDatetime
    source_url: str

    @field_validator("title", "abstract", mode="before")
    @classmethod
    def normalize_whitespace(cls, value: str) -> str:
        return " ".join(value.split())


def parse_feed(content: bytes) -> list[ArxivPaper]:
    root = fromstring(content)
    if root.tag != f"{ATOM}feed":
        raise ValueError("arXiv response is not an Atom feed")
    papers = []
    fetched_at = datetime.now(timezone.utc)
    for entry in root.findall(f"{ATOM}entry"):
        identifier = entry.findtext(f"{ATOM}id", "")
        match = re.fullmatch(r"https?://arxiv.org/abs/(.+)v([1-9]\d*)", identifier)
        if not match:
            raise ValueError(f"Invalid arXiv version identifier: {identifier}")
        primary = entry.find(f"{ARXIV}primary_category")
        papers.append(ArxivPaper(
            external_id=match[1], version=int(match[2]),
            title=entry.findtext(f"{ATOM}title", ""),
            abstract=entry.findtext(f"{ATOM}summary", ""),
            authors=[a.findtext(f"{ATOM}name", "") for a in entry.findall(f"{ATOM}author")],
            categories=[c.attrib["term"] for c in entry.findall(f"{ATOM}category")],
            primary_category=primary.attrib["term"] if primary is not None else "",
            doi=entry.findtext(f"{ARXIV}doi"),
            published_at=entry.findtext(f"{ATOM}published"),
            updated_at=entry.findtext(f"{ATOM}updated"),
            fetched_at=fetched_at,
            source_url=f"https://arxiv.org/abs/{match[1]}v{match[2]}",
        ))
    return papers


def fetch_papers(request: ImportRequest, *, endpoint: str = ENDPOINT) -> list[ArxivPaper]:
    # One bounded request per CLI invocation; batch scheduling is a later task.
    with httpx.Client(timeout=30, headers={"User-Agent": "AstroPaperHub/0.1 (https://github.com/RickWashon/AstroPaperHub)"}) as client:
        response = client.get(endpoint, params={
            "search_query": f"cat:{request.category}", "start": 0,
            "max_results": request.limit, "sortBy": "submittedDate", "sortOrder": "descending",
        })
        response.raise_for_status()
        return parse_feed(response.content)
