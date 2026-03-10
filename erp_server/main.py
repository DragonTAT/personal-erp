import sys
import pkgutil
import importlib
import inspect

from mcp.server.fastmcp import FastMCP

import erp_server.modules as modules_pkg
from erp_server.modules.base import BaseModule

app = FastMCP("personal-erp", host="127.0.0.1", port=8765)


def discover_modules() -> list[BaseModule]:
    found = []
    for _, name, is_pkg in pkgutil.iter_modules(modules_pkg.__path__):
        if not is_pkg or name == "base":
            continue
        mod = importlib.import_module(f"erp_server.modules.{name}")
        for _, cls in inspect.getmembers(mod, inspect.isclass):
            if issubclass(cls, BaseModule) and cls is not BaseModule:
                found.append(cls())
    return found


def setup() -> None:
    modules = discover_modules()
    for module in modules:
        module.register(app)


setup()

if __name__ == "__main__":
    if "--http" in sys.argv:
        import uvicorn
        uvicorn.run(
            app.sse_app(),
            host="127.0.0.1",
            port=8765,
            ssl_keyfile="certs/127.0.0.1+1-key.pem",
            ssl_certfile="certs/127.0.0.1+1.pem",
        )
    else:
        app.run(transport="stdio")
