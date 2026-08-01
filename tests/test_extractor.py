from pathlib import Path

from app.indexer.extractor import CodeExtractor


def test_python_extraction_finds_symbols_imports_calls_and_endpoint() -> None:
    content = """
from app.store import save

class UserService:
    def create(self, name):
        return save(name)

@app.post('/users')
def add_user(name):
    return UserService().create(name)
"""
    result = CodeExtractor().extract(Path("users.py"), content, "python")

    assert {symbol.name for symbol in result.symbols} >= {"UserService", "create", "add_user"}
    assert any(item.target == "app.store" for item in result.imports)
    assert any(item.callee.endswith("save") for item in result.calls)
    assert any(item.method == "POST" and item.route == "/users" for item in result.endpoints)
