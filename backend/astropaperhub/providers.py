"""Interchangeable public-metadata search; credentials never enter query strings."""
from enum import StrEnum
from typing import Annotated

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Provider(StrEnum):
    ADS = "ads"
    OPENALEX = "openalex"
    SEMANTIC_SCHOLAR = "semantic_scholar"


class ProviderSettings(BaseSettings):
    # Deliberately independent of database settings and its local .env file.
    model_config = SettingsConfigDict(hide_input_in_errors=True)
    metadata_provider: Provider = Field(default=Provider.ADS, validation_alias="APH_METADATA_PROVIDER")
    ads_api_key: SecretStr | None = Field(default=None, repr=False)
    openalex_api_key: SecretStr | None = Field(default=None, repr=False)
    semantic_scholar_api_key: SecretStr | None = Field(default=None, repr=False)

    @field_validator("ads_api_key", "openalex_api_key", "semantic_scholar_api_key", mode="before")
    @classmethod
    def empty_is_missing(cls, value):
        return None if value == "" else value

    @field_validator("ads_api_key", "openalex_api_key", "semantic_scholar_api_key")
    @classmethod
    def valid_header_value(cls, value: SecretStr | None):
        if value is not None:
            raw = value.get_secret_value()
            if not raw or not all(33 <= ord(char) <= 126 for char in raw):
                raise ValueError("API key must contain printable ASCII without whitespace")
        return value

    def key_for(self, provider: Provider) -> SecretStr:
        key = getattr(self, f"{provider.value}_api_key")
        if key is None:
            raise ValueError(f"Missing GitHub Secret / runtime environment: {provider.value.upper()}_API_KEY")
        return key


class SearchRequest(BaseModel):
    query: Annotated[str, Field(min_length=1, max_length=200)]
    limit: Annotated[int, Field(ge=1, le=20)] = 5

    @field_validator("query")
    @classmethod
    def nonblank_query(cls, value: str):
        if not value.strip():
            raise ValueError("Query must not be blank")
        return value.strip()


class PaperSummary(BaseModel):
    external_id: str
    title: str | None
    year: int | None
    source_url: str


class SearchResult(BaseModel):
    provider: Provider
    papers: list[PaperSummary]


# These are boundary contracts for the subset of metadata requested, not DB entities.
class _SourceRecord(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)


class _AdsPaper(_SourceRecord):
    bibcode: str
    title: list[str] = Field(min_length=1)
    year: int | None = None


class _AdsResponse(_SourceRecord):
    docs: list[_AdsPaper]


class _AdsEnvelope(_SourceRecord):
    response: _AdsResponse


class _OpenAlexPaper(_SourceRecord):
    id: str
    display_name: str | None
    publication_year: int | None


class _OpenAlexEnvelope(_SourceRecord):
    results: list[_OpenAlexPaper]


class _SemanticPaper(_SourceRecord):
    paperId: str
    title: str | None
    year: int | None
    url: str


class _SemanticEnvelope(_SourceRecord):
    data: list[_SemanticPaper]


class ProviderError(RuntimeError):
    """Safe operational error: provider/status/type only, no body or headers."""


_ENDPOINTS = {
    Provider.ADS: "https://api.adsabs.harvard.edu/v1/search/query",
    Provider.OPENALEX: "https://api.openalex.org/works",
    Provider.SEMANTIC_SCHOLAR: "https://api.semanticscholar.org/graph/v1/paper/search",
}


def search(
    request: SearchRequest,
    settings: ProviderSettings,
    *,
    transport: httpx.BaseTransport | None = None,
) -> SearchResult:
    provider = settings.metadata_provider
    key = settings.key_for(provider).get_secret_value()
    if provider == Provider.ADS:
        headers = {"Authorization": f"Bearer {key}"}
        params = {"q": request.query, "rows": request.limit, "fl": "bibcode,title,year"}
    elif provider == Provider.OPENALEX:
        headers = {"Authorization": f"Bearer {key}"}
        params = {"search": request.query, "per-page": request.limit,
                  "select": "id,display_name,publication_year"}
    else:
        headers = {"x-api-key": key}
        params = {"query": request.query, "limit": request.limit, "fields": "title,year,url"}

    # Fixed HTTPS endpoints, certificate verification on, no credential-bearing redirects.
    try:
        with httpx.Client(timeout=30, follow_redirects=False, transport=transport) as client:
            response = client.get(_ENDPOINTS[provider], params=params, headers=headers)
    except httpx.RequestError as exc:
        raise ProviderError(f"{provider}: transport failure ({type(exc).__name__})") from None
    if not response.is_success:
        raise ProviderError(f"{provider}: HTTP {response.status_code}")

    try:
        payload = response.json()
        if provider == Provider.ADS:
            records = _AdsEnvelope.model_validate(payload).response.docs
            papers = [PaperSummary(external_id=p.bibcode, title=p.title[0], year=p.year,
                                   source_url=f"https://ui.adsabs.harvard.edu/abs/{p.bibcode}")
                      for p in records]
        elif provider == Provider.OPENALEX:
            records = _OpenAlexEnvelope.model_validate(payload).results
            papers = [PaperSummary(external_id=p.id, title=p.display_name,
                                   year=p.publication_year, source_url=p.id) for p in records]
        else:
            records = _SemanticEnvelope.model_validate(payload).data
            papers = [PaperSummary(external_id=p.paperId, title=p.title,
                                   year=p.year, source_url=p.url) for p in records]
    except (ValidationError, ValueError) as exc:
        # Never render upstream bodies: an error payload can reflect authentication data.
        raise ProviderError(f"{provider}: invalid response ({type(exc).__name__})") from None
    return SearchResult(provider=provider, papers=papers)
