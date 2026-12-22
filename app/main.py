from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import router as pricing_router
from app.core.database import init_db
from app.core.exceptions import PricingError
from app.schemas.pricing import ErrorDetail, ErrorResponse


def _error_json_response(
    *,
    status_code: int,
    code: str,
    message: str,
    details: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    payload = ErrorResponse(
        error=ErrorDetail(code=code, message=message, details=details)
    )
    return JSONResponse(
        status_code=status_code,
        content=payload.model_dump(mode="json"),
    )


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


app = FastAPI(
    title="Agriculture Pricing Engine",
    description=(
        "A configuration-driven pricing engine for agricultural products "
        "supporting Decimal calculations, discounts, coupons, GST slabs, "
        "and soft-deletable pricing records."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


@app.exception_handler(PricingError)
async def handle_pricing_error(
    _: Request,
    exc: PricingError,
) -> JSONResponse:
    return _error_json_response(
        status_code=exc.status_code,
        code=exc.code,
        message=exc.message,
        details=exc.details,
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(
    _: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    details = [
        {
            "loc": [str(part) for part in err.get("loc", ())],
            "message": str(err.get("msg", "Invalid value.")),
            "type": str(err.get("type", "value_error")),
        }
        for err in exc.errors()
    ]
    return _error_json_response(
        status_code=422,
        code="validation_error",
        message="Request validation failed.",
        details=details,
    )


@app.exception_handler(StarletteHTTPException)
async def handle_http_exception(
    _: Request,
    exc: StarletteHTTPException,
) -> JSONResponse:
    return _error_json_response(
        status_code=exc.status_code,
        code="http_error",
        message=str(exc.detail),
    )


@app.exception_handler(Exception)
async def handle_unexpected_error(
    _: Request,
    __: Exception,
) -> JSONResponse:
    return _error_json_response(
        status_code=500,
        code="internal_server_error",
        message="An unexpected internal server error occurred.",
    )


app.include_router(pricing_router)


@app.get("/", tags=["Health"])
def root() -> dict[str, str]:
    return {
        "message": "Agriculture Pricing Engine API is running!",
        "status": "success",
    }


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {
        "status": "healthy",
    }
