import argparse
import io
import json
import os
import subprocess
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient


def git(*args):
    return subprocess.check_output(["git", *args])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--output-dir", default="pr-report")
    args = parser.parse_args()

    base = git("merge-base", args.base, args.head).decode().strip()
    head = git("rev-parse", args.head).decode().strip()

    changed = git(
        "diff", "--name-only", "--no-renames", "-z", base, head
    ).decode().split("\0")
    changed = sorted(path for path in changed if path)

    archive = io.BytesIO(
        git("archive", "--format=zip", "--prefix=repository/", base)
    )

    with tempfile.TemporaryDirectory() as directory:
        os.environ["DATABASE_URL"] = f"sqlite:///{directory}/report.db"
        os.environ["DATA_DIR"] = f"{directory}/data"

        from app.main import app

        with TestClient(app) as client:
            response = client.post(
                "/api/v1/repositories",
                data={"name": "Pull request analysis"},
                files={"archive": ("repo.zip", archive, "application/zip")},
            )
            response.raise_for_status()
            repo_id = response.json()["id"]

            response = client.post(
                f"/api/v1/repositories/{repo_id}/index"
            )
            response.raise_for_status()

            response = client.post(
                f"/api/v1/repositories/{repo_id}/changes",
                json={"changed_files": changed},
            )
            response.raise_for_status()
            report = response.json()

    report["base_sha"] = base
    report["head_sha"] = head

    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)

    (output / "report.json").write_text(
        json.dumps(report, indent=2) + "\n"
    )

    lines = [
        "# RepoLens Pull Request Impact Report",
        "",
        f"- Changed files: {len(changed)}",
        f"- Impacted files: {report['affected_count']}",
        f"- Suggested tests: {len(report['pytest_candidates'])}",
        "",
    ]

    for title, key in [
        ("Changed files", "changed_files"),
        ("Impacted files", "affected_files"),
        ("Recommended tests", "pytest_candidates"),
        ("Unrecognized paths", "unrecognized_files"),
    ]:
        lines.extend([f"## {title}", ""])
        lines.extend(
            f"- `{path}`" for path in report[key][:100]
        )
        lines.append("")

    lines.append(
        "Static base-revision analysis is advisory; "
        "dynamic imports and new dependencies may be missed."
    )

    markdown = "\n".join(lines)
    (output / "report.md").write_text(markdown + "\n")
    print(markdown)


if __name__ == "__main__":
    main()
