from __future__ import annotations

from typing import Any

from fastapi import APIRouter

router = APIRouter(tags=["Meta"])


@router.get("/", summary="API root", description="Returns basic API information.")
def root() -> dict[str, Any]:
    return {
        "message": "Emergency management agent API",
        "block": 6,
        "blocks": [1, 2, 3, 4, 5, 6],
    }


@router.get(
    "/health",
    summary="Health check",
    description="Reports whether the API process is running.",
)
def health() -> dict[str, Any]:
    return {"status": "ok"}
