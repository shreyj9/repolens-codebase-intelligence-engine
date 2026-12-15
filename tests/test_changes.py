from app.services.changes import analyze_changes


def test_transitive_impact():
    files = ["api.py", "service.py", "db.py"]
    edges = [
        ("api.py", "service.py"),
        ("service.py", "db.py"),
    ]

    result = analyze_changes(["db.py"], files, edges)

    assert result["affected_files"] == [
        "api.py", "service.py"
    ]
    assert result["affected_count"] == 2
    assert result["explanations"][0]["dependency_path"] == [
        "db.py", "service.py", "api.py"
    ]


def test_multiple_changed_files():
    files = ["api.py", "service.py", "db.py"]
    edges = [
        ("api.py", "service.py"),
        ("service.py", "db.py"),
    ]

    result = analyze_changes(
        ["db.py", "service.py"], files, edges
    )

    assert result["affected_files"] == ["api.py"]


def test_unknown_file():
    result = analyze_changes(
        ["missing.py"], ["api.py"], []
    )

    assert result["unrecognized_files"] == ["missing.py"]
    assert result["affected_count"] == 0


def test_circular_dependency():
    result = analyze_changes(
        ["a.py"],
        ["a.py", "b.py"],
        [("a.py", "b.py"), ("b.py", "a.py")],
    )

    assert result["affected_files"] == ["b.py"]
