# RepoLens — Pull Request Intelligence

Understand the potential impact of code changes before merging.

RepoLens is a developer intelligence platform that analyzes
GitHub pull requests using static code analysis, dependency
graphs, and explainable test recommendations.

## The Problem

Developers reviewing pull requests must determine which
modules could be affected by changes and which tests are
worth running. Manually tracing dependencies becomes
increasingly difficult as repositories grow.

RepoLens automates part of this process without executing
the target repository's source code.

## Features

- Analyze public GitHub pull requests from a single URL.
- Automatically retrieve and index the reported base commit.
- Identify changed and potentially affected source files.
- Explain impact through shortest dependency paths.
- Recommend relevant pytest candidate files.
- Extract functions, classes, imports, calls and API endpoints.
- Search source code and symbols using BM25 ranking.
- Detect circular dependencies using Tarjan's algorithm.
- Skip reparsing unchanged files using SHA-256 hashes
  and persisted import snapshots.
- Export analysis results as JSON.
- Interactive browser-based dashboard.
- REST API with Swagger documentation.

## Architecture

    Browser Dashboard
           |
       FastAPI
           |
    GitHub REST API
           |
    Repository Archive
           |
    Tree-sitter / Python AST
           |
    Dependency Graph + Database
           |
    Multi-source BFS
           |
    Impact Report + Test Candidates

## Technology Stack

- Python, FastAPI, SQLAlchemy
- Tree-sitter and Python AST
- SQLite / MySQL
- Optional Redis caching
- HTML, CSS and JavaScript
- Docker and Docker Compose
- Pytest, Ruff and GitHub Actions

## Local Setup

Requires Python 3.11 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m uvicorn app.main:app --reload
```

Dashboard: http://localhost:8000

API documentation: http://localhost:8000/docs

SQLite is used by default. Redis is optional for local use.

## Usage

1. Open the dashboard.
2. Enter a public GitHub pull request URL.
3. Select Analyze PR.
4. Review potentially affected files and dependency paths.
5. Review recommended test candidates.
6. Download the JSON report if needed.

Example:

https://github.com/pallets/click/pull/3533

## Initial Evaluation

RepoLens successfully analyzed three real pull requests
from the Pallets Click open-source repository.

| Pull Request | Files Indexed | Analysis Time |
|---|---:|---:|
| #2991 | 61 | 2.12s |
| #3139 | 62 | 2.09s |
| #3533 | 63 | 1.81s |

Mean observed end-to-end analysis time: 2.01 seconds.

These are local measurements from three repository
snapshots, not production performance guarantees.

## Testing

```bash
DATABASE_URL="sqlite:///./audit_test.db" \
python -m pytest -q --cov=app

ruff check .
```

Development milestones:

- Expanded automated test suite from 6 to 30 passing tests.
- Verified incremental parsing and duplicate-edge prevention.
- Added import resolution regression tests.
- Added multi-file impact analysis tests.
- Added GitHub API tests using mocked responses.
- Added archive security regression tests.
- Verified live analysis of three open-source pull requests.

## Security and Limitations

- Repository source code is analyzed, not executed.
- Archive traversal and symbolic links are rejected.
- Compressed and expanded archive size limits are enforced.
- GitHub analysis currently supports public repositories.
- Dependency resolution is static and may miss dynamic imports.
- Analysis currently uses the reported PR base commit.
- Test recommendations are advisory filename-based candidates.
- Unauthenticated GitHub requests are subject to rate limits.
- Additional access controls and resource management are
  required before unrestricted public deployment.

## Project Status

Working local MVP under active development.

The next milestones are broader accuracy evaluation,
restricted beta deployment and developer feedback.
