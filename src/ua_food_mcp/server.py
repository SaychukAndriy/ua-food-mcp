"""MCP server: exposes the Ukrainian food database to AI assistants.

MCP has three building blocks, and this server uses all of them:
- tools     functions the model can call (search, calculate a meal, ...)
- resources read-only data the client can attach as context (list of categories)
- prompts   ready-made prompt templates the user can pick (plan a day of meals)
"""

from __future__ import annotations

from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from ua_food_mcp.database import Food, load_default

mcp = MCPServer(
    name="ua-food",
    instructions=(
        "Ukrainian food and nutrition database: ~550 products and dishes with calories, "
        "protein, fat and carbs per 100 g. Product names are in Ukrainian, so translate "
        "the user's words into Ukrainian before searching (e.g. 'chicken breast' -> "
        "'куряча грудка'). Use calculate_meal for any question about a portion or a meal."
    ),
)

SUPPLEMENTS_CATEGORY = "Спорт"

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)


# ---------- Output schemas (MCP sends these to the model as structured JSON) ----------


class FoodInfo(BaseModel):
    """A product with nutrition per 100 g."""

    name: str
    category: str
    emoji: str
    kcal: float
    protein: float
    fat: float
    carbs: float

    @classmethod
    def of(cls, food: Food) -> FoodInfo:
        return cls(**food.__dict__)


class MealItem(BaseModel):
    food: Annotated[str, Field(description="Food name in Ukrainian, e.g. 'Гречка варена'")]
    grams: Annotated[float, Field(gt=0, le=5000, description="Portion weight in grams")]


class MealItemResult(BaseModel):
    requested: str
    matched: str = Field(description="The database entry that was actually used")
    grams: float
    kcal: float
    protein: float
    fat: float
    carbs: float


class MealResult(BaseModel):
    items: list[MealItemResult]
    total_grams: float
    kcal: float
    protein: float
    fat: float
    carbs: float
    calories_from: dict[str, str] = Field(
        description="Share of calories from protein/fat/carbs (4/9/4 kcal per gram)"
    )
    not_found: list[str]


# ---------- Tools ----------


@mcp.tool(annotations=READ_ONLY)
def search_foods(
    query: Annotated[str, Field(description="Part of a food name in Ukrainian, e.g. 'гречка'")],
    category: Annotated[str | None, Field(description="Optional category filter, see list_categories")] = None,
    limit: Annotated[int, Field(ge=1, le=50)] = 10,
) -> list[FoodInfo]:
    """Find foods by name. Handles word endings and small typos (гречки -> Гречка)."""
    db = load_default()
    return [FoodInfo.of(f) for f in db.search(query, category=category, limit=limit)]


@mcp.tool(annotations=READ_ONLY)
def get_food(name: Annotated[str, Field(description="Food name in Ukrainian")]) -> FoodInfo:
    """Nutrition per 100 g for one food (exact name, or the closest match)."""
    food = load_default().get(name)
    if food is None:
        raise ToolError(f"No food matching '{name}'. Try search_foods with a shorter query.")
    return FoodInfo.of(food)


@mcp.tool(annotations=READ_ONLY)
def calculate_meal(items: list[MealItem]) -> MealResult:
    """Total calories, protein, fat and carbs for a meal, e.g.
    [{"food": "Гречка варена", "grams": 200}, {"food": "Куряча грудка варена", "grams": 150}]."""
    db = load_default()
    results: list[MealItemResult] = []
    not_found: list[str] = []
    for item in items:
        food = db.get(item.food)
        if food is None:
            not_found.append(item.food)
            continue
        results.append(
            MealItemResult(requested=item.food, matched=food.name, grams=item.grams, **food.for_grams(item.grams))
        )

    totals = {n: round(sum(getattr(r, n) for r in results), 1) for n in ("kcal", "protein", "fat", "carbs")}
    macro_kcal = {"protein": totals["protein"] * 4, "fat": totals["fat"] * 9, "carbs": totals["carbs"] * 4}
    macro_sum = sum(macro_kcal.values()) or 1
    return MealResult(
        items=results,
        total_grams=sum(r.grams for r in results),
        calories_from={k: f"{v / macro_sum:.0%}" for k, v in macro_kcal.items()},
        not_found=not_found,
        **totals,
    )


@mcp.tool(annotations=READ_ONLY)
def top_foods(
    nutrient: Literal["kcal", "protein", "fat", "carbs"],
    category: Annotated[str | None, Field(description="Optional category filter, see list_categories")] = None,
    lowest: Annotated[bool, Field(description="True = least of the nutrient instead of most")] = False,
    limit: Annotated[int, Field(ge=1, le=50)] = 10,
    include_supplements: Annotated[
        bool, Field(description="Include protein powders and other sport supplements (category 'Спорт')")
    ] = False,
) -> list[FoodInfo]:
    """Rank foods by a nutrient per 100 g, e.g. the most protein among fish, or the lowest-calorie fruits.
    Sport supplements are left out unless asked for, so the ranking shows real food."""
    db = load_default()
    exclude = () if include_supplements or category else (SUPPLEMENTS_CATEGORY,)
    foods = db.top(nutrient, category=category, lowest=lowest, limit=limit, exclude_categories=exclude)
    return [FoodInfo.of(f) for f in foods]


@mcp.tool(annotations=READ_ONLY)
def list_categories() -> dict[str, int]:
    """All food categories with how many foods each one has."""
    return load_default().categories


# ---------- Resource ----------


@mcp.resource("foods://categories", mime_type="application/json")
def categories_resource() -> dict[str, int]:
    """Food categories and their sizes."""
    return load_default().categories


# ---------- Prompt ----------


@mcp.prompt()
def plan_day(kcal_target: int = 2000, goal: str = "maintain weight") -> str:
    """Plan a day of Ukrainian meals that fits a calorie target."""
    return (
        f"Plan breakfast, lunch, dinner and one snack for a day of about {kcal_target} kcal. "
        f"Goal: {goal}. Use only foods from the ua-food database (search_foods, top_foods), "
        "give grams for every item, check each meal with calculate_meal, and finish with a "
        "table of the day's totals for calories, protein, fat and carbs."
    )
