from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base, create_db_engine
from app.models.pricing_record import PricingRecord
from app.repositories.pricing_repository import PricingRepository
from app.services.pricing_service import _add_years


@pytest.fixture
def db_session(tmp_path):
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'repo_test.db').as_posix()}")
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session: Session = factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _build_record(subtotal: str = "1000.00") -> PricingRecord:
    now = datetime.now(timezone.utc)
    return PricingRecord(
        product_name="Hybrid Rice Seeds",
        product_category="seeds",
        customer_tier="gold",
        base_price=Decimal(subtotal),
        quantity=1,
        subtotal=Decimal(subtotal),
        discount_amount=Decimal("0.00"),
        amount_after_discounts=Decimal(subtotal),
        coupon_code=None,
        coupon_discount=Decimal("0.00"),
        taxable_amount=Decimal(subtotal),
        gst_slab_id="GST_5",
        gst_rate=Decimal("5"),
        gst_amount=Decimal("50.00"),
        final_amount=Decimal("1050.00"),
        breakdown_json='{"applied_discounts":[],"skipped_discounts":[],"applied_coupon":null,"calculation_order":["subtotal"]}',
        is_deleted=False,
        deleted_at=None,
        retention_until=_add_years(now, 7),
        created_at=now,
        updated_at=now,
    )


def test_create_soft_delete_and_restore_record(db_session):
    repo = PricingRepository(db_session)
    saved = repo.create(_build_record("1000.00"))

    assert saved.id is not None
    assert repo.get_by_id(saved.id) is not None

    archived = repo.soft_delete(saved)
    assert archived.is_deleted is True
    assert archived.deleted_at is not None

    assert repo.get_by_id(saved.id) is None
    assert repo.get_by_id(saved.id, include_deleted=True) is not None

    active_items, active_total = repo.list_records(status="active")
    archived_items, archived_total = repo.list_records(status="archived")
    all_items, all_total = repo.list_records(status="all")

    assert (len(active_items), active_total) == (0, 0)
    assert (len(archived_items), archived_total) == (1, 1)
    assert (len(all_items), all_total) == (1, 1)

    restored = repo.restore(archived)
    assert restored.is_deleted is False
    assert restored.deleted_at is None
    assert repo.get_by_id(saved.id) is not None


def test_pagination_returns_expected_slice_and_total(db_session):
    repo = PricingRepository(db_session)
    for amount in ("100.00", "200.00", "300.00"):
        repo.create(_build_record(amount))

    items, total = repo.list_records(status="active", limit=2, offset=1)

    assert total == 3
    assert len(items) == 2
    assert items[0].subtotal == Decimal("200.00")
    assert items[1].subtotal == Decimal("100.00")


def test_add_years_handles_leap_day():
    leap = datetime(2024, 2, 29, 12, 0, tzinfo=timezone.utc)
    result = _add_years(leap, 7)

    assert result == datetime(2031, 2, 28, 12, 0, tzinfo=timezone.utc)
