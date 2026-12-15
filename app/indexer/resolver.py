from pathlib import PurePosixPath
from posixpath import normpath

SOURCE_EXTENSIONS = [".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".go", ".rb"]


def resolve_import(source_path: str, raw_target: str, known_paths: set[str]) -> str:
    normalized_target = raw_target.strip()
    source = PurePosixPath(source_path)

    candidates: list[str] = []
    if normalized_target.startswith("."):
        if normalized_target.startswith("./") or normalized_target.startswith("../"):
            base = source.parent.joinpath(normalized_target)
            base_text = str(base)
        else:
            dots = len(normalized_target) - len(normalized_target.lstrip("."))
            module = normalized_target[dots:].replace(".", "/")
            base_dir = source.parent
            for _ in range(max(dots - 1, 0)):
                base_dir = base_dir.parent
            base_text = str(base_dir / module)
        candidates.extend(_expand_candidates(base_text))
    else:
        module_path = normalized_target.replace(".", "/")
        candidates.extend(_expand_candidates(module_path))
        candidates.extend(_expand_candidates(str(source.parent / module_path)))

        # Support Python projects using a src/ package layout.
        candidates.extend(
            _expand_candidates(f"src/{module_path}")
        )

    for candidate in candidates:
        cleaned = normpath(candidate)
        if cleaned in known_paths:
            return cleaned
    return normalized_target


def _expand_candidates(base: str) -> list[str]:
    path = PurePosixPath(base)
    if path.suffix:
        return [str(path)]
    candidates = [f"{path}{extension}" for extension in SOURCE_EXTENSIONS]
    candidates.extend(str(path / f"index{extension}") for extension in SOURCE_EXTENSIONS)
    candidates.extend(str(path / f"__init__{extension}") for extension in SOURCE_EXTENSIONS)
    return candidates
