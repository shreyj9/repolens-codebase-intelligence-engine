from __future__ import annotations

from collections import defaultdict, deque
from pathlib import PurePosixPath

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DependencyEdge, SourceFile


class GraphService:
    def _edges(self, db: Session, repository_id: int) -> list[DependencyEdge]:
        return db.scalars(
            select(DependencyEdge).where(DependencyEdge.repository_id == repository_id)
        ).all()

    def impact(self, db: Session, repository_id: int, path: str) -> dict:
        files = {
            item.path: item
            for item in db.scalars(
                select(SourceFile).where(SourceFile.repository_id == repository_id)
            ).all()
        }
        if path not in files:
            raise KeyError(path)

        reverse: dict[str, set[str]] = defaultdict(set)
        for edge in self._edges(db, repository_id):
            if edge.target_path in files:
                reverse[edge.target_path].add(edge.source_path)

        direct = sorted(reverse.get(path, set()))
        visited = {path}
        queue = deque(direct)
        transitive: list[str] = []
        while queue:
            current = queue.popleft()
            if current in visited:
                continue
            visited.add(current)
            transitive.append(current)
            queue.extend(sorted(reverse.get(current, set())))

        related_tests = self.related_tests(db, repository_id, path, affected=set(transitive))
        return {
            "path": path,
            "directly_affected": direct,
            "transitively_affected": transitive,
            "related_tests": related_tests,
        }

    def cycles(self, db: Session, repository_id: int) -> list[list[str]]:
        files = set(
            db.scalars(
                select(SourceFile.path).where(SourceFile.repository_id == repository_id)
            ).all()
        )
        graph: dict[str, set[str]] = defaultdict(set)
        for edge in self._edges(db, repository_id):
            if edge.source_path in files and edge.target_path in files:
                graph[edge.source_path].add(edge.target_path)

        index = 0
        stack: list[str] = []
        on_stack: set[str] = set()
        indices: dict[str, int] = {}
        low_links: dict[str, int] = {}
        components: list[list[str]] = []

        def strong_connect(node: str) -> None:
            nonlocal index
            indices[node] = index
            low_links[node] = index
            index += 1
            stack.append(node)
            on_stack.add(node)

            for neighbor in sorted(graph.get(node, set())):
                if neighbor not in indices:
                    strong_connect(neighbor)
                    low_links[node] = min(low_links[node], low_links[neighbor])
                elif neighbor in on_stack:
                    low_links[node] = min(low_links[node], indices[neighbor])

            if low_links[node] == indices[node]:
                component: list[str] = []
                while True:
                    neighbor = stack.pop()
                    on_stack.remove(neighbor)
                    component.append(neighbor)
                    if neighbor == node:
                        break
                if len(component) > 1 or node in graph.get(node, set()):
                    components.append(sorted(component))

        for node in sorted(files):
            if node not in indices:
                strong_connect(node)
        return sorted(components)

    def related_tests(
        self,
        db: Session,
        repository_id: int,
        path: str,
        affected: set[str] | None = None,
    ) -> list[str]:
        source_files = db.scalars(
            select(SourceFile).where(SourceFile.repository_id == repository_id)
        ).all()
        tests = [item.path for item in source_files if item.is_test]
        affected = affected or set()
        source_stem = PurePosixPath(path).stem.lower().replace("test_", "").replace("_test", "")

        reverse_targets = {path, *affected}
        linked_tests = {
            edge.source_path
            for edge in self._edges(db, repository_id)
            if edge.target_path in reverse_targets and edge.source_path in tests
        }
        named_tests = {
            test
            for test in tests
            if source_stem and source_stem in PurePosixPath(test).stem.lower()
        }
        return sorted(linked_tests | named_tests)
