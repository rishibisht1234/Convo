
import asyncio
import selectors
import sys

import uvicorn


async def main():
    config = uvicorn.Config(
        "app.main:app",
        host="127.0.0.1",
        port=8000,
        workers=1,
        reload=False,
        loop="asyncio",
    )

    server = uvicorn.Server(config)
    print(
        "UVICORN EVENT LOOP:",
        type(asyncio.get_running_loop()).__name__
    )
    await server.serve()


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.run(
            main(),
            loop_factory=lambda: asyncio.SelectorEventLoop(
                selectors.SelectSelector()
            ),
        )
    else:
        asyncio.run(main())
