"""API v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1 import auth, health, payments, receipts, rooms, webhooks

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(rooms.router)
api_v1_router.include_router(receipts.router)
api_v1_router.include_router(payments.router)
api_v1_router.include_router(webhooks.router)
