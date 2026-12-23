"""Stateless MCP transport over the same PostgreSQL commerce operations as REST."""
import json
import logging
import asyncio
from contextlib import asynccontextmanager
from contextvars import ContextVar
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

from anyio import to_thread
from fastapi import HTTPException
from jsonschema import Draft202012Validator, FormatChecker
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from pydantic import ValidationError
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from app.api.routes_auth import current_principal
from app.api.routes_catalogue import restaurant_menu
from app.cart import cart_operation, reject, tighten
from app.cart_schemas import Constraints, Edit
from app.catalogue import Search, search
from app.checkout import place, preview
from app.config import settings
from app.db import SessionLocal
from app.worker import run_embedded
from app.models import UserProfile
from app.lifecycle import cancel, track
from app.order_schemas import PlaceRequest, PreviewRequest

contract = (Path(__file__).resolve().parents[2] / "Twiggy_Genie_Documentation_Pack_v0.1"
            / "Twiggy_Genie_Documentation" / "tools.json")
tools = {t["name"]: types.Tool(**t) for t in json.loads(contract.read_text("utf-8"))["tools"]}
server = Server("twiggy-genie")
principal_id = ContextVar("mcp_principal_id")
stage_cart = ContextVar("mcp_stage_cart", default=False)
logger = logging.getLogger(__name__)


def validator(schema):
    # Decimal arithmetic keeps paise multiples exact, e.g. 0.29 / 0.01.
    return Draft202012Validator(json.loads(json.dumps(schema), parse_float=Decimal),
                                format_checker=FormatChecker())


inputs = {name: validator(t.inputSchema) for name, t in tools.items()}
outputs = {name: validator(t.outputSchema) for name, t in tools.items()}


@server.list_tools()
async def list_tools():
    return list(tools.values())


def constrained_search(db, profile, constraints=None, **kwargs):
    filters = Search.model_validate(kwargs)
    extra = Constraints.model_validate(constraints or {})
    rules = tighten(dict(diet=profile.diet, allergens=profile.allergens,
                         max_eta_minutes=filters.max_eta_minutes or 1440), extra)
    effective = SimpleNamespace(
        city=profile.city, latitude=profile.latitude, longitude=profile.longitude,
        diet=rules["diet"], allergens=rules["allergens"],
        default_budget_paise=min(profile.default_budget_paise, int(extra.budget * 100))
        if extra.budget is not None else profile.default_budget_paise,
    )
    filters.max_eta_minutes = rules["max_eta_minutes"]
    return search(db, effective, filters, min_spice=rules.get("min_spice", 0),
                  max_spice=rules.get("max_spice", 5))


def dispatch(db, uid, name, args):
    if name in ("search_restaurants", "get_menu"):
        profile = db.get(UserProfile, uid)
        if profile is None:
            reject(404, "RESOURCE_NOT_FOUND", "Profile not found")
        if name == "search_restaurants":
            return constrained_search(db, profile, **args)
        return restaurant_menu(args["restaurant_id"], profile, db)
    if name == "add_to_cart":
        edit = Edit.model_validate(args)
        return cart_operation(db, uid, edit=edit, expected_version=edit.expected_version,
                              stage=stage_cart.get())
    if name == "view_cart":
        return cart_operation(db, uid)
    if name == "preview_order":
        return preview(db, uid, PreviewRequest.model_validate(args))
    if name == "place_order":
        return place(db, uid, PlaceRequest.model_validate(args))
    if name == "track_order":
        return track(db, uid, UUID(args["order_id"]))
    if name == "cancel_order":
        return cancel(db, uid, UUID(args["order_id"]), args.get("reason"))
    reject(422, "INVALID_ARGUMENT", "Unknown tool")


def result(data, summary):
    return types.CallToolResult(content=[types.TextContent(type="text", text=summary)],
                                structuredContent=data, isError="error" in data)


def failure(code, message):
    return {"error": {"code": code, "message": message, "details": {}}}


def invoke(name, args):
    try:
        if name not in inputs or not inputs[name].is_valid(json.loads(json.dumps(args), parse_float=Decimal)):
            reject(422, "INVALID_ARGUMENT", "Invalid tool name or arguments")
        with SessionLocal() as db:
            response = dispatch(db, principal_id.get(), name, args)
            data = response.model_dump(mode="json", exclude_none=True)
    except HTTPException as exc:
        if isinstance(exc.detail, dict):
            data = {"error": exc.detail}
        else:
            code = "RESOURCE_NOT_FOUND" if exc.status_code == 404 else "INVALID_ARGUMENT"
            data = failure(code, exc.detail)
    except ValidationError:
        data = failure("INVALID_ARGUMENT", "Invalid tool arguments")
    except Exception as exc:
        logger.error("Commerce operation failed (%s)", type(exc).__name__)
        data = failure("INTERNAL_ERROR", "Commerce operation failed")
    if name in outputs and not outputs[name].is_valid(json.loads(json.dumps(data), parse_float=Decimal)):
        logger.error("Invalid output for %s", name)
        data = failure("INTERNAL_ERROR", "Invalid commerce response")
    if "error" in data:
        return result(data, data["error"]["message"])
    if "restaurants" in data:
        summary = f"Found {len(data['restaurants'])} matching restaurants."
    elif name == "get_menu":
        summary = f"Menu contains {len(data['items'])} dishes."
    elif "status" in data:
        summary = f"Order status: {data['status']}."
    else:
        label = "Review before confirming" if name == "preview_order" else "Cart"
        summary = f"{label}: {len(data['items'])} lines, INR {data['total_paise']/100:.2f}."
    return result(data, summary)


@server.call_tool(validate_input=False)
async def call_tool(name, arguments):
    return await to_thread.run_sync(invoke, name, arguments)


@asynccontextmanager
async def lifespan(app):
    manager = StreamableHTTPSessionManager(app=server, stateless=True, json_response=True)
    async with manager.run():
        app.state.mcp = manager
        order_task = (asyncio.create_task(run_embedded(), name="embedded-order-worker")
                      if settings.run_order_worker_in_api else None)
        try:
            yield
        finally:
            if order_task is not None:
                order_task.cancel()
                try:
                    await order_task
                except asyncio.CancelledError:
                    pass


def authenticate(header):
    with SessionLocal() as db:
        return current_principal(header, db)[0].id


class CommerceEndpoint:
    async def __call__(self, scope, receive, send):
        request = Request(scope)
        origins = request.headers.getlist("origin")
        if origins and (len(origins) != 1 or origins[0] not in settings.cors_origins):
            return await JSONResponse({"error": "Forbidden origin"}, 403)(scope, receive, send)
        headers = request.headers.getlist("authorization")
        try:
            uid = await to_thread.run_sync(authenticate, headers[0] if len(headers) == 1 else None)
        except HTTPException:
            return await JSONResponse({"error": "Unauthorized"}, 401,
                                      headers={"WWW-Authenticate": "Bearer"})(scope, receive, send)
        token = principal_id.set(uid)
        stage = stage_cart.set(request.headers.get("x-stage-over-budget") == "true")
        try:
            await request.app.state.mcp.handle_request(scope, receive, send)
        finally:
            stage_cart.reset(stage)
            principal_id.reset(token)


mcp_route = Route("/mcp", CommerceEndpoint(), methods=["GET", "POST", "DELETE"])
