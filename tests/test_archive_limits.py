from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from app.indexer.archive import UnsafeArchiveError, safe_extract_zip


def test_oversized_file(tmp_path):
    archive = tmp_path / "large.zip"

    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as z:
        z.writestr("large.txt", b"0" * (11 * 1024 * 1024))

    with pytest.raises(UnsafeArchiveError):
        safe_extract_zip(archive, tmp_path / "output")


def test_too_many_entries(tmp_path):
    archive = tmp_path / "many.zip"

    with ZipFile(archive, "w") as z:
        for i in range(10001):
            z.writestr(f"file_{i}.txt", "")

    with pytest.raises(UnsafeArchiveError):
        safe_extract_zip(archive, tmp_path / "output")


def test_valid_small_archive(tmp_path):
    archive = tmp_path / "valid.zip"

    with ZipFile(archive, "w") as z:
        z.writestr("main.py", "print('hello')")

    destination = tmp_path / "output"
    safe_extract_zip(archive, destination)

    assert (destination / "main.py").exists()
