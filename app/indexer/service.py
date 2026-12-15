from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.cache import cache
from app.indexer.extractor import CodeExtractor, ExtractedImport, ExtractionResult
from app.indexer.languages import IGNORED_DIRECTORIES, is_test_path, language_for_path
from app.indexer.resolver import resolve_import
from app.models import (
    CallReference,
    DependencyEdge,
    Endpoint,
    ImportSnapshot,
    Repository,
    SourceFile,
    Symbol,
)
from app.schemas import IndexResult


class RepositoryIndexer:
    def __init__(self, extractor: CodeExtractor | None = None) -> None:
        self.extractor = extractor or CodeExtractor()

    def index(self, db: Session, repository: Repository) -> IndexResult:
        repository.status = "indexing"
        repository.last_error = None
        db.commit()

        try:
            result = self._index(db, repository)
            repository.status = "ready"
            repository.parser_backend = result.parser_backend
            repository.indexed_at = datetime.now(UTC)
            repository.file_count = result.files_seen
            repository.symbol_count = result.symbols
            db.commit()
            cache.delete_pattern(f"repo:{repository.id}:*")
            return result
        except Exception as exc:
            db.rollback()
            repository.status = "failed"
            repository.last_error = str(exc)[:4000]
            db.commit()
            raise

    def _index(self, db: Session, repository: Repository) -> IndexResult:
        root = Path(repository.storage_path)
        disk_files = self._discover_files(root)
        existing = {
            item.path: item
            for item in db.scalars(
                select(SourceFile).where(SourceFile.repository_id == repository.id)
            ).all()
        }
        known_paths = set(disk_files)

        created = updated = unchanged = 0
        used_tree_sitter = repository.parser_backend == "tree-sitter"
        extractions: dict[str, ExtractionResult] = {}

        for relative_path, absolute_path in disk_files.items():
            content = absolute_path.read_text(encoding="utf-8", errors="replace")
            digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
            language = language_for_path(absolute_path) or "text"
            source_file = existing.get(relative_path)

            if source_file and source_file.content_hash == digest:
                unchanged += 1
                continue

            extraction = self.extractor.extract(absolute_path, content, language)
            used_tree_sitter = used_tree_sitter or extraction.parser_backend == "tree-sitter"
            extractions[relative_path] = extraction

            if source_file is None:
                source_file = SourceFile(
                    repository_id=repository.id,
                    path=relative_path,
                    language=language,
                    content_hash=digest,
                    content=content,
                    is_test=is_test_path(relative_path),
                )
                db.add(source_file)
                db.flush()
                created += 1
            else:
                source_file.language = language
                source_file.content_hash = digest
                source_file.content = content
                source_file.is_test = is_test_path(relative_path)
                source_file.indexed_at = datetime.now(UTC)
                db.execute(delete(Symbol).where(Symbol.source_file_id == source_file.id))
                db.execute(delete(Endpoint).where(Endpoint.source_file_id == source_file.id))
                db.execute(
                    delete(CallReference).where(CallReference.source_file_id == source_file.id)
                )
                db.flush()
                updated += 1

            self._persist_file_extraction(db, repository.id, source_file, extraction)

        deleted_paths = sorted(set(existing) - known_paths)
        for relative_path in deleted_paths:
            db.execute(
                delete(ImportSnapshot).where(
                    ImportSnapshot.source_file_id == existing[relative_path].id
                )
            )
            db.delete(existing[relative_path])

        # Rebuild dependency edges so resolution remains correct after additions/deletions.
        db.execute(delete(DependencyEdge).where(DependencyEdge.repository_id == repository.id))
        db.flush()
        all_source_files = {
            item.path: item
            for item in db.scalars(
                select(SourceFile).where(SourceFile.repository_id == repository.id)
            ).all()
        }
        seen_edges: set[tuple[str, str]] = set()
        for path, source_file in all_source_files.items():
            extraction = extractions.get(path)
            snapshot = db.get(ImportSnapshot, source_file.id)

            # Reuse imports when the file content has not changed.
            if (
                extraction is None
                and snapshot is not None
                and snapshot.content_hash == source_file.content_hash
            ):
                imports = [
                    ExtractedImport(**item)
                    for item in json.loads(snapshot.imports_json)
                ]
            else:
                # Parse changed files or backfill older repositories.
                if extraction is None:
                    extraction = self.extractor.extract(
                        root / path, source_file.content, source_file.language
                    )

                imports = extraction.imports
                db.merge(
                    ImportSnapshot(
                        source_file_id=source_file.id,
                        content_hash=source_file.content_hash,
                        imports_json=json.dumps(
                            [asdict(item) for item in imports]
                        ),
                    )
                )

            for imported in imports:
                resolved = resolve_import(path, imported.target, known_paths)
                edge_key = (path, resolved)
                if edge_key in seen_edges:
                    continue
                seen_edges.add(edge_key)
                db.add(
                    DependencyEdge(
                        repository_id=repository.id,
                        source_path=path,
                        target_path=resolved,
                        raw_target=imported.target,
                        line=imported.line,
                    )
                )

        db.commit()
        symbol_count = (
            db.scalar(
                select(Symbol)
                .where(Symbol.repository_id == repository.id)
                .with_only_columns(__import__("sqlalchemy").func.count(Symbol.id))
            )
            or 0
        )
        dependency_count = (
            db.scalar(
                select(DependencyEdge)
                .where(DependencyEdge.repository_id == repository.id)
                .with_only_columns(__import__("sqlalchemy").func.count(DependencyEdge.id))
            )
            or 0
        )
        endpoint_count = (
            db.scalar(
                select(Endpoint)
                .where(Endpoint.repository_id == repository.id)
                .with_only_columns(__import__("sqlalchemy").func.count(Endpoint.id))
            )
            or 0
        )
        call_count = (
            db.scalar(
                select(CallReference)
                .where(CallReference.repository_id == repository.id)
                .with_only_columns(__import__("sqlalchemy").func.count(CallReference.id))
            )
            or 0
        )

        return IndexResult(
            repository_id=repository.id,
            status="ready",
            parser_backend="tree-sitter" if used_tree_sitter else "fallback",
            files_seen=len(disk_files),
            files_created=created,
            files_updated=updated,
            files_unchanged=unchanged,
            files_deleted=len(deleted_paths),
            symbols=int(symbol_count),
            dependencies=int(dependency_count),
            endpoints=int(endpoint_count),
            calls=int(call_count),
        )

    @staticmethod
    def _discover_files(root: Path) -> dict[str, Path]:
        discovered: dict[str, Path] = {}
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            relative = path.relative_to(root)
            if any(part in IGNORED_DIRECTORIES for part in relative.parts):
                continue
            if path.stat().st_size > 1_000_000:
                continue
            if language_for_path(path) is None:
                continue
            discovered[relative.as_posix()] = path
        return discovered

    @staticmethod
    def _persist_file_extraction(
        db: Session, repository_id: int, source_file: SourceFile, extraction: ExtractionResult
    ) -> None:
        for symbol in extraction.symbols:
            db.add(
                Symbol(
                    repository_id=repository_id,
                    source_file_id=source_file.id,
                    **asdict(symbol),
                )
            )
        for endpoint in extraction.endpoints:
            db.add(
                Endpoint(
                    repository_id=repository_id,
                    source_file_id=source_file.id,
                    **asdict(endpoint),
                )
            )
        for call in extraction.calls:
            db.add(
                CallReference(
                    repository_id=repository_id,
                    source_file_id=source_file.id,
                    **asdict(call),
                )
            )
