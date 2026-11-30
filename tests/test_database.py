import pytest

from ua_food_mcp.database import Food, FoodDatabase, load_default, normalize


@pytest.fixture(scope="module")
def db() -> FoodDatabase:
    return load_default()


def test_database_loads_all_foods(db):
    assert len(db.foods) == 548
    assert len({f.name for f in db.foods}) == len(db.foods), "names must be unique"


def test_normalize_ignores_case_and_apostrophes():
    assert normalize("  М'ЯСО ") == normalize("мʼясо") == normalize("м’ясо") == "мясо"


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("гречка", "Гречка"),  # plain word
        ("гречки", "Гречка"),  # other word ending
        ("БАНАН", "Банан"),  # case-insensitive
        ("олівє", "Олів'є"),  # missing apostrophe
        ("бананн", "Банан"),  # typo -> fuzzy fallback
        ("куряча грудка", "Куряча грудка"),  # several words
    ],
)
def test_search_finds_expected_food(db, query, expected):
    assert db.search(query)[0].name.startswith(expected)


def test_search_respects_category(db):
    fish = db.search("запечений", category="риба")
    assert fish and all(f.category == "Риба" for f in fish)


def test_search_unknown_returns_empty(db):
    assert db.search("абракадабра") == []
    assert db.search("   ") == []


def test_get_exact_and_fallback(db):
    assert db.get("банан").name == "Банан"
    assert db.get("гречка варена").name == "Гречка варена"
    assert db.get("абракадабра") is None


def test_for_grams_scales_per_100g():
    food = Food("Тест", kcal=200, protein=10, fat=5, carbs=30, category="X", emoji="")
    assert food.for_grams(150) == {"kcal": 300, "protein": 15, "fat": 7.5, "carbs": 45}


def test_top_sorts_by_nutrient(db):
    top = db.top("protein", category="Риба", limit=5)
    values = [f.protein for f in top]
    assert values == sorted(values, reverse=True)
    low = db.top("kcal", category="Фрукти", lowest=True, limit=3)
    assert [f.kcal for f in low] == sorted(f.kcal for f in low)


def test_top_rejects_unknown_nutrient(db):
    with pytest.raises(ValueError):
        db.top("vitamin_c")
