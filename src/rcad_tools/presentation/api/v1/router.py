"""Aggregates all version-1 routers under ``/api/v1``."""

from fastapi import APIRouter

from rcad_tools.presentation.api.v1.items.router import router as items_router
from rcad_tools.presentation.api.v1.lotto.router import router as lotto_router

router = APIRouter(prefix="/api/v1")
router.include_router(items_router)
router.include_router(lotto_router)
