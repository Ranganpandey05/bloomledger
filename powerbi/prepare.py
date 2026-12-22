"""Prepare a local PBIP copy with a machine-specific Power Query path."""

import shutil
from pathlib import Path


def prepare():
    src = Path(__file__).resolve().parent
    dest = src.parent / ".local" / "powerbi"
    if dest.exists():
        raise SystemExit(
            "A prepared report already exists in .local/powerbi. Keep any edits there."
        )
    shutil.copytree(
        src, dest, ignore=shutil.ignore_patterns("*.py", ".pbi", "__pycache__")
    )
    path = dest / "Atlas.SemanticModel" / "definition" / "expressions.tmdl"
    text = path.read_text(encoding="utf-8").replace(
        r"C:\bloomledger\data", str(src.parent / "data")
    )
    path.write_text(text, encoding="utf-8")
    print(dest / "Atlas.pbip")


if __name__ == "__main__":
    prepare()
