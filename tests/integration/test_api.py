from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, create_db_engine, get_db
from app.main import app
from app.services.pricing_service import PricingService, get_pricing_service

SAMPLE_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "sample_pricing_rules.json"


@pytest.fixture
def client_factory(tmp_path):
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'api_test.db').as_posix()}")
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    def build_client(config_path: Path = SAMPLE_CONFIG_PATH) -> TestClient:
        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_pricing_service] = lambda: PricingService(
            config_path=config_path
        )
        return TestClient(app)

    try:
        yield build_client
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_root_and_health_endpoints(client_factory):
    with client_factory() as client:
        root_resp = client.get("/")
        health_resp = client.get("/health")

    assert root_resp.status_code == 200
    assert root_resp.json() == {
        "message": "Agriculture Pricing Engine API is running!",
        "status": "success",
    }
    assert health_resp.status_code == 200
    assert health_resp.json() == {"status": "healthy"}


def test_openapi_documents_all_expected_routes(client_factory):
    with client_factory() as client:
        resp = client.get("/openapi.json")

    assert resp.status_code == 200
    paths = resp.json()["paths"]
    for expected in (
        "/",
        "/health",
        "/api/v1/config",
        "/api/v1/pricing/calculate",
        "/api/v1/pricing/records",
        "/api/v1/pricing/records/{record_id}",
        "/api/v1/pricing/records/{record_id}/restore",
    ):
        assert expected in paths


def test_get_config_endpoint(client_factory):
    with client_factory(SAMPLE_CONFIG_PATH) as client:
        resp = client.get("/api/v1/config")

    assert resp.status_code == 200
    data = resp.json()
    assert data["schema_version"] == 1
    assert data["config_source"] == "sample_pricing_rules.json"
    assert len(data["discount_rules"]) == 5
    assert len(data["coupon_rules"]) == 3
    assert len(data["gst_slabs"]) == 4
    assert "final_payable_amount" in data["calculation_order"]


def test_get_config_returns_500_for_missing_file(client_factory, tmp_path):
    missing = tmp_path / "does_not_exist.json"
    with client_factory(missing) as client:
        resp = client.get("/api/v1/config")

    assert resp.status_code == 500
    body = resp.json()
    assert body["status"] == "error"
    assert body["error"]["code"] == "configuration_error"


def test_calculate_pricing_with_default_empty_config(client_factory):
    default_config = (
        Path(__file__).resolve().parents[2] / "config" / "pricing_rules.json"
    )
    with client_factory(default_config) as client:
        resp = client.post(
            "/api/v1/pricing/calculate",
            json={"base_price": "125.50", "quantity": 4, "persist": False},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["subtotal"] == "502.00"
    assert body["discount_amount"] == "0.00"
    assert body["coupon_discount"] == "0.00"
    assert body["gst_amount"] == "0.00"
    assert body["final_amount"] == "502.00"
    assert body["persisted"] is False
    assert body["record_id"] is None


def test_calculate_pricing_applies_discounts_coupon_gst_and_persists(client_factory):
    with client_factory(SAMPLE_CONFIG_PATH) as client:
        resp = client.post(
            "/api/v1/pricing/calculate",
            json={
                "product_name": "Organic Wheat Seeds",
                "product_category": "seeds",
                "customer_tier": "gold",
                "base_price": "500.00",
                "quantity": 10,
                "coupon_code": "WELCOME10",
                "gst_slab_id": "GST_5",
            },
        )

    assert resp.status_code == 200
    data = resp.json()
    # subtotal = 5000.00 -> SEASONAL_EXCLUSIVE_20 applies (20% = 1000.00) and stops others
    # amount_after_discounts = 4000.00
    # WELCOME10 (10% of 4000 = 400.00 <= 500 cap) -> taxable = 3600.00
    # GST_5 (5% of 3600 = 180.00) -> final = 3780.00
    assert data["subtotal"] == "5000.00"
    assert [d["id"] for d in data["applied_discounts"]] == ["SEASONAL_EXCLUSIVE_20"]
    assert data["discount_amount"] == "1000.00"
    assert data["amount_after_discounts"] == "4000.00"
    assert data["applied_coupon"]["code"] == "WELCOME10"
    assert data["coupon_discount"] == "400.00"
    assert data["taxable_amount"] == "3600.00"
    assert data["gst_rate"] == "5"
    assert data["gst_amount"] == "180.00"
    assert data["final_amount"] == "3780.00"
    assert data["persisted"] is True
    assert isinstance(data["record_id"], int)
    assert data["reference_id"] is not None


@pytest.mark.parametrize(
    "payload,expected_status,expected_code",
    [
        (
            {"base_price": "100.00", "quantity": 1, "coupon_code": "BADCODE"},
            400,
            "coupon_not_found",
        ),
        (
            {"base_price": "1000.00", "quantity": 1, "coupon_code": "EXPIRED20"},
            400,
            "coupon_inactive",
        ),
        (
            {"base_price": "100.00", "quantity": 1, "coupon_code": "WELCOME10"},
            400,
            "coupon_ineligible",
        ),
        (
            {"base_price": "100.00", "quantity": 1, "gst_slab_id": "GST_99"},
            404,
            "gst_slab_not_found",
        ),
        (
            {"base_price": "-5.00", "quantity": 1},
            422,
            "validation_error",
        ),
        (
            {"base_price": "100.00", "quantity": 0},
            422,
            "validation_error",
        ),
        (
            {"base_price": "100.00", "quantity": -2},
            422,
            "validation_error",
        ),
        (
            {"base_price": "100.00", "quantity": True},
            422,
            "validation_error",
        ),
        (
            {"base_price": "100.00", "quantity": 2.5},
            422,
            "validation_error",
        ),
        (
            {"base_price": True, "quantity": 1},
            422,
            "validation_error",
        ),
        (
            {"quantity": 1},
            422,
            "validation_error",
        ),
    ],
)
def test_calculate_pricing_error_responses(
    client_factory,
    payload,
    expected_status,
    expected_code,
):
    with client_factory(SAMPLE_CONFIG_PATH) as client:
        resp = client.post("/api/v1/pricing/calculate", json=payload)

    assert resp.status_code == expected_status
    body = resp.json()
    assert body["status"] == "error"
    assert body["error"]["code"] == expected_code


def test_pricing_records_crud_soft_delete_and_restore_lifecycle(client_factory):
    with client_factory(SAMPLE_CONFIG_PATH) as client:
        created = client.post(
            "/api/v1/pricing/calculate",
            json={
                "product_name": "NPK Fertilizer",
                "product_category": "fertilizers",
                "base_price": "400.00",
                "quantity": 2,
                "coupon_code": "FLAT100",
                "gst_slab_id": "GST_12",
            },
        )
        assert created.status_code == 200
        record_id = created.json()["record_id"]

        # Preview calculation must not persist a record.
        preview = client.post(
            "/api/v1/pricing/calculate",
            json={"base_price": "100.00", "quantity": 1, "persist": False},
        )
        assert preview.status_code == 200
        assert preview.json()["persisted"] is False

        fetched = client.get(f"/api/v1/pricing/records/{record_id}")
        assert fetched.status_code == 200
        assert fetched.json()["final_amount"] == "784.00"
        assert fetched.json()["is_deleted"] is False
        assert fetched.json()["retention_until"] > fetched.json()["created_at"]

        active_list = client.get("/api/v1/pricing/records?status=active")
        assert active_list.status_code == 200
        assert active_list.json()["total"] == 1

        # Restoring an already active record returns 409.
        bad_restore = client.post(f"/api/v1/pricing/records/{record_id}/restore")
        assert bad_restore.status_code == 409
        assert bad_restore.json()["error"]["code"] == "record_already_active"

        # Soft-delete (archive)
        archived = client.delete(f"/api/v1/pricing/records/{record_id}")
        assert archived.status_code == 200
        assert archived.json()["is_deleted"] is True
        assert archived.json()["deleted_at"] is not None

        # Second delete returns 409.
        bad_delete = client.delete(f"/api/v1/pricing/records/{record_id}")
        assert bad_delete.status_code == 409
        assert bad_delete.json()["error"]["code"] == "record_already_archived"

        # Hidden from default active lookup, visible with include_deleted=true.
        assert client.get(f"/api/v1/pricing/records/{record_id}").status_code == 404
        assert (
            client.get(
                f"/api/v1/pricing/records/{record_id}?include_deleted=true"
            ).status_code
            == 200
        )
        assert client.get("/api/v1/pricing/records?status=active").json()["total"] == 0
        assert client.get("/api/v1/pricing/records?status=archived").json()["total"] == 1
        assert client.get("/api/v1/pricing/records?status=all").json()["total"] == 1

        # Restore back to active
        restored = client.post(f"/api/v1/pricing/records/{record_id}/restore")
        assert restored.status_code == 200
        assert restored.json()["is_deleted"] is False
        assert restored.json()["deleted_at"] is None
        assert client.get(f"/api/v1/pricing/records/{record_id}").status_code == 200


def test_missing_record_and_unknown_route_return_404_error_envelope(client_factory):
    with client_factory(SAMPLE_CONFIG_PATH) as client:
        for resp in (
            client.get("/api/v1/pricing/records/9999"),
            client.delete("/api/v1/pricing/records/9999"),
            client.post("/api/v1/pricing/records/9999/restore"),
            client.get("/api/v1/nonexistent"),
        ):
            assert resp.status_code == 404
            assert resp.json()["status"] == "error"
            assert "code" in resp.json()["error"]
