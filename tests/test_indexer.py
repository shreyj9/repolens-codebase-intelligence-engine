from pathlib import Path

from app.db import SessionLocal
from app.indexer.service import RepositoryIndexer
from app.models import Repository


def test_incremental_indexing(tmp_path: Path) -> None:
    repository_root = tmp_path / "repo"
    repository_root.mkdir()
    source = repository_root / "service.py"
    source.write_text("def run():\n    return 1\n", encoding="utf-8")

    db = SessionLocal()
    try:
        repository = Repository(name="incremental", storage_path=str(repository_root))
        db.add(repository)
        db.commit()
        db.refresh(repository)

        indexer = RepositoryIndexer()
        first = indexer.index(db, repository)
        second = indexer.index(db, repository)
        source.write_text("def run():\n    return 2\n", encoding="utf-8")
        third = indexer.index(db, repository)

        assert first.files_created == 1
        assert second.files_unchanged == 1
        assert third.files_updated == 1
    finally:
        db.close()
