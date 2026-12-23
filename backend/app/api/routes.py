from fastapi import APIRouter

from app.api.routes_auth import router as auth_router
from app.api.routes_chat import router as chat_router
from app.api.routes_cart import router as cart_router
from app.api.routes_catalogue import router as catalogue_router
from app.api.routes_health import router as health_router
from app.api.routes_orders import router as orders_router
from app.api.routes_groups import router as groups_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(chat_router)
api_router.include_router(catalogue_router)
api_router.include_router(cart_router)
api_router.include_router(orders_router)
api_router.include_router(groups_router)

