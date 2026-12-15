import json
from unittest.mock import MagicMock, patch

import pytest

from app.services.github import (
    fetch_changed_files,
    parse_pull_request_url,
)


def test_valid_pull_request_url():
    assert parse_pull_request_url(
        "https://github.com/example/project/pull/42"
    ) == ("example", "project", 42)


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/project/pull/1",
        "https://github.com/example/project",
        "invalid-url",
    ],
)
def test_invalid_pull_request_url(url):
    with pytest.raises(ValueError):
        parse_pull_request_url(url)


def test_fetch_changed_files():
    response = MagicMock()
    response.__enter__.return_value = response
    response.read.return_value = json.dumps([
        {"filename": "app/main.py"},
        {"filename": "tests/test_main.py"},
    ]).encode()

    with patch(
        "app.services.github.urlopen",
        return_value=response,
    ):
        result = fetch_changed_files(
            "https://github.com/example/project/pull/1"
        )

    assert result == [
        "app/main.py",
        "tests/test_main.py",
    ]


def test_renamed_file():
    response = MagicMock()
    response.__enter__.return_value = response
    response.read.return_value = json.dumps([
        {
            "filename": "new.py",
            "previous_filename": "old.py",
        }
    ]).encode()

    with patch(
        "app.services.github.urlopen",
        return_value=response,
    ):
        result = fetch_changed_files(
            "https://github.com/example/project/pull/1"
        )

    assert result == ["new.py", "old.py"]


def test_pull_request_metadata():
    from app.services.github import fetch_pull_request_metadata

    response = MagicMock()
    response.__enter__.return_value = response
    response.read.return_value = json.dumps({
        "title": "Improve authentication",
        "base": {"sha": "a" * 40},
        "head": {"sha": "b" * 40},
    }).encode()

    with patch(
        "app.services.github.urlopen",
        return_value=response,
    ):
        result = fetch_pull_request_metadata(
            "https://github.com/example/project/pull/42"
        )

    assert result["base_sha"] == "a" * 40
    assert result["number"] == 42
    assert result["repository"] == "project"
