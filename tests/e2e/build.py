"""Build the throwaway house once Home Assistant has started."""

import asyncio

import aiohttp
from house import House


async def main() -> None:
    """Build it."""
    async with aiohttp.ClientSession() as session:
        await House(session).build()
        print("The test house is ready.")


asyncio.run(main())
