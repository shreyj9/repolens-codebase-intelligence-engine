from pathlib import PurePosixPath


def is_pytest_candidate(path):
    name = PurePosixPath(path).name

    return name.endswith(".py") and (
        name.startswith("test_")
        or name.endswith("_test.py")
    )


def select_tests(changed_files, related_files):
    candidates = set(changed_files) | set(related_files)

    return {
        "pytest_candidates": sorted(
            path for path in candidates
            if is_pytest_candidate(path)
        ),
        "supporting_test_files": sorted(
            path for path in related_files
            if not is_pytest_candidate(path)
        ),
    }
