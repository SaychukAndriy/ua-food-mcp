"""Talk to the server the same way Claude Desktop does: through an MCP client."""

import pytest
from mcp import Client

from ua_food_mcp.server import mcp

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def test_lists_all_tools():
    async with Client(mcp) as client:
        tools = {t.name for t in (await client.list_tools()).tools}
    assert tools == {"search_foods", "get_food", "calculate_meal", "top_foods", "list_categories"}


async def test_calculate_meal():
    async with Client(mcp) as client:
        result = await client.call_tool(
            "calculate_meal",
            {
                "items": [
                    {"food": "Гречка варена", "grams": 200},
                    {"food": "Куряча грудка варена", "grams": 150},
                    {"food": "абракадабра", "grams": 50},
                ]
            },
        )
    data = result.structured_content
    assert not result.is_error
    assert [i["matched"] for i in data["items"]] == ["Гречка варена", "Куряча грудка варена"]
    assert data["not_found"] == ["абракадабра"]
    assert data["total_grams"] == 350
    assert data["kcal"] == pytest.approx(sum(i["kcal"] for i in data["items"]), abs=0.2)


async def test_get_food_unknown_is_a_tool_error():
    async with Client(mcp) as client:
        result = await client.call_tool("get_food", {"name": "абракадабра"})
    assert result.is_error
    assert "search_foods" in result.content[0].text


async def test_rejects_negative_grams():
    async with Client(mcp) as client:
        result = await client.call_tool("calculate_meal", {"items": [{"food": "Банан", "grams": -5}]})
    assert result.is_error


async def test_categories_resource_and_prompt():
    async with Client(mcp) as client:
        resource = await client.read_resource("foods://categories")
        prompt = await client.get_prompt("plan_day", {"kcal_target": "1800"})
    assert "Риба" in resource.contents[0].text
    assert "1800 kcal" in prompt.messages[0].content.text


async def test_top_foods_skips_supplements_by_default():
    async with Client(mcp) as client:
        default = await client.call_tool("top_foods", {"nutrient": "protein", "limit": 5})
        with_sport = await client.call_tool(
            "top_foods", {"nutrient": "protein", "limit": 5, "include_supplements": True}
        )
    assert all(f["category"] != "Спорт" for f in default.structured_content["result"])
    assert with_sport.structured_content["result"][0]["category"] == "Спорт"
