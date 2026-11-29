from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]

def test_all_python_files_parse():
    files = list(ROOT.rglob("*.py"))
    assert files, "No Python files found"
    for path in files:
        if ".venv" in path.parts:
            continue
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
