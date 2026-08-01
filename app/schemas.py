from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class RepositoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    status: str
    parser_backend: str | None
    file_count: int
    symbol_count: int
    last_error: str | None
    created_at: datetime
    indexed_at: datetime | None


class IndexResult(BaseModel):
    repository_id: int
    status: str
    parser_backend: str
    files_seen: int
    files_created: int
    files_updated: int
    files_unchanged: int
    files_deleted: int
    symbols: int
    dependencies: int
    endpoints: int
    calls: int


class SearchResult(BaseModel):
    type: str
    path: str
    score: float
    name: str | None = None
    kind: str | None = None
    signature: str | None = None
    line: int | None = None
    snippet: str | None = None


class SearchResponse(BaseModel):
    query: str
    results: list[SearchResult]


class ImpactResponse(BaseModel):
    path: str
    directly_affected: list[str]
    transitively_affected: list[str]
    related_tests: list[str]


class CycleResponse(BaseModel):
    cycles: list[list[str]]


class EndpointRead(BaseModel):
    method: str
    route: str
    handler: str | None
    framework: str
    path: str
    line: int


class TestResponse(BaseModel):
    path: str = Field(description="Source path used to discover related tests")
    tests: list[str]
