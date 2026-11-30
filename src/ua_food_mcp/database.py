"""Loading and searching the Ukrainian food database.

This module knows nothing about MCP: it is plain Python, so it is easy to test
and could be reused in a CLI, a bot or a web API.
"""

from __future__ import annotations

import difflib
import json
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources

NUTRIENTS = ("kcal", "protein", "fat", "carbs")

# Ukrainian text uses several apostrophe characters (М'ясо, М’ясо, Мʼясо), and people
# often skip it entirely (мясо). We drop them all so every spelling matches.
_APOSTROPHES = str.maketrans("", "", "'’ʼ`‘")


def normalize(text: str) -> str:
    """Lowercase, drop apostrophes and collapse whitespace."""
    return " ".join(text.lower().translate(_APOSTROPHES).split())


def _stem(word: str) -> str:
    """A very rough Ukrainian stem: drop the ending so 'гречки' matches 'гречка'."""
    return word[: max(3, len(word) - 2)] if len(word) > 4 else word


@dataclass(frozen=True)
class Food:
    """One product. Nutrition values are per 100 g."""

    name: str
    kcal: float
    protein: float
    fat: float
    carbs: float
    category: str
    emoji: str

    def for_grams(self, grams: float) -> dict[str, float]:
        """Nutrition for a given portion size."""
        k = grams / 100
        return {n: round(getattr(self, n) * k, 1) for n in NUTRIENTS}


class FoodDatabase:
    def __init__(self, foods: list[Food]):
        self.foods = foods
        self._by_name = {normalize(f.name): f for f in foods}

    @classmethod
    def from_json(cls, raw: str) -> FoodDatabase:
        return cls([Food(**item) for item in json.loads(raw)])

    @property
    def categories(self) -> dict[str, int]:
        """Category name -> number of foods in it."""
        counts: dict[str, int] = {}
        for f in self.foods:
            counts[f.category] = counts.get(f.category, 0) + 1
        return dict(sorted(counts.items(), key=lambda kv: -kv[1]))

    def find_category(self, category: str) -> str | None:
        """Case- and apostrophe-insensitive category lookup."""
        wanted = normalize(category)
        return next((c for c in self.categories if normalize(c) == wanted), None)

    def get(self, name: str) -> Food | None:
        """Exact match by name (ignoring case), otherwise the best search hit."""
        exact = self._by_name.get(normalize(name))
        if exact:
            return exact
        hits = self.search(name, limit=1)
        return hits[0] if hits else None

    def search(self, query: str, category: str | None = None, limit: int = 10) -> list[Food]:
        """Rank foods by how well their name matches the query."""
        q = normalize(query)
        if not q:
            return []
        stems = [_stem(w) for w in q.split()]
        pool = self.foods
        if category:
            cat = self.find_category(category)
            pool = [f for f in pool if f.category == cat] if cat else []

        scored: list[tuple[float, Food]] = []
        for food in pool:
            score = self._score(q, stems, normalize(food.name))
            if score > 0:
                scored.append((score, food))

        # Nothing matched by words: fall back to fuzzy matching to survive typos.
        if not scored:
            names = {normalize(f.name): f for f in pool}
            for name in difflib.get_close_matches(q, names, n=limit, cutoff=0.6):
                scored.append((difflib.SequenceMatcher(None, q, name).ratio(), names[name]))

        # Best score first; among equals prefer shorter (more generic) names.
        scored.sort(key=lambda sf: (-sf[0], len(sf[1].name)))
        return [f for _, f in scored[:limit]]

    @staticmethod
    def _score(query: str, stems: list[str], name: str) -> float:
        if name == query:
            return 100
        if name.startswith(query):
            return 80
        words = name.split()
        matched = sum(any(w.startswith(s) for w in words) for s in stems)
        if matched == 0:
            return 30 if query in name else 0
        score = 60 * matched / len(stems)
        if words[0].startswith(stems[0]):
            score += 10  # "гречка" should rank "Гречка варена" above "Борошно гречане"
        return score

    def top(
        self,
        nutrient: str,
        category: str | None = None,
        lowest: bool = False,
        limit: int = 10,
        exclude_categories: tuple[str, ...] = (),
    ) -> list[Food]:
        """Foods with the most (or least) of a nutrient per 100 g."""
        if nutrient not in NUTRIENTS:
            raise ValueError(f"nutrient must be one of {NUTRIENTS}")
        pool = self.foods
        if category:
            cat = self.find_category(category)
            pool = [f for f in pool if f.category == cat] if cat else []
        excluded = {normalize(c) for c in exclude_categories}
        pool = [f for f in pool if normalize(f.category) not in excluded]
        return sorted(pool, key=lambda f: getattr(f, nutrient), reverse=not lowest)[:limit]


@lru_cache(maxsize=1)
def load_default() -> FoodDatabase:
    """The bundled database (src/ua_food_mcp/data/foods.json), loaded once."""
    raw = resources.files("ua_food_mcp").joinpath("data/foods.json").read_text(encoding="utf-8")
    return FoodDatabase.from_json(raw)
