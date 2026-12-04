"""Every public function in src/ cites a requirement ID in its docstring (R9.3, constitution Art. 9.3)."""
from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_public_functions_cite_requirements():
    missing = []
    for path in list((ROOT / "src").glob("*.py")) + [ROOT / "run_all.py"]:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                doc = ast.get_docstring(node) or ""
                if not re.search(r"\bR\d+(\.\d+)?", doc):
                    missing.append(f"{path.name}:{node.name}")
    assert missing == []
