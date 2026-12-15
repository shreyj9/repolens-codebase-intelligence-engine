from app.services.test_selection import select_tests


def test_exclude_supporting_files():
    result = select_tests(
        [],
        [
            "tests/test_main.py",
            "tests/conftest.py",
            "tests/typing/example.py",
        ],
    )

    assert result["pytest_candidates"] == [
        "tests/test_main.py"
    ]

    assert result["supporting_test_files"] == [
        "tests/conftest.py",
        "tests/typing/example.py",
    ]


def test_new_test_file():
    result = select_tests(
        ["tests/test_new.py"],
        [],
    )

    assert result["pytest_candidates"] == [
        "tests/test_new.py"
    ]


def test_alternative_naming():
    result = select_tests(
        [],
        ["tests/service_test.py"],
    )

    assert result["pytest_candidates"] == [
        "tests/service_test.py"
    ]
