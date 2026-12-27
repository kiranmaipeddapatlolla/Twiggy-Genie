
import asyncio
import os

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


async def main():
    token = os.environ.get("TWIGGY_TEST_TOKEN")

    if not token:
        print("ERROR: TWIGGY_TEST_TOKEN is missing.")
        return

    async with streamablehttp_client(
        "http://127.0.0.1:8001/mcp"
    ) as (read, write, _):

        async with ClientSession(read, write) as session:
            await session.initialize()

            result = await session.call_tool(
                "cancel_order",
                {
                    "access_token": token,
                    "order_id": 4
                }
            )

            print("\n========== CANCEL ORDER RESULT ==========")
            print(result)


if __name__ == "__main__":
    asyncio.run(main())
