"""Rewrites the endpoint table in docs/API_DOCUMENTATION.md from the published API description."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARK = "<!-- endpoints: written by scripts/api_table.py -->"

spec = json.loads((ROOT / "packages/shared-types/openapi.json").read_text())
groups: dict[str, list[str]] = {}
for path, methods in spec["paths"].items():
    for method, op in methods.items():
        groups.setdefault((op.get("tags") or ["other"])[0], []).append(f"| `{method.upper()}` | `{path}` | {op.get('summary', '')} |")
body = "\n\n".join(f"### {name.capitalize()}\n\n| Method | Path | Purpose |\n|---|---|---|\n" + "\n".join(rows) for name, rows in groups.items())
doc = ROOT / "docs/API_DOCUMENTATION.md"
doc.write_text(doc.read_text().split(MARK)[0] + MARK + "\n\n" + body + "\n")
