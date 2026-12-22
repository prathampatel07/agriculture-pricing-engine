from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.pricing_record import PricingRecord


class PricingRepository:
    """Data-access layer for persistent PricingRecord entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, record: PricingRecord) -> PricingRecord:
        self._session.add(record)
        self._session.commit()
        self._session.refresh(record)
        return record

    def get_by_id(
        self,
        record_id: int,
        *,
        include_deleted: bool = False,
    ) -> PricingRecord | None:
        stmt = select(PricingRecord).where(PricingRecord.id == record_id)
        if not include_deleted:
            stmt = stmt.where(PricingRecord.is_deleted.is_(False))
        return self._session.scalars(stmt).first()

    def list_records(
        self,
        *,
        status: str = "active",
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[PricingRecord], int]:
        stmt = select(PricingRecord)
        count_stmt = select(func.count()).select_from(PricingRecord)

        if status == "active":
            stmt = stmt.where(PricingRecord.is_deleted.is_(False))
            count_stmt = count_stmt.where(PricingRecord.is_deleted.is_(False))
        elif status == "archived":
            stmt = stmt.where(PricingRecord.is_deleted.is_(True))
            count_stmt = count_stmt.where(PricingRecord.is_deleted.is_(True))

        stmt = (
            stmt.order_by(PricingRecord.created_at.desc(), PricingRecord.id.desc())
            .limit(limit)
            .offset(offset)
        )

        items = list(self._session.scalars(stmt).all())
        total = int(self._session.scalar(count_stmt) or 0)
        return (items, total)

    def soft_delete(self, record: PricingRecord) -> PricingRecord:
        now = datetime.now(timezone.utc)
        record.is_deleted = True
        record.deleted_at = now
        record.updated_at = now
        self._session.commit()
        self._session.refresh(record)
        return record

    def restore(self, record: PricingRecord) -> PricingRecord:
        now = datetime.now(timezone.utc)
        record.is_deleted = False
        record.deleted_at = None
        record.updated_at = now
        self._session.commit()
        self._session.refresh(record)
        return record
