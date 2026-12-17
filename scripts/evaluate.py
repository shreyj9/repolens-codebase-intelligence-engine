import json
import statistics
import time
from pathlib import Path

import requests

BASE = "http://localhost:8000"

urls = [
    "https://github.com/pallets/click/pull/2991",
    "https://github.com/pallets/click/pull/3139",
    "https://github.com/pallets/click/pull/3533",
    "https://github.com/pallets/itsdangerous/pull/408",
    "https://github.com/pallets/itsdangerous/pull/407",
    "https://github.com/pallets/itsdangerous/pull/406",
    "https://github.com/pallets/itsdangerous/pull/405",
    "https://github.com/pallets/markupsafe/pull/538",
    "https://github.com/pallets/markupsafe/pull/537",
    "https://github.com/pallets/markupsafe/pull/536"
]

results = []

for url in urls:
    start = time.perf_counter()
    result = {"url": url}

    try:
        response = requests.post(
            f"{BASE}/api/v1/analyze-pull-request",
            json={"pull_request_url": url},
            timeout=180,
        )
        response.raise_for_status()
        data = response.json()

        result.update({
            "success": True,
            "seconds": round(time.perf_counter() - start, 3),
            "files_indexed": data["index_summary"]["files_seen"],
            "dependencies": data["index_summary"]["dependencies"],
            "changed_files": len(data["changed_files"]),
            "affected_files": data["affected_count"],
            "test_candidates": len(data.get("pytest_candidates", [])),
            "unrecognized_files": data["unrecognized_files"],
            "base_sha": data["pull_request"]["base_sha"],
            "head_sha": data["pull_request"]["head_sha"],
        })

    except Exception as error:
        result.update({
            "success": False,
            "error": str(error),
            "seconds": round(time.perf_counter() - start, 3),
        })

    results.append(result)
    print(result, flush=True)

successful = [r for r in results if r["success"]]

summary = {
    "attempted": len(results),
    "successful": len(successful),
    "repositories": sorted({
        r["url"].split("/pull/")[0] for r in successful
    }),
    "mean_latency_seconds": round(
        statistics.mean(r["seconds"] for r in successful), 3
    ) if successful else None,
    "results": results,
}

Path("results/real_world_evaluation.json").write_text(
    json.dumps(summary, indent=2) + "\n"
)

print("\nEVALUATION SUMMARY")
print(json.dumps(
    {k: v for k, v in summary.items() if k != "results"},
    indent=2,
))
