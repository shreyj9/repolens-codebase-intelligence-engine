import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from coverage import CoverageData
from fastapi.testclient import TestClient

FILES = {
    "samplepkg/__init__.py": "",
    "samplepkg/storage.py": "def read():\n    return 10\n",
    "samplepkg/service.py": (
        "from samplepkg.storage import read\n"
        "def calculate():\n    return read() * 2\n"
    ),
    "samplepkg/formatting.py": "def format_value(x):\n    return str(x)\n",
    "samplepkg/plugin.py": "def execute():\n    return 42\n",
    "samplepkg/unused.py": "VALUE = 1\n",
    "tests/test_storage.py": (
        "from samplepkg.storage import read\n"
        "def test_read():\n    assert read() == 10\n"
    ),
    "tests/test_service.py": (
        "from samplepkg.service import calculate\n"
        "def test_calculate():\n    assert calculate() == 20\n"
    ),
    "tests/test_formatting.py": (
        "from samplepkg.formatting import format_value\n"
        "def test_format():\n    assert format_value(5) == '5'\n"
    ),
    "tests/test_dynamic.py": (
        "from importlib import import_module\n"
        "def test_plugin():\n"
        "    plugin = import_module('samplepkg.plugin')\n"
        "    assert plugin.execute() == 42\n"
    ),
}

# Manually specified reference impact sets.
CASES = [
    ("Storage change", ["samplepkg/storage.py"], [
        "samplepkg/service.py",
        "tests/test_storage.py",
        "tests/test_service.py",
    ]),
    ("Service change", ["samplepkg/service.py"], [
        "tests/test_service.py",
    ]),
    ("Formatting change", ["samplepkg/formatting.py"], [
        "tests/test_formatting.py",
    ]),
    ("Dynamic import", ["samplepkg/plugin.py"], [
        "tests/test_dynamic.py",
    ]),
    ("Unused module", ["samplepkg/unused.py"], []),
    ("Multiple changes", [
        "samplepkg/storage.py",
        "samplepkg/formatting.py",
    ], [
        "samplepkg/service.py",
        "tests/test_storage.py",
        "tests/test_service.py",
        "tests/test_formatting.py",
    ]),
]


def compare(predicted, expected):
    predicted, expected = set(predicted), set(expected)
    return {
        "tp": len(predicted & expected),
        "fp": len(predicted - expected),
        "fn": len(expected - predicted),
        "missed": sorted(expected - predicted),
        "unexpected": sorted(predicted - expected),
    }


def summarize(rows):
    tp, fp, fn = (
        sum(row[key] for row in rows)
        for key in ("tp", "fp", "fn")
    )
    return {
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": round(tp / (tp + fp), 4) if tp + fp else None,
        "recall": round(tp / (tp + fn), 4) if tp + fn else None,
        "f1": round(2 * tp / (2 * tp + fp + fn), 4)
        if 2 * tp + fp + fn else None,
    }


def main():
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        project = work / "sample"

        for name, content in FILES.items():
            path = project / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)

        # Execute each test file independently and record coverage.
        observed = {}

        for name in sorted(FILES):
            if not name.startswith("tests/"):
                continue

            coverage_file = work / ".coverage"
            subprocess.run(
                [
                    sys.executable, "-m", "coverage", "run",
                    f"--data-file={coverage_file}",
                    "--source=samplepkg",
                    "-m", "pytest", "-q", name,
                ],
                cwd=project,
                check=True,
            )

            data = CoverageData(basename=str(coverage_file))
            data.read()
            observed[name] = {
                Path(path).resolve().relative_to(project.resolve()).as_posix()
                for path in data.measured_files()
                if data.lines(path)
            }

        # Use a temporary database instead of the development database.
        os.environ["DATABASE_URL"] = f"sqlite:///{work / 'evaluation.db'}"
        os.environ["DATA_DIR"] = str(work / "data")

        from app.main import app

        archive = io.BytesIO()

        with ZipFile(archive, "w") as zipped:
            for name, content in FILES.items():
                zipped.writestr(f"sample/{name}", content)

        archive.seek(0)
        rows = []

        with TestClient(app) as client:
            response = client.post(
                "/api/v1/repositories",
                data={"name": "Accuracy evaluation"},
                files={"archive": ("sample.zip", archive, "application/zip")},
            )
            response.raise_for_status()
            repo_id = response.json()["id"]

            response = client.post(f"/api/v1/repositories/{repo_id}/index")
            response.raise_for_status()

            for name, changed, expected_impact in CASES:
                response = client.post(
                    f"/api/v1/repositories/{repo_id}/changes",
                    json={"changed_files": changed},
                )
                response.raise_for_status()
                result = response.json()

                expected_tests = sorted(
                    test for test, covered in observed.items()
                    if covered.intersection(changed)
                )

                rows.append({
                    "case": name,
                    "changed_files": changed,
                    "impact": compare(
                        result["affected_files"], expected_impact
                    ),
                    "test_selection": compare(
                        result["pytest_candidates"], expected_tests
                    ),
                    "coverage_reference_tests": expected_tests,
                    "predicted_tests": result["pytest_candidates"],
                })

        report = {
            "evaluation_type": "controlled file-level evaluation",
            "cases": len(rows),
            "test_files_executed": len(observed),
            "impact_metrics": summarize([r["impact"] for r in rows]),
            "test_selection_metrics": summarize(
                [r["test_selection"] for r in rows]
            ),
            "results": rows,
        }

        Path("results/accuracy_evaluation.json").write_text(
            json.dumps(report, indent=2) + "\n"
        )
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
