from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class ExtractedSymbol:
    name: str
    qualified_name: str
    kind: str
    signature: str | None
    line_start: int
    line_end: int


@dataclass(slots=True)
class ExtractedImport:
    target: str
    line: int


@dataclass(slots=True)
class ExtractedCall:
    callee: str
    caller: str | None
    line: int


@dataclass(slots=True)
class ExtractedEndpoint:
    method: str
    route: str
    handler: str | None
    framework: str
    line: int


@dataclass(slots=True)
class ExtractionResult:
    symbols: list[ExtractedSymbol] = field(default_factory=list)
    imports: list[ExtractedImport] = field(default_factory=list)
    calls: list[ExtractedCall] = field(default_factory=list)
    endpoints: list[ExtractedEndpoint] = field(default_factory=list)
    parser_backend: str = "fallback"


class CodeExtractor:
    def __init__(self) -> None:
        self._get_parser: Any | None = None
        try:
            from tree_sitter_language_pack import get_parser

            self._get_parser = get_parser
        except Exception:
            self._get_parser = None

    @property
    def backend_name(self) -> str:
        return "tree-sitter" if self._get_parser else "fallback"

    def extract(self, path: Path, content: str, language: str) -> ExtractionResult:
        if language == "python":
            result = self._extract_python_ast(path, content)
        else:
            result = self._extract_generic(path, content, language)

        if self._get_parser is not None:
            try:
                tree_result = self._extract_tree_sitter(path, content, language)
                result = self._merge_results(result, tree_result)
                result.parser_backend = "tree-sitter"
            except Exception:
                result.parser_backend = "fallback"
        return result

    @staticmethod
    def _merge_results(primary: ExtractionResult, secondary: ExtractionResult) -> ExtractionResult:
        def unique(items: list[Any], key) -> list[Any]:
            seen = set()
            output = []
            for item in items:
                marker = key(item)
                if marker not in seen:
                    seen.add(marker)
                    output.append(item)
            return output

        primary.symbols = unique(
            primary.symbols + secondary.symbols,
            lambda item: (item.name, item.kind, item.line_start),
        )
        primary.imports = unique(
            primary.imports + secondary.imports, lambda item: (item.target, item.line)
        )
        primary.calls = unique(
            primary.calls + secondary.calls, lambda item: (item.callee, item.line)
        )
        primary.endpoints = unique(
            primary.endpoints + secondary.endpoints,
            lambda item: (item.method, item.route, item.line),
        )
        return primary

    def _extract_python_ast(self, path: Path, content: str) -> ExtractionResult:
        result = ExtractionResult()
        try:
            tree = ast.parse(content)
        except SyntaxError:
            return self._extract_generic(path, content, "python")

        scope: list[str] = []

        class Visitor(ast.NodeVisitor):
            def visit_ClassDef(self, node: ast.ClassDef) -> None:
                qualified = ".".join([*scope, node.name])
                result.symbols.append(
                    ExtractedSymbol(
                        node.name,
                        qualified,
                        "class",
                        f"class {node.name}",
                        node.lineno,
                        getattr(node, "end_lineno", node.lineno),
                    )
                )
                scope.append(node.name)
                self.generic_visit(node)
                scope.pop()

            def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
                qualified = ".".join([*scope, node.name])
                args = [arg.arg for arg in node.args.args]
                result.symbols.append(
                    ExtractedSymbol(
                        node.name,
                        qualified,
                        "method" if scope else "function",
                        f"{node.name}({', '.join(args)})",
                        node.lineno,
                        getattr(node, "end_lineno", node.lineno),
                    )
                )
                scope.append(node.name)
                self.generic_visit(node)
                scope.pop()

            visit_AsyncFunctionDef = visit_FunctionDef

            def visit_Import(self, node: ast.Import) -> None:
                for alias in node.names:
                    result.imports.append(ExtractedImport(alias.name, node.lineno))
                self.generic_visit(node)

            def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
                prefix = "." * node.level
                module = node.module or ""
                result.imports.append(ExtractedImport(f"{prefix}{module}", node.lineno))
                self.generic_visit(node)

            def visit_Call(self, node: ast.Call) -> None:
                callee = CodeExtractor._python_call_name(node.func)
                if callee:
                    result.calls.append(ExtractedCall(callee, ".".join(scope) or None, node.lineno))
                self.generic_visit(node)

        Visitor().visit(tree)
        result.endpoints.extend(self._extract_endpoints(content))
        return result

    @staticmethod
    def _python_call_name(node: ast.AST) -> str | None:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            base = CodeExtractor._python_call_name(node.value)
            return f"{base}.{node.attr}" if base else node.attr
        return None

    def _extract_tree_sitter(self, path: Path, content: str, language: str) -> ExtractionResult:
        assert self._get_parser is not None
        parser = self._get_parser(language)
        source = content.encode("utf-8")
        tree = parser.parse(source)
        result = ExtractionResult(parser_backend="tree-sitter")

        symbol_types = {
            "function_definition": "function",
            "function_declaration": "function",
            "method_definition": "method",
            "method_declaration": "method",
            "class_definition": "class",
            "class_declaration": "class",
            "interface_declaration": "interface",
            "struct_specifier": "struct",
            "type_declaration": "type",
        }
        import_types = {
            "import_statement",
            "import_from_statement",
            "import_declaration",
            "using_directive",
        }
        call_types = {"call", "call_expression", "method_invocation"}

        stack = [tree.root_node]
        while stack:
            node = stack.pop()
            node_type = node.type
            if node_type in symbol_types:
                name_node = node.child_by_field_name("name")
                if name_node is not None:
                    name = source[name_node.start_byte : name_node.end_byte].decode(
                        "utf-8", errors="replace"
                    )
                    signature = (
                        source[node.start_byte : min(node.end_byte, node.start_byte + 240)]
                        .decode("utf-8", errors="replace")
                        .split("\n", 1)[0]
                    )
                    result.symbols.append(
                        ExtractedSymbol(
                            name=name,
                            qualified_name=name,
                            kind=symbol_types[node_type],
                            signature=signature,
                            line_start=node.start_point[0] + 1,
                            line_end=node.end_point[0] + 1,
                        )
                    )
            elif node_type in import_types:
                text = source[node.start_byte : node.end_byte].decode("utf-8", errors="replace")
                target = self._import_target_from_text(text)
                if target:
                    result.imports.append(ExtractedImport(target, node.start_point[0] + 1))
            elif node_type in call_types:
                function_node = node.child_by_field_name("function") or node.child_by_field_name(
                    "name"
                )
                if function_node is not None:
                    callee = source[function_node.start_byte : function_node.end_byte].decode(
                        "utf-8", errors="replace"
                    )
                    result.calls.append(ExtractedCall(callee, None, node.start_point[0] + 1))
            stack.extend(reversed(node.children))

        result.endpoints.extend(self._extract_endpoints(content))
        return result

    def _extract_generic(self, path: Path, content: str, language: str) -> ExtractionResult:
        result = ExtractionResult()
        patterns = [
            ("class", re.compile(r"^\s*(?:export\s+)?class\s+([A-Za-z_$][\w$]*)", re.M)),
            (
                "function",
                re.compile(
                    r"^\s*(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(([^)]*)\)",
                    re.M,
                ),
            ),
            (
                "function",
                re.compile(
                    r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>",
                    re.M,
                ),
            ),
            (
                "method",
                re.compile(
                    r"^\s*(?:public|private|protected|static|final|async|def|func)*\s*"
                    r"(?:[A-Za-z_$][\w$<>\[\]?]*\s+)?([A-Za-z_$][\w$]*)\s*\([^;{}]*\)\s*\{",
                    re.M,
                ),
            ),
        ]
        for kind, pattern in patterns:
            for match in pattern.finditer(content):
                name = match.group(1)
                line = content.count("\n", 0, match.start()) + 1
                signature = match.group(0).strip().split("{", 1)[0].strip()
                result.symbols.append(ExtractedSymbol(name, name, kind, signature, line, line))

        for line_number, line_text in enumerate(content.splitlines(), start=1):
            target = self._import_target_from_text(line_text)
            if target:
                result.imports.append(ExtractedImport(target, line_number))

        call_pattern = re.compile(r"\b([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*)\s*\(")
        blocked = {"if", "for", "while", "switch", "catch", "function", "class"}
        for match in call_pattern.finditer(content):
            callee = match.group(1)
            if callee not in blocked:
                result.calls.append(
                    ExtractedCall(callee, None, content.count("\n", 0, match.start()) + 1)
                )

        result.endpoints.extend(self._extract_endpoints(content))
        return result

    @staticmethod
    def _import_target_from_text(text: str) -> str | None:
        patterns = [
            r"\bfrom\s+['\"]([^'\"]+)['\"]",
            r"\bimport\s+[^;]*?\s+from\s+['\"]([^'\"]+)['\"]",
            r"\brequire\s*\(\s*['\"]([^'\"]+)['\"]\s*\)",
            r"^\s*import\s+([\w.]+)",
            r"^\s*from\s+([\w.]+)\s+import\s+",
            r"^\s*using\s+([\w.]+)",
        ]
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return match.group(1)
        return None

    @staticmethod
    def _extract_endpoints(content: str) -> list[ExtractedEndpoint]:
        endpoints: list[ExtractedEndpoint] = []
        lines = content.splitlines()
        decorator_pattern = re.compile(
            r"@(?:\w+\.)?(get|post|put|patch|delete|options|head)\(\s*['\"]([^'\"]+)['\"]"
        )
        express_pattern = re.compile(
            r"(?:app|router)\.(get|post|put|patch|delete|options|head)\(\s*['\"]([^'\"]+)['\"]"
        )
        spring_pattern = re.compile(
            r"@(Get|Post|Put|Patch|Delete|Request)Mapping\(\s*(?:value\s*=\s*)?['\"]([^'\"]+)['\"]"
        )
        pending: tuple[str, str, str, int] | None = None

        for line_number, line in enumerate(lines, start=1):
            match = decorator_pattern.search(line)
            if match:
                pending = (match.group(1).upper(), match.group(2), "fastapi/flask", line_number)
                continue
            match = spring_pattern.search(line)
            if match:
                method = match.group(1).replace("Request", "ANY").upper()
                pending = (method, match.group(2), "spring", line_number)
                continue
            match = express_pattern.search(line)
            if match:
                endpoints.append(
                    ExtractedEndpoint(
                        match.group(1).upper(), match.group(2), None, "express", line_number
                    )
                )
                continue
            if pending:
                handler_match = re.search(
                    r"(?:async\s+def|def|function|public\s+[\w<>\[\]?]+)\s+([A-Za-z_$][\w$]*)",
                    line,
                )
                if handler_match:
                    method, route, framework, endpoint_line = pending
                    endpoints.append(
                        ExtractedEndpoint(
                            method, route, handler_match.group(1), framework, endpoint_line
                        )
                    )
                    pending = None

        return endpoints
