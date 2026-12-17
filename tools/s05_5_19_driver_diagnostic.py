print("SCRIPT_BEGIN", flush=True)
import asyncio
import subprocess
import time

from playwright.async_api import async_playwright


async def main():
    print("ASYNC_BEGIN", flush=True)
    started = time.monotonic()
    try:
        playwright = await asyncio.wait_for(async_playwright().start(), 5)
        print(f"ASYNC_OK {time.monotonic() - started:.3f}s", flush=True)
        await playwright.stop()
    except BaseException as exc:
        print(f"ASYNC_ERR {type(exc).__name__}: {exc} {time.monotonic() - started:.3f}s", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
