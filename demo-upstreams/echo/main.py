from __future__ import annotations

import asyncio
import os

from fastapi import FastAPI, Request

SERVICE_NAME = os.getenv("SERVICE_NAME", "demo-service")
ARTIFICIAL_DELAY_MS = int(os.getenv("ARTIFICIAL_DELAY_MS", "0"))

app = FastAPI(title=SERVICE_NAME)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok", "service": SERVICE_NAME}


@app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def echo(path: str, request: Request) -> dict[str, object]:
    if ARTIFICIAL_DELAY_MS > 0:
        await asyncio.sleep(ARTIFICIAL_DELAY_MS / 1000)
    return {
        "service": SERVICE_NAME,
        "method": request.method,
        "path": f"/{path}",
        "query": str(request.url.query),
    }

