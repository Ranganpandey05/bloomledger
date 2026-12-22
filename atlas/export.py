"""Publish only the generated demo snapshot for the offline evidence page."""

import json
from atlas.data import ROOT, load
from atlas.engine import analyze, simulate


def main():
    d, c = load()
    data = analyze(d, c)
    print(data["models"], data["replay"])
    for name, value in [
        ("evidence", data),
        ("scenario", simulate(d, c, "6", 500, 1.25, 7, 0.3)),
    ]:
        (ROOT / "reports" / (name + ".json")).write_text(
            json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
