from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import DependencyEdge, Repository, SourceFile
from app.services.graph import GraphService


def add_file(db: Session, repository_id: int, path: str, is_test: bool = False) -> None:
    db.add(
        SourceFile(
            repository_id=repository_id,
            path=path,
            language="python",
            content_hash=path,
            content="",
            is_test=is_test,
        )
    )


def test_impact_and_cycles() -> None:
    db = SessionLocal()
    try:
        repository = Repository(name="graph", storage_path="/tmp/graph")
        db.add(repository)
        db.flush()
        for path, is_test in [
            ("core.py", False),
            ("service.py", False),
            ("api.py", False),
            ("tests/test_service.py", True),
            ("cycle_a.py", False),
            ("cycle_b.py", False),
        ]:
            add_file(db, repository.id, path, is_test)
        edges = [
            ("service.py", "core.py"),
            ("api.py", "service.py"),
            ("tests/test_service.py", "service.py"),
            ("cycle_a.py", "cycle_b.py"),
            ("cycle_b.py", "cycle_a.py"),
        ]
        for source, target in edges:
            db.add(
                DependencyEdge(
                    repository_id=repository.id,
                    source_path=source,
                    target_path=target,
                    raw_target=target,
                    line=1,
                )
            )
        db.commit()

        service = GraphService()
        impact = service.impact(db, repository.id, "core.py")
        assert impact["directly_affected"] == ["service.py"]
        assert "api.py" in impact["transitively_affected"]
        assert "tests/test_service.py" in impact["related_tests"]
        assert ["cycle_a.py", "cycle_b.py"] in service.cycles(db, repository.id)
    finally:
        db.close()
