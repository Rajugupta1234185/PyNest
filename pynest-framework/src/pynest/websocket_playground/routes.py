"""FastAPI routes and static asset mounting for the WebSocket Playground."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from pynest.core.exceptions import ModuleDefinitionException
from pynest.core.websocket import WebSocketGatewayManager


_STATIC_DIRECTORY = Path(__file__).with_name("static")


def register_websocket_playground(
    app: FastAPI,
    *,
    gateway_manager: WebSocketGatewayManager,
    path: str,
) -> None:
    """Register routes only when the application explicitly enables them."""
    conflicting_paths = [
        gateway_path
        for gateway_path in gateway_manager.gateway_paths
        if _paths_overlap(path, gateway_path)
    ]
    if conflicting_paths:
        raise ModuleDefinitionException(
            "WebSocket Playground path overlaps a registered WebSocket "
            f"gateway: {conflicting_paths[0]}"
        )

    if not (_STATIC_DIRECTORY / "index.html").is_file():
        raise ModuleDefinitionException(
            "WebSocket Playground static assets are missing from the install."
        )

    async def redirect_to_playground():
        return RedirectResponse(f"{path}/", status_code=307)

    async def serve_index():
        return FileResponse(
            _STATIC_DIRECTORY / "index.html",
            media_type="text/html",
            headers={"Cache-Control": "no-cache"},
        )

    async def gateway_metadata():
        return JSONResponse(gateway_manager.playground_metadata)

    app.add_api_route(
        path,
        redirect_to_playground,
        methods=["GET"],
        include_in_schema=False,
        name="pynest_websocket_playground_redirect",
    )
    app.add_api_route(
        f"{path}/",
        serve_index,
        methods=["GET"],
        include_in_schema=False,
        name="pynest_websocket_playground_index",
    )
    app.add_api_route(
        f"{path}/api/gateways",
        gateway_metadata,
        methods=["GET"],
        include_in_schema=False,
        name="pynest_websocket_playground_metadata",
    )
    app.mount(
        f"{path}/assets",
        StaticFiles(directory=_STATIC_DIRECTORY),
        name="pynest_websocket_playground_assets",
    )


def _paths_overlap(left: str, right: str) -> bool:
    return left == right or left.startswith(f"{right}/") or right.startswith(
        f"{left}/"
    )
