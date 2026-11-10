"""Run the pinned native app with Uvicorn; local stop file allows graceful Windows teardown."""
import asyncio
import os
from pathlib import Path
import uvicorn


async def main():
    home = Path(os.environ["GUARDRAIL_GATEWAY_HOME"])
    server = uvicorn.Server(uvicorn.Config("gateway_demo.edge:app", host="127.0.0.1",
                            port=int(os.environ["GATEWAY_PORT"]), access_log=False, log_level="warning",
                            timeout_graceful_shutdown=5))
    async def stop_watcher():
        announced = False
        while not server.should_exit:
            if server.started and not announced:
                from gateway_demo.edge import native_app
                from gateway_demo.events import emit
                emit("server_started", routes=[dict(path=route.path, methods=sorted(route.methods or []))
                     for route in native_app.routes if hasattr(route, "methods")])
                announced = True
            if (home / "stop").exists():
                server.should_exit = True
                return
            await asyncio.sleep(.1)
    watcher = asyncio.create_task(stop_watcher())
    try:
        await server.serve()
    finally:
        watcher.cancel()
        from deerflow.sandbox import sandbox_provider
        from gateway_demo.tools import clear_demo_cache
        from gateway_demo.events import emit
        clear_demo_cache()
        emit("server_shutdown", provider_cleared=sandbox_provider._default_sandbox_provider is None)


if __name__ == "__main__":
    asyncio.run(main())
