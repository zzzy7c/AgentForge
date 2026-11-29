"""Private live-browser API identity; never enabled by the product API entry point."""

import os

from fastapi import FastAPI

from agentforge.api import create_app


def create_live_app() -> FastAPI:
    identity = os.environ["AGENTFORGE_LIVE_INSTANCE_ID"]
    app = create_app()

    @app.get("/__fixture/identity")
    def instance_identity() -> dict[str, str | int]:
        return {"instance": identity, "pid": os.getpid()}

    return app
