from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class Repository(Base):
    __tablename__ = "repositories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    storage_path: Mapped[str] = mapped_column(String(255), unique=True)
    status: Mapped[str] = mapped_column(String(32), default="uploaded", index=True)
    parser_backend: Mapped[str | None] = mapped_column(String(64), nullable=True)
    file_count: Mapped[int] = mapped_column(Integer, default=0)
    symbol_count: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    files: Mapped[list["SourceFile"]] = relationship(
        back_populates="repository", cascade="all, delete-orphan"
    )


class SourceFile(Base):
    __tablename__ = "source_files"
    __table_args__ = (
        UniqueConstraint("repository_id", "path", name="uq_source_file_repository_path"),
        Index("ix_source_files_repository_language", "repository_id", "language"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id", ondelete="CASCADE"))
    path: Mapped[str] = mapped_column(String(255))
    language: Mapped[str] = mapped_column(String(50), default="text")
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    content: Mapped[str] = mapped_column(Text)
    is_test: Mapped[bool] = mapped_column(Boolean, default=False)
    indexed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    repository: Mapped[Repository] = relationship(back_populates="files")
    symbols: Mapped[list["Symbol"]] = relationship(
        back_populates="source_file", cascade="all, delete-orphan"
    )
    endpoints: Mapped[list["Endpoint"]] = relationship(
        back_populates="source_file", cascade="all, delete-orphan"
    )


class Symbol(Base):
    __tablename__ = "symbols"
    __table_args__ = (Index("ix_symbols_repository_name", "repository_id", "name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id", ondelete="CASCADE"))
    source_file_id: Mapped[int] = mapped_column(ForeignKey("source_files.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(500))
    qualified_name: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str] = mapped_column(String(50))
    signature: Mapped[str | None] = mapped_column(Text, nullable=True)
    line_start: Mapped[int] = mapped_column(Integer, default=1)
    line_end: Mapped[int] = mapped_column(Integer, default=1)

    source_file: Mapped[SourceFile] = relationship(back_populates="symbols")


class DependencyEdge(Base):
    __tablename__ = "dependency_edges"
    __table_args__ = (
        UniqueConstraint(
            "repository_id", "source_path", "target_path", "kind", name="uq_dependency_edge"
        ),
        Index("ix_dependency_edges_repository_source", "repository_id", "source_path"),
        Index("ix_dependency_edges_repository_target", "repository_id", "target_path"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id", ondelete="CASCADE"))
    source_path: Mapped[str] = mapped_column(String(255))
    target_path: Mapped[str] = mapped_column(String(255))
    raw_target: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str] = mapped_column(String(32), default="import")
    line: Mapped[int] = mapped_column(Integer, default=1)


class CallReference(Base):
    __tablename__ = "call_references"
    __table_args__ = (Index("ix_call_repository_callee", "repository_id", "callee"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id", ondelete="CASCADE"))
    source_file_id: Mapped[int] = mapped_column(ForeignKey("source_files.id", ondelete="CASCADE"))
    caller: Mapped[str | None] = mapped_column(String(255), nullable=True)
    callee: Mapped[str] = mapped_column(String(255))
    line: Mapped[int] = mapped_column(Integer, default=1)


class Endpoint(Base):
    __tablename__ = "endpoints"
    __table_args__ = (Index("ix_endpoints_repository_route", "repository_id", "route"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id", ondelete="CASCADE"))
    source_file_id: Mapped[int] = mapped_column(ForeignKey("source_files.id", ondelete="CASCADE"))
    method: Mapped[str] = mapped_column(String(16))
    route: Mapped[str] = mapped_column(String(255))
    handler: Mapped[str | None] = mapped_column(String(500), nullable=True)
    framework: Mapped[str] = mapped_column(String(50), default="unknown")
    line: Mapped[int] = mapped_column(Integer, default=1)

    source_file: Mapped[SourceFile] = relationship(back_populates="endpoints")


class ImportSnapshot(Base):
    __tablename__ = "import_snapshots"

    source_file_id: Mapped[int] = mapped_column(
        ForeignKey("source_files.id", ondelete="CASCADE"),
        primary_key=True,
    )
    content_hash: Mapped[str] = mapped_column(String(64))
    imports_json: Mapped[str] = mapped_column(Text)
