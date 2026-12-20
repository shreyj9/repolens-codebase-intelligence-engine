import json
import statistics
import time
from pathlib import Path
from urllib.request import Request, urlopen

URLS = [
    "https://github.com/pallets/click/pull/2991",
    "https://github.com/pallets/click/pull/3139",
    "https://github.com/pallets/itsdangerous/pull/408",
    "https://github.com/pallets/itsdangerous/pull/407",
    "https://github.com/pallets/markupsafe/pull/538",
]

results = []

for url in URLS:
    start = time.perf_counter()

    try:
        request = Request(
            "http://127.0.0.1:8001/api/v1/analyze-pull-request",
            data=json.dumps({
                "pull_request_url": url,
                "include_ai": True,
            }).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with urlopen(request, timeout=180) as response:
            data = json.load(response)

        ai = data.get("ai_review", {})
        evidence = ai.get("evidence", [])
        highlights = ai.get("highlights", [])

        valid_ids = {item["id"] for item in evidence}

        citations = [
            citation
            for item in highlights
            for citation in item["citations"]
        ]

        result = {
            "url": url,
            "pull_request": data["pull_request"],
            "status": ai.get("status"),
            "end_to_end_seconds": round(time.perf_counter() - start, 3),
            "ai_seconds": ai.get("latency_seconds"),
            "total_tokens": ai.get("total_tokens"),
            "claims": len(highlights),
            "citations": len(citations),
            "valid_citations": sum(c in valid_ids for c in citations),
            "highlights": highlights,
            "evidence": evidence,
        }

    except Exception as error:
        result = {"url": url, "status": "error", "error": str(error)}

    results.append(result)
    print(json.dumps(result, indent=2), flush=True)

successful = [
    item for item in results if item["status"] == "generated"
]

summary = {
    "attempted": len(results),
    "successful": len(successful),
    "claims": sum(r["claims"] for r in successful),
    "citations": sum(r["citations"] for r in successful),
    "valid_citations": sum(r["valid_citations"] for r in successful),
    "mean_ai_seconds": round(statistics.mean(
        r["ai_seconds"] for r in successful
    ), 3) if successful else None,
    "total_tokens": sum(r["total_tokens"] or 0 for r in successful),
}

Path("results/ai_evaluation.json").write_text(
    json.dumps({"summary": summary, "results": results}, indent=2) + "\n"
)

print("\nAI EVALUATION SUMMARY")
print(json.dumps(summary, indent=2))
