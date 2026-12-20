from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from urllib.error import URLError
from uuid import uuid4
from zipfile import BadZipFile

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.cache import cache
from app.core.config import get_settings
from app.db import get_db
from app.indexer.archive import UnsafeArchiveError, collapse_single_root, safe_extract_zip
from app.indexer.service import RepositoryIndexer
from app.models import DependencyEdge, Endpoint, Repository, SourceFile
from app.schemas import (
    CycleResponse,
    EndpointRead,
    ImpactResponse,
    IndexResult,
    RepositoryRead,
    SearchResponse,
    TestResponse,
)
from app.services.ai_review import generate_review
from app.services.changes import analyze_changes
from app.services.github import (
    download_repository,
    fetch_changed_files,
    fetch_pull_request_metadata,
)
from app.services.graph import GraphService
from app.services.search import SearchService
from app.services.test_selection import select_tests

router = APIRouter(prefix="/api/v1")
indexer = RepositoryIndexer()
search_service = SearchService()
graph_service = GraphService()


def get_repository_or_404(db: Session, repository_id: int) -> Repository:
    repository = db.get(Repository, repository_id)
    if repository is None:
        raise HTTPException(status_code=404, detail="Repository not found")
    return repository


@router.post("/repositories", response_model=RepositoryRead, status_code=status.HTTP_201_CREATED)
def upload_repository(
    name: str = Form(min_length=1, max_length=200),
    archive: UploadFile = File(),
    db: Session = Depends(get_db),
) -> Repository:
    settings = get_settings()
    if not archive.filename or not archive.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="A .zip archive is required")

    repository_directory = settings.repository_storage_root / uuid4().hex
    repository_directory.mkdir(parents=True, exist_ok=False)
    temporary_path: Path | None = None

    try:
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as temporary:
            temporary_path = Path(temporary.name)
            bytes_written = 0
            while chunk := archive.file.read(1024 * 1024):
                bytes_written += len(chunk)
                if bytes_written > settings.max_upload_mb * 1024 * 1024:
                    raise HTTPException(status_code=413, detail="Archive exceeds upload limit")
                temporary.write(chunk)
        safe_extract_zip(temporary_path, repository_directory)
        collapse_single_root(repository_directory)
    except UnsafeArchiveError as exc:
        shutil.rmtree(repository_directory, ignore_errors=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        shutil.rmtree(repository_directory, ignore_errors=True)
        raise
    finally:
        if temporary_path:
            temporary_path.unlink(missing_ok=True)

    repository = Repository(name=name, storage_path=str(repository_directory), status="uploaded")
    db.add(repository)
    db.commit()
    db.refresh(repository)
    return repository


@router.get("/repositories/{repository_id}", response_model=RepositoryRead)
def get_repository(repository_id: int, db: Session = Depends(get_db)) -> Repository:
    return get_repository_or_404(db, repository_id)


@router.post("/repositories/{repository_id}/index", response_model=IndexResult)
def index_repository(repository_id: int, db: Session = Depends(get_db)) -> IndexResult:
    repository = get_repository_or_404(db, repository_id)
    return indexer.index(db, repository)


@router.get("/repositories/{repository_id}/search", response_model=SearchResponse)
def search_repository(
    repository_id: int,
    q: str = Query(min_length=1, max_length=200),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict:
    get_repository_or_404(db, repository_id)
    key = f"repo:{repository_id}:search:{q}:{limit}"
    if cached := cache.get_json(key):
        return cached
    response = {"query": q, "results": search_service.search(db, repository_id, q, limit)}
    cache.set_json(key, response)
    return response


@router.get("/repositories/{repository_id}/impact", response_model=ImpactResponse)
def repository_impact(
    repository_id: int,
    path: str = Query(min_length=1),
    db: Session = Depends(get_db),
) -> dict:
    get_repository_or_404(db, repository_id)
    key = f"repo:{repository_id}:impact:{path}"
    if cached := cache.get_json(key):
        return cached
    try:
        response = graph_service.impact(db, repository_id, path)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Source path not found") from exc
    cache.set_json(key, response)
    return response


@router.get("/repositories/{repository_id}/cycles", response_model=CycleResponse)
def repository_cycles(repository_id: int, db: Session = Depends(get_db)) -> dict:
    get_repository_or_404(db, repository_id)
    key = f"repo:{repository_id}:cycles"
    if cached := cache.get_json(key):
        return cached
    response = {"cycles": graph_service.cycles(db, repository_id)}
    cache.set_json(key, response)
    return response


@router.get("/repositories/{repository_id}/endpoints", response_model=list[EndpointRead])
def repository_endpoints(repository_id: int, db: Session = Depends(get_db)) -> list[dict]:
    get_repository_or_404(db, repository_id)
    rows = db.execute(
        select(Endpoint, SourceFile.path)
        .join(SourceFile, Endpoint.source_file_id == SourceFile.id)
        .where(Endpoint.repository_id == repository_id)
        .order_by(Endpoint.route, Endpoint.method)
    ).all()
    return [
        {
            "method": endpoint.method,
            "route": endpoint.route,
            "handler": endpoint.handler,
            "framework": endpoint.framework,
            "path": path,
            "line": endpoint.line,
        }
        for endpoint, path in rows
    ]


@router.get("/repositories/{repository_id}/tests", response_model=TestResponse)
def repository_tests(
    repository_id: int,
    path: str = Query(min_length=1),
    db: Session = Depends(get_db),
) -> dict:
    get_repository_or_404(db, repository_id)
    return {"path": path, "tests": graph_service.related_tests(db, repository_id, path)}


class ChangeRequest(BaseModel):
    changed_files: list[str] = Field(min_length=1, max_length=300)


@router.post("/repositories/{repository_id}/changes")
def repository_changes(
    repository_id: int,
    request: ChangeRequest,
    db: Session = Depends(get_db),
) -> dict:
    repository = get_repository_or_404(db, repository_id)

    if repository.status != "ready":
        raise HTTPException(
            status_code=409,
            detail="Repository must be indexed first",
        )

    files = db.scalars(
        select(SourceFile).where(
            SourceFile.repository_id == repository_id
        )
    ).all()

    edges = db.scalars(
        select(DependencyEdge).where(
            DependencyEdge.repository_id == repository_id
        )
    ).all()

    result = analyze_changes(
        request.changed_files,
        [file.path for file in files],
        [(edge.source_path, edge.target_path) for edge in edges],
    )

    impacted = set(result["affected_files"])
    impacted.update(result["changed_files"])

    result["recommended_tests"] = sorted(
        file.path
        for file in files
        if file.is_test and file.path in impacted
    )

    result.update(
        select_tests(
            result["changed_files"],
            result["recommended_tests"],
        )
    )

    return result


class PullRequestAnalysisRequest(BaseModel):
    pull_request_url: str = Field(max_length=500)
    include_ai: bool = False


@router.post("/repositories/{repository_id}/pull-request")
def analyze_pull_request(
    repository_id: int,
    request: PullRequestAnalysisRequest,
    db: Session = Depends(get_db),
) -> dict:
    repository = get_repository_or_404(db, repository_id)

    if repository.status != "ready":
        raise HTTPException(
            status_code=409,
            detail="Repository must be indexed first",
        )

    try:
        changed = fetch_changed_files(request.pull_request_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (URLError, TimeoutError) as exc:
        raise HTTPException(
            status_code=502,
            detail="Unable to retrieve GitHub pull request",
        ) from exc

    if not changed:
        raise HTTPException(
            status_code=400,
            detail="No changed files found",
        )

    result = repository_changes(
        repository_id,
        ChangeRequest(changed_files=changed),
        db,
    )

    result["pull_request_url"] = request.pull_request_url
    result["analysis_warning"] = (
        "Results depend on the indexed repository matching "
        "the pull request's repository and relevant revision. "
        "Recommendations are not guaranteed to detect all regressions."
    )

    return result


@router.post("/analyze-pull-request")
def analyze_github_pull_request(
    request: PullRequestAnalysisRequest,
    db: Session = Depends(get_db),
) -> dict:
    try:
        metadata = fetch_pull_request_metadata(
            request.pull_request_url
        )

        changed = fetch_changed_files(
            request.pull_request_url
        )

        latest = fetch_pull_request_metadata(
            request.pull_request_url
        )

        if (
            latest["head_sha"] != metadata["head_sha"]
            or latest["base_sha"] != metadata["base_sha"]
        ):
            raise ValueError("Pull request changed; retry analysis")

        archive = download_repository(
            metadata["owner"],
            metadata["repository"],
            metadata["base_sha"],
        )

        if not changed:
            raise ValueError("No changed files found")

    except (ValueError, BadZipFile) as exc:
        raise HTTPException(
            status_code=400, detail=str(exc)
        ) from exc

    except (URLError, TimeoutError) as exc:
        raise HTTPException(
            status_code=502,
            detail="GitHub request failed",
        ) from exc

    with archive:
        repository = upload_repository(
            name=metadata["repository"],
            archive=UploadFile(
                file=archive,
                filename="repository.zip",
            ),
            db=db,
        )

    index_result = indexer.index(db, repository)

    result = repository_changes(
        repository.id,
        ChangeRequest(changed_files=changed),
        db,
    )

    result["repository_id"] = repository.id
    result["pull_request"] = metadata
    result["index_summary"] = index_result.model_dump()
    result["analysis_warning"] = (
        "Analysis uses the reported PR base commit. "
        "New files and changed dependencies may be missed. "
        "Test recommendations are advisory."
    )

    if request.include_ai:
        result["ai_review"] = generate_review(result)

    return result
