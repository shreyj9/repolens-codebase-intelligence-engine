from pathlib import Path
from zipfile import ZipFile, ZipInfo


class UnsafeArchiveError(ValueError):
    pass


def _is_symlink(info: ZipInfo) -> bool:
    unix_mode = (info.external_attr >> 16) & 0xFFFF
    return (unix_mode & 0o170000) == 0o120000


def safe_extract_zip(archive_path: Path, destination: Path) -> None:
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)

    with ZipFile(archive_path) as archive:
        for member in archive.infolist():
            member_path = Path(member.filename)
            if member_path.is_absolute() or ".." in member_path.parts:
                raise UnsafeArchiveError(f"Unsafe archive path: {member.filename}")
            if _is_symlink(member):
                raise UnsafeArchiveError(f"Symlinks are not allowed: {member.filename}")

            resolved = (destination / member_path).resolve()
            if destination not in resolved.parents and resolved != destination:
                raise UnsafeArchiveError(f"Archive path escapes destination: {member.filename}")

        archive.extractall(destination)


def collapse_single_root(destination: Path) -> None:
    children = [child for child in destination.iterdir() if child.name != ".DS_Store"]
    if len(children) != 1 or not children[0].is_dir():
        return

    nested = children[0]
    for child in list(nested.iterdir()):
        child.rename(destination / child.name)
    nested.rmdir()
