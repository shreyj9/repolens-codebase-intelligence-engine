# RepoLens

RepoLens is a codebase-intelligence API that indexes a repository, extracts structural metadata, searches symbols with BM25 ranking, and traces the transitive impact of a file change.

It is built to answer practical questions such as:

- Where is a symbol defined?
- Which files depend on this module?
- Which API endpoints exist in the repository?
- What tests are likely related to a changed file?
- Does the repository contain circular dependencies?
- Which files actually changed since the last index?

## Features

- **Structural indexing:** symbols, imports, function calls, API endpoints, and test files
- **Tree-sitter integration:** uses Tree-sitter language parsers when available, with a conservative fallback parser for unsupported files
- **BM25 code search:** ranks files and symbols using names, signatures, paths, and extracted text
- **Transitive impact analysis:** follows reverse dependency edges to identify affected files
- **Circular-dependency detection:** returns strongly connected dependency components
- **Incremental indexing:** hashes source files and only reparses files whose contents changed
- **Redis caching:** caches search and analysis responses while keeping the database authoritative
- **MySQL persistence:** Docker Compose starts a production-style MySQL and Redis stack
- **Automated tests and CI:** unit and API tests run on every push

## Architecture

```text
Client
  |
  v
FastAPI routes
  |------------------------|
  v                        v
Indexing service       Analysis services
  |                    |-- BM25 search
  |                    |-- impact traversal
  |                    |-- cycle detection
  v                    v
Tree-sitter/fallback   SQLAlchemy repository graph
  |                        |
  v                        v
MySQL / SQLite          Redis cache
```

SQLite is the default for a zero-configuration local run. Docker Compose switches the application to MySQL and Redis.

## Quick start

### Local development

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
cp .env.example .env
pytest
uvicorn app.main:app --reload
```

Open `http://localhost:8000/docs` for the interactive API documentation.

### Docker

```bash
docker compose up --build -d
curl http://localhost:8000/health
docker compose ps
```

Stop the stack with:

```bash
docker compose down
```

## Try the sample repository

The project contains a small repository under `examples/sample_repo`.

```bash
python scripts/demo.py
```

The script creates an archive, uploads it to RepoLens, indexes it, then prints search, impact, endpoint, test, and cycle-analysis results.

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Application, database, cache, and parser status |
| `POST` | `/api/v1/repositories` | Upload a repository ZIP archive |
| `POST` | `/api/v1/repositories/{id}/index` | Build or refresh the repository index |
| `GET` | `/api/v1/repositories/{id}` | Repository metadata and indexing state |
| `GET` | `/api/v1/repositories/{id}/search?q=...` | BM25-ranked file and symbol search |
| `GET` | `/api/v1/repositories/{id}/impact?path=...` | Transitive reverse-dependency impact analysis |
| `GET` | `/api/v1/repositories/{id}/cycles` | Circular dependency components |
| `GET` | `/api/v1/repositories/{id}/endpoints` | Extracted HTTP endpoints |
| `GET` | `/api/v1/repositories/{id}/tests?path=...` | Related test files |

A ready-to-run request collection is included in `requests.http`.

## Indexing behavior

RepoLens currently recognizes common source extensions for Python, JavaScript, TypeScript, Java, Go, Ruby, and C-family languages. Parser coverage varies by language. Files that cannot be parsed still participate in full-text search and file-level dependency analysis when recognizable imports are present.

Uploaded ZIP files are extracted with path-traversal and symlink checks. Generated directories, virtual environments, dependencies, and build artifacts are ignored by default.

## Testing

```bash
pytest --cov=app --cov-report=term-missing
ruff check .
```

The test suite covers:

- archive safety
- symbol and endpoint extraction
- BM25 ranking
- dependency impact traversal
- cycle detection
- incremental indexing
- API upload/index/search flows

## Project structure

```text
app/
  api/          FastAPI routes
  core/         configuration and cache integration
  indexer/      parsing, extraction, and repository indexing
  services/     search and graph analysis
  db.py         database session and initialization
  models.py     SQLAlchemy persistence models
examples/       sample repository used by the demo
scripts/        end-to-end demo
 tests/          unit and API tests
```

## Limitations

RepoLens is a static-analysis tool rather than a compiler. Dynamic imports, runtime dependency injection, reflection, generated code, and framework-specific routing can produce incomplete results. Impact output should therefore be treated as evidence for code review and testing, not as a formal guarantee.
