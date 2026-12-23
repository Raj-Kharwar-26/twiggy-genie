from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import api_router
from app.config import settings
from app.commerce_mcp import lifespan, mcp_route

app = FastAPI(
    lifespan=lifespan,
    title="Twiggy Genie API",
    version="0.1.0",
    description="Backend foundation for Twiggy Genie commerce and MCP services.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Stage-Over-Budget",
                   "MCP-Protocol-Version", "MCP-Session-Id", "Last-Event-ID"],
)
app.include_router(api_router)
app.router.routes.append(mcp_route)


@app.exception_handler(StarletteHTTPException)
async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    if isinstance(exc.detail, dict) and "code" in exc.detail:
        return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})
    codes = {
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "RESOURCE_NOT_FOUND",
        409: "STATE_CONFLICT",
        422: "INVALID_ARGUMENT",
        429: "RATE_LIMITED",
    }
    message = exc.detail if isinstance(exc.detail, str) else "Request failed"
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": codes.get(exc.status_code, "REQUEST_FAILED"),
                "message": message,
                "details": {},
            }
        },
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    issues = [
        {"field": ".".join(str(part) for part in error["loc"]), "message": error["msg"]}
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "INVALID_ARGUMENT",
                "message": "Request validation failed",
                "details": {"issues": issues},
            }
        },
    )

