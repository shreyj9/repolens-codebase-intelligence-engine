from io import BytesIO
from zipfile import ZipFile

from fastapi.testclient import TestClient


def repository_zip() -> bytes:
    buffer = BytesIO()

    with ZipFile(buffer, "w") as archive:
        archive.writestr(
            "sample/app/service.py",
            (
                "from app.store import save\n\n"
                "def create_user(name):\n"
                "    return save(name)\n"
            ),
        )

        archive.writestr(
            "sample/app/store.py",
            (
                "def save(name):\n"
                "    return {'name': name}\n"
            ),
        )

        archive.writestr(
            "sample/app/api.py",
            (
                "from app.service import create_user\n\n"
                "@app.post('/users')\n"
                "def add_user(name):\n"
                "    return create_user(name)\n"
            ),
        )

        archive.writestr(
            "sample/tests/test_service.py",
            (
                "from app.service import create_user\n\n"
                "def test_create_user():\n"
                "    assert create_user('Ada')\n"
            ),
        )

    return buffer.getvalue()


def test_upload_index_search_and_impact(client: TestClient) -> None:
    upload = client.post(
        "/api/v1/repositories",
        data={"name": "sample"},
        files={"archive": ("sample.zip", repository_zip(), "application/zip")},
    )

    assert upload.status_code == 201

    repository_id = upload.json()["id"]

    indexed = client.post(f"/api/v1/repositories/{repository_id}/index")
    assert indexed.status_code == 200
    assert indexed.json()["files_seen"] == 4
    assert indexed.json()["symbols"] >= 4

    search = client.get(
        f"/api/v1/repositories/{repository_id}/search",
        params={"q": "create user"},
    )

    assert search.status_code == 200
    assert any(
        result["name"] == "create_user"
        for result in search.json()["results"]
    )

    impact = client.get(
        f"/api/v1/repositories/{repository_id}/impact",
        params={"path": "app/store.py"},
    )

    assert impact.status_code == 200
    assert "app/service.py" in impact.json()["directly_affected"]

    endpoints = client.get(f"/api/v1/repositories/{repository_id}/endpoints")

    assert endpoints.status_code == 200
    assert any(item["route"] == "/users" for item in endpoints.json())