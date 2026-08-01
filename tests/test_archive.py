from pathlib import Path
from zipfile import ZipFile

import pytest

from app.indexer.archive import UnsafeArchiveError, safe_extract_zip


def test_safe_extract_rejects_path_traversal(tmp_path: Path) -> None:
    archive = tmp_path / "unsafe.zip"
    with ZipFile(archive, "w") as zip_file:
        zip_file.writestr("../escape.py", "print('bad')")

    with pytest.raises(UnsafeArchiveError):
        safe_extract_zip(archive, tmp_path / "out")
