from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import SourceFile, Symbol


TOKEN_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def tokenize(text: str) -> list[str]:
    expanded = text.replace("_", " ")
    expanded = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", expanded)
    return [token.lower() for token in TOKEN_PATTERN.findall(expanded)]


@dataclass(slots=True)
class Document:
    doc_type: str
    path: str
    text: str
    name: str | None = None
    kind: str | None = None
    signature: str | None = None
    line: int | None = None
    snippet: str | None = None


class BM25:
    def __init__(self, documents: list[list[str]], k1: float = 1.5, b: float = 0.75) -> None:
        self.documents = documents
        self.k1 = k1
        self.b = b
        self.lengths = [len(document) for document in documents]
        self.average_length = sum(self.lengths) / len(self.lengths) if self.lengths else 0.0
        self.frequencies = [Counter(document) for document in documents]
        self.document_frequencies: Counter[str] = Counter()
        for document in documents:
            self.document_frequencies.update(set(document))

    def score(self, query_tokens: list[str], index: int) -> float:
        if not self.documents:
            return 0.0
        frequency = self.frequencies[index]
        length = self.lengths[index]
        score = 0.0
        for token in query_tokens:
            term_frequency = frequency[token]
            if term_frequency == 0:
                continue
            document_frequency = self.document_frequencies[token]
            inverse_document_frequency = math.log(
                1 + (len(self.documents) - document_frequency + 0.5) / (document_frequency + 0.5)
            )
            denominator = term_frequency + self.k1 * (
                1 - self.b + self.b * length / max(self.average_length, 1.0)
            )
            score += inverse_document_frequency * (term_frequency * (self.k1 + 1)) / denominator
        return score


class SearchService:
    def search(self, db: Session, repository_id: int, query: str, limit: int = 20) -> list[dict]:
        documents: list[Document] = []
        files = db.scalars(
            select(SourceFile).where(SourceFile.repository_id == repository_id)
        ).all()
        symbols = db.scalars(select(Symbol).where(Symbol.repository_id == repository_id)).all()

        for source_file in files:
            content_excerpt = source_file.content[:5000]
            documents.append(
                Document(
                    doc_type="file",
                    path=source_file.path,
                    text=f"{source_file.path} {source_file.language} {content_excerpt}",
                    snippet=self._snippet(source_file.content, query),
                )
            )
        for symbol in symbols:
            documents.append(
                Document(
                    doc_type="symbol",
                    path=symbol.source_file.path,
                    name=symbol.name,
                    kind=symbol.kind,
                    signature=symbol.signature,
                    line=symbol.line_start,
                    text=(
                        f"{symbol.name} {symbol.qualified_name} {symbol.kind} "
                        f"{symbol.signature or ''} {symbol.source_file.path}"
                    ),
                )
            )

        tokenized = [tokenize(document.text) for document in documents]
        bm25 = BM25(tokenized)
        query_tokens = tokenize(query)
        ranked: list[tuple[float, Document]] = []
        for index, document in enumerate(documents):
            score = bm25.score(query_tokens, index)
            if score > 0:
                # Exact symbol-name and path matches receive small, deterministic boosts.
                lowered_query = query.lower()
                if document.name and lowered_query == document.name.lower():
                    score += 3.0
                if lowered_query in document.path.lower():
                    score += 0.5
                ranked.append((score, document))

        ranked.sort(key=lambda item: (-item[0], item[1].path, item[1].name or ""))
        return [
            {
                "type": document.doc_type,
                "path": document.path,
                "score": round(score, 6),
                "name": document.name,
                "kind": document.kind,
                "signature": document.signature,
                "line": document.line,
                "snippet": document.snippet,
            }
            for score, document in ranked[:limit]
        ]

    @staticmethod
    def _snippet(content: str, query: str, width: int = 180) -> str:
        lowered = content.lower()
        position = lowered.find(query.lower())
        if position < 0:
            return content[:width].replace("\n", " ").strip()
        start = max(position - width // 3, 0)
        end = min(start + width, len(content))
        return content[start:end].replace("\n", " ").strip()
