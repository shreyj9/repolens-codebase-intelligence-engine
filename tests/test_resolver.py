from app.indexer.resolver import resolve_import


def test_python_absolute_import():
    paths = {"app/services/users.py", "app/main.py"}
    assert resolve_import(
        "app/main.py", "app.services.users", paths
    ) == "app/services/users.py"


def test_python_relative_import():
    paths = {"app/utils.py", "app/services/users.py"}
    assert resolve_import(
        "app/services/users.py", "..utils", paths
    ) == "app/utils.py"


def test_javascript_parent_import():
    paths = {"src/utils.js", "src/services/users.js"}
    assert resolve_import(
        "src/services/users.js", "../utils", paths
    ) == "src/utils.js"


def test_external_dependency():
    assert resolve_import(
        "app/main.py", "fastapi", {"app/main.py"}
    ) == "fastapi"


def test_python_src_layout():
    paths = {
        "src/click/testing.py",
        "tests/test_testing.py",
    }
    assert resolve_import(
        "tests/test_testing.py", "click.testing", paths
    ) == "src/click/testing.py"


def test_python_src_package():
    paths = {
        "src/click/__init__.py",
        "tests/test_core.py",
    }
    assert resolve_import(
        "tests/test_core.py", "click", paths
    ) == "src/click/__init__.py"
