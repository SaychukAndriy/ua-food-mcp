"""Convert ApriGoal's Dart food database into src/ua_food_mcp/data/foods.json.

ApriGoal (a Flutter app) keeps its Ukrainian food database as Dart code:

    UaFoodEntry('Яйце куряче варене', 155, 13.0, 11.0, 1.1, 'Яйця', '🥚'),

This script pulls every entry out with a regular expression and saves it as JSON,
so the MCP server can use the same data without depending on the Flutter project.

Usage:
    uv run python scripts/convert_dart_to_json.py path/to/catalog.part.dart path/to/extras.part.dart
"""

import json
import re
import sys
from pathlib import Path

# A Dart string literal: any chars except a quote or backslash, or an escaped char (\').
_DART_STR = r"'((?:[^'\\]|\\.)*)'"
_NUM = r"([\d.]+)"

PATTERN = re.compile(
    rf"UaFoodEntry\(\s*{_DART_STR},\s*{_NUM},\s*{_NUM},\s*{_NUM},\s*{_NUM},"
    rf"\s*{_DART_STR},\s*'([^']*)'\s*\)"
)

OUTPUT = Path(__file__).resolve().parent.parent / "src" / "ua_food_mcp" / "data" / "foods.json"


def _unescape(s: str) -> str:
    return s.replace("\\'", "'")


def parse(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    return [
        {
            "name": _unescape(name),
            "kcal": float(kcal),
            "protein": float(protein),
            "fat": float(fat),
            "carbs": float(carbs),
            "category": _unescape(category),
            "emoji": emoji,
        }
        for name, kcal, protein, fat, carbs, category, emoji in PATTERN.findall(text)
    ]


def main(paths: list[str]) -> None:
    if not paths:
        sys.exit(__doc__)
    foods: list[dict] = []
    for p in paths:
        foods += parse(Path(p))

    names = [f["name"] for f in foods]
    duplicates = {n for n in names if names.count(n) > 1}
    if duplicates:
        print(f"Warning: duplicate names: {sorted(duplicates)}")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(foods, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {len(foods)} foods to {OUTPUT}")


if __name__ == "__main__":
    main(sys.argv[1:])
