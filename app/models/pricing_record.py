from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class PricingRecord(Base):
    """Persistent pricing calculation record with soft-delete and retention metadata."""

    __tablename__ = "pricing_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reference_id: Mapped[str] = mapped_column(
        String(36),
        unique=True,
        index=True,
        nullable=False,
        default=lambda: str(uuid4()),
    )
    product_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    product_category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    customer_tier: Mapped[str | None] = mapped_column(String(100), nullable=True)

    base_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    amount_after_discounts: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
    )
    coupon_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    coupon_discount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    taxable_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    gst_slab_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    gst_rate: Mapped[Decimal] = mapped_column(Numeric(7, 4), nullable=False)
    gst_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    final_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)

    breakdown_json: Mapped[str] = mapped_column(Text, nullable=False)

    is_deleted: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        index=True,
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    retention_until: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
    )
