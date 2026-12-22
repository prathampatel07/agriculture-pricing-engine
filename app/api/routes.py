from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.pricing import (
    ErrorResponse,
    PricingCalculationRequest,
    PricingCalculationResponse,
    PricingConfigResponse,
    PricingRecordListResponse,
    PricingRecordResponse,
)
from app.services.pricing_service import PricingService, get_pricing_service

router = APIRouter(prefix="/api/v1", tags=["Pricing"])


@router.get(
    "/config",
    response_model=PricingConfigResponse,
    responses={500: {"model": ErrorResponse}},
    summary="Get active pricing configuration",
)
def get_pricing_configuration(
    service: PricingService = Depends(get_pricing_service),
) -> PricingConfigResponse:
    """Return the validated discount rules, coupon rules, GST slabs, and order."""

    return service.get_config()


@router.post(
    "/pricing/calculate",
    response_model=PricingCalculationResponse,
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
    summary="Calculate final product pricing",
)
def calculate_pricing(
    request: PricingCalculationRequest,
    db: Session = Depends(get_db),
    service: PricingService = Depends(get_pricing_service),
) -> PricingCalculationResponse:
    """Execute the pricing engine and optionally persist the pricing record."""

    return service.calculate_price(request, db=db)


@router.get(
    "/pricing/records",
    response_model=PricingRecordListResponse,
    responses={422: {"model": ErrorResponse}},
    summary="List persisted pricing records",
)
def list_pricing_records(
    status: Literal["active", "archived", "all"] = Query(
        default="active",
        description="Filter records by active, archived (soft-deleted), or all.",
    ),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    service: PricingService = Depends(get_pricing_service),
) -> PricingRecordListResponse:
    """List persisted pricing records with pagination and archive filtering."""

    return service.list_records(db, status=status, limit=limit, offset=offset)


@router.get(
    "/pricing/records/{record_id}",
    response_model=PricingRecordResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get a pricing record by ID",
)
def get_pricing_record(
    record_id: int,
    include_deleted: bool = Query(
        default=False,
        description="Include soft-deleted (archived) records in the lookup.",
    ),
    db: Session = Depends(get_db),
    service: PricingService = Depends(get_pricing_service),
) -> PricingRecordResponse:
    """Retrieve a single persisted pricing calculation breakdown."""

    return service.get_record(
        record_id,
        db,
        include_deleted=include_deleted,
    )


@router.delete(
    "/pricing/records/{record_id}",
    response_model=PricingRecordResponse,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Soft-delete (archive) a pricing record",
)
def archive_pricing_record(
    record_id: int,
    db: Session = Depends(get_db),
    service: PricingService = Depends(get_pricing_service),
) -> PricingRecordResponse:
    """Soft-delete an active pricing record while preserving it for retention."""

    return service.soft_delete_record(record_id, db)


@router.post(
    "/pricing/records/{record_id}/restore",
    response_model=PricingRecordResponse,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Restore a soft-deleted pricing record",
)
def restore_pricing_record(
    record_id: int,
    db: Session = Depends(get_db),
    service: PricingService = Depends(get_pricing_service),
) -> PricingRecordResponse:
    """Restore an archived pricing record back to active status."""

    return service.restore_record(record_id, db)
