from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import requests


BASE_URL = "http://localhost:8000/api/v1"
ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "sample_repo"


def create_archive() -> Path:
    temporary_directory = Path(tempfile.mkdtemp(prefix="repolens-demo-"))
    archive_path = temporary_directory / "sample-repo.zip"
    with ZipFile(archive_path, "w", ZIP_DEFLATED) as archive:
        for path in SAMPLE.rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(SAMPLE))
    return archive_path


def print_json(title: str, response: requests.Response) -> dict:
    response.raise_for_status()
    payload = response.json()
    print(f"\n{title}\n{'-' * len(title)}")
    print(json.dumps(payload, indent=2))
    return payload


def main() -> None:
    archive_path = create_archive()
    try:
        with archive_path.open("rb") as archive:
            uploaded = print_json(
                "Upload",
                requests.post(
                    f"{BASE_URL}/repositories",
                    data={"name": "RepoLens sample"},
                    files={"archive": (archive_path.name, archive, "application/zip")},
                    timeout=30,
                ),
            )
        repository_id = uploaded["id"]
        print_json(
            "Index",
            requests.post(f"{BASE_URL}/repositories/{repository_id}/index", timeout=60),
        )
        print_json(
            "Search",
            requests.get(
                f"{BASE_URL}/repositories/{repository_id}/search",
                params={"q": "create user"},
                timeout=30,
            ),
        )
        print_json(
            "Impact",
            requests.get(
                f"{BASE_URL}/repositories/{repository_id}/impact",
                params={"path": "app/services/users.py"},
                timeout=30,
            ),
        )
        print_json(
            "Endpoints",
            requests.get(f"{BASE_URL}/repositories/{repository_id}/endpoints", timeout=30),
        )
        print_json(
            "Cycles",
            requests.get(f"{BASE_URL}/repositories/{repository_id}/cycles", timeout=30),
        )
    finally:
        shutil.rmtree(archive_path.parent, ignore_errors=True)


if __name__ == "__main__":
    main()
