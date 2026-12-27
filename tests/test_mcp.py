
import asyncio
import os
import json

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


def print_result(title, result):
    print(f"\n========== {title} ==========")

    data = None

    for content in result.content:
        if hasattr(content, "text"):
            try:
                data = json.loads(content.text)
                print(json.dumps(data, indent=4))
            except json.JSONDecodeError:
                print(content.text)

    if result.isError:
        print("Tool returned an error.")

    return data


async def main():

    url = "http://127.0.0.1:8001/mcp"

    access_token = os.getenv("TWIGGY_TEST_TOKEN")

    if not access_token:
        print("ERROR: Please set TWIGGY_TEST_TOKEN first.")
        return

    async with streamablehttp_client(url) as (
        read_stream, write_stream, _
    ):

        async with ClientSession(
            read_stream, write_stream
        ) as session:

            await session.initialize()

            # =================================
            # CHECK ALL NINE MCP TOOLS
            # =================================

            tools = await session.list_tools()

            print("\n========== AVAILABLE MCP TOOLS ==========")

            expected_tools = {
                "search_restaurants",
                "get_menu",
                "search_dishes",
                "add_to_cart",
                "view_cart",
                "preview_order",
                "place_order",
                "track_order",
                "cancel_order"
            }

            actual_tools = {tool.name for tool in tools.tools}

            for tool in tools.tools:
                print("-", tool.name)

            print("\nTotal tools found:", len(actual_tools))

            missing_tools = expected_tools - actual_tools

            if missing_tools:
                print("\nMISSING TOOLS:", missing_tools)
                print("Please check your MCP server code.")
                return

            print("\nSUCCESS: All nine MCP tools are registered!")

            # =================================
            # TOOL 1: SEARCH RESTAURANTS
            # =================================

            result = await session.call_tool(
                "search_restaurants",
                {
                    "city": "Bengaluru"
                }
            )

            print_result(
                "TOOL 1: SEARCH RESTAURANTS",
                result
            )

            # =================================
            # TOOL 2: GET MENU
            # =================================

            result = await session.call_tool(
                "get_menu",
                {
                    "restaurant_id": "R001"
                }
            )

            print_result(
                "TOOL 2: GET MENU",
                result
            )

            # =================================
            # TOOL 3: SEARCH DISHES
            # =================================

            result = await session.call_tool(
                "search_dishes",
                {
                    "city": "Bengaluru",
                    "veg_type": "veg",
                    "max_price": 300,
                    "max_spice": 5
                }
            )

            print_result(
                "TOOL 3: SEARCH DISHES",
                result
            )

            # =================================
            # TOOL 4: ADD TO CART
            # =================================

            result = await session.call_tool(
                "add_to_cart",
                {
                    "access_token": access_token,
                    "dish_id": "D0001",
                    "quantity": 1
                }
            )

            print_result(
                "TOOL 4: ADD TO CART",
                result
            )

            # =================================
            # TOOL 5: VIEW CART
            # =================================

            result = await session.call_tool(
                "view_cart",
                {
                    "access_token": access_token
                }
            )

            print_result(
                "TOOL 5: VIEW CART",
                result
            )

            # =================================
            # TOOL 6: PREVIEW ORDER
            # =================================

            preview_result = await session.call_tool(
                "preview_order",
                {
                    "access_token": access_token
                }
            )

            preview_data = print_result(
                "TOOL 6: PREVIEW ORDER",
                preview_result
            )

            if preview_result.isError:
                print("\nPreview failed. Cannot continue.")
                return

            if not isinstance(preview_data, dict):
                print("\nPreview failed. Check the response.")
                return

            confirmation_id = preview_data.get(
                "confirmation_id"
            )

            if not confirmation_id:
                print("\nNo confirmation ID received.")
                print("Check whether the preview returned an error.")
                return

            print("\nConfirmation ID received successfully.")

            # =================================
            # TOOL 7: PLACE ORDER
            # =================================

            print("\n========== TOOL 7: PLACE ORDER ==========")

            choice = input(
                "Do you want to place this order? "
                "Type YES to confirm: "
            ).strip()

            if choice.upper() != "YES":
                print("Order placement skipped.")
                print("No order was created by this test.")
                return

            place_result = await session.call_tool(
                "place_order",
                {
                    "access_token": access_token,
                    "confirmation_id": confirmation_id
                }
            )

            place_data = print_result(
                "TOOL 7: PLACE ORDER",
                place_result
            )

            if place_result.isError:
                print("Place order failed.")
                return

            if not isinstance(place_data, dict):
                print("Could not read the place-order response.")
                return

            order_id = place_data.get("order_id")

            if not order_id:
                print("No order ID received.")
                print("Check the place-order response.")
                return

            print("\nOrder ID:", order_id)

            # =================================
            # TOOL 8: TRACK ORDER
            # =================================

            track_result = await session.call_tool(
                "track_order",
                {
                    "access_token": access_token,
                    "order_id": order_id
                }
            )

            print_result(
                "TOOL 8: TRACK ORDER",
                track_result
            )

            # =================================
            # TOOL 9: CANCEL ORDER
            # =================================

            print("\n========== TOOL 9: CANCEL ORDER ==========")

            cancel_choice = input(
                "Do you want to cancel this order? "
                "Type YES to confirm: "
            ).strip()

            if cancel_choice.upper() == "YES":

                cancel_result = await session.call_tool(
                    "cancel_order",
                    {
                        "access_token": access_token,
                        "order_id": order_id
                    }
                )

                print_result(
                    "TOOL 9: CANCEL ORDER",
                    cancel_result
                )

            else:
                print("Order cancellation skipped.")

            print("\n========== ALL MCP TESTS COMPLETED ==========")


if __name__ == "__main__":
    asyncio.run(main())
