"""Aggregates all version-1 routers under ``/api/v1``."""

from fastapi import APIRouter

from rcad_tools.presentation.api.v1.items.router import router as items_router

router = APIRouter(prefix="/api/v1")
router.include_router(items_router)
