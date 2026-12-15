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


def test_unchanged_files_skip_parsing(tmp_path, monkeypatch):
    root = tmp_path / "incremental_repo"
    root.mkdir()

    (root / "utils.py").write_text("def helper():\n    return 1\n")
    (root / "main.py").write_text("import utils\nimport utils\n")

    db = SessionLocal()
    try:
        repository = Repository(
            name="optimization-test",
            storage_path=str(root),
        )
        db.add(repository)
        db.commit()

        indexer = RepositoryIndexer()
        first = indexer.index(db, repository)

        assert first.files_created == 2
        assert first.dependencies == 1

        original_extract = indexer.extractor.extract
        parsed_files = []

        def track_extract(path, content, language):
            parsed_files.append(path.name)
            return original_extract(path, content, language)

        monkeypatch.setattr(
            indexer.extractor, "extract", track_extract
        )

        second = indexer.index(db, repository)

        assert second.files_unchanged == 2
        assert second.dependencies == 1
        assert parsed_files == []

        (root / "utils.py").write_text(
            "def helper():\n    return 2\n"
        )

        third = indexer.index(db, repository)

        assert third.files_updated == 1
        assert third.files_unchanged == 1
        assert third.dependencies == 1
        assert parsed_files == ["utils.py"]

    finally:
        db.close()
