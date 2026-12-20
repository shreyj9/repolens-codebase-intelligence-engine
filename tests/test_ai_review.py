import io
import json
from urllib.error import URLError

import pytest

from app.services import ai_review

REPORT = {
    "changed_files": ["service.py"],
    "pytest_candidates": ["tests/test_service.py"],
}


def test_valid_citation():
    evidence = ai_review.build_evidence(REPORT)

    review = {
        "highlights": [
            {
                "claim": "service.py changed.",
                "citations": ["E001"],
            }
        ]
    }

    assert ai_review.validate_review(review, evidence)


@pytest.mark.parametrize("citations", [
    [],
    ["FAKE001"],
    ["E999"],
    ["E001", "E999"],
])
def test_reject_invalid_citations(citations):
    evidence = ai_review.build_evidence(REPORT)

    with pytest.raises(ValueError):
        ai_review.validate_review(
            {"highlights": [
                {"claim": "Invalid evidence", "citations": citations}
            ]},
            evidence,
        )


def test_local_generation(monkeypatch):
    monkeypatch.setenv("REPOLENS_AI_PROVIDER", "ollama")

    payload = {
        "response": json.dumps({
            "highlights": [{
                "claim": "service.py changed.",
                "citations": ["E001"],
            }]
        }),
        "prompt_eval_count": 100,
        "eval_count": 20,
    }

    monkeypatch.setattr(
        ai_review,
        "urlopen",
        lambda *args, **kwargs: io.BytesIO(
            json.dumps(payload).encode()
        ),
    )

    result = ai_review.generate_review(REPORT)

    assert result["status"] == "generated"
    assert result["provider"] == "ollama"
    assert result["total_tokens"] == 120


def test_model_failure_fallback(monkeypatch):
    monkeypatch.setenv("REPOLENS_AI_PROVIDER", "ollama")

    def fail(*args, **kwargs):
        raise URLError("Unavailable")

    monkeypatch.setattr(ai_review, "urlopen", fail)

    result = ai_review.generate_review(REPORT)

    assert result["status"] == "unavailable"


def test_insufficient_evidence():
    result = ai_review.generate_review({})

    assert result["status"] == "insufficient_evidence"


def test_grounding_prevents_invented_dependencies():
    evidence = [{
        "id": "E001",
        "kind": "dependency_path",
        "data": {
            "file": "tests/test_service.py",
            "dependency_path": [
                "service.py",
                "tests/test_service.py",
            ],
            "distance": 1,
        },
    }]

    items = [{
        "claim": "The PR introduced a new dependency.",
        "citations": ["E001"],
    }]

    result = ai_review.ground_review(items, evidence)

    assert "base-revision" in result[0]["claim"]
    assert "introduced" not in result[0]["claim"]


def test_grounding_preserves_unrecognized_file_meaning():
    evidence = [{
        "id": "E001",
        "kind": "unrecognized_file",
        "data": ".github/workflows/test.yml",
    }]

    items = [{
        "claim": "GitHub Actions does not recognize this workflow.",
        "citations": ["E001"],
    }]

    result = ai_review.ground_review(items, evidence)

    assert "RepoLens" in result[0]["claim"]
    assert "GitHub Actions" not in result[0]["claim"]
