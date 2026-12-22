# Agriculture Pricing Engine — Design Document

## 1. Project Overview

The Agriculture Pricing Engine is a configuration-driven pricing application that calculates the final payable amount for agricultural products.

Business rules—discount rules, coupon rules, and GST slabs—live in JSON configuration files outside Python code so pricing policies can evolve without rewriting core calculation logic.

## 2. Technology Stack

| Component | Technology |
| --- | --- |
| Programming Language | Python 3.12 |
| API Framework | FastAPI |
| Request/Response Validation | Pydantic v2 |
| Configuration | JSON (`config/pricing_rules.json` by default; override via `PRICING_CONFIG_PATH`) |
| Database | SQLite (override via `DATABASE_URL`) |
| ORM | SQLAlchemy 2.x |
| Testing | Pytest + FastAPI `TestClient` (`httpx`) |
| Monetary Calculations | Python `Decimal` (`ROUND_HALF_UP`) |
| Version Control | Git |

## 3. Implemented Layered Architecture

The codebase follows a clean separation of concerns across six modules:

- **API Layer (`app/api/routes.py`, `app/main.py`)**
  Receives HTTP requests, exposes `/`, `/health`, and `/api/v1/*`, manages app lifespan (`init_db()`), and maps domain, validation, HTTP, and unexpected exceptions to a consistent `ErrorResponse` envelope.
- **Service Layer (`app/services/pricing_service.py`)**
  Coordinates configuration loading, `PricingEngine` execution, DTO conversion, and `PricingRepository` persistence.
- **Pricing Engine (`app/engines/pricing_engine.py`)**
  Pure, deterministic business logic with no FastAPI or SQLAlchemy imports. Performs all arithmetic with `Decimal` and returns itemized `PricingBreakdown` objects including both applied and skipped rules.
- **Configuration Layer (`app/core/config_loader.py`, `app/core/settings.py`, `app/core/exceptions.py`)**
  Validates JSON schema structure, rule fields, supported condition fields, duplicate IDs, and case-insensitive duplicate coupon codes. `settings.py` reads environment variables (`PRICING_CONFIG_PATH`, `DATABASE_URL`, `RETENTION_YEARS`).
- **Repository Layer (`app/repositories/pricing_repository.py`)**
  Encapsulates SQLAlchemy queries for create, get, paginated list (`active` / `archived` / `all`), soft-delete, and restore operations.
- **Models & Schemas (`app/models/pricing_record.py`, `app/schemas/pricing.py`)**
  Defines the `pricing_records` ORM table and Pydantic v2 request, response, configuration, and error schemas.

## 4. Implemented Pricing Workflow

1. Receive and validate the JSON request (`PricingCalculationRequest`), rejecting booleans, floats for `quantity`, negative `base_price`, and non-positive `quantity`.
2. Load and validate the active JSON configuration (`load_pricing_config`).
3. Validate the optional `gst_slab_id` against `config["gst_slabs"]` (missing slab raises `404 gst_slab_not_found`; omitted slab defaults to `0%`).
4. Compute `subtotal = round_half_up(base_price * quantity)`.
5. Filter `discount_rules` for unique IDs, `is_active == True`, and satisfied `conditions`; record skipped rules and reasons.
6. Sort eligible discount rules deterministically by `(priority ASC, id ASC)`.
7. Apply discounts sequentially against the running remaining balance, respecting `is_exclusive`, optional `max_discount_amount`, and capping at `remaining` so totals never drop below `0.00`.
8. If `coupon_code` is provided, look up case-insensitively in `coupon_rules`, verify `is_active` and `conditions` (raising `400` on invalid/inactive/ineligible codes), and apply against `amount_after_discounts` with optional `max_discount_amount` and remaining-balance caps.
9. Compute `taxable_amount = amount_after_discounts - coupon_discount`.
10. Compute `gst_amount = round_half_up(taxable_amount * gst_rate / 100)`.
11. Compute `final_amount = taxable_amount + gst_amount`.
12. When `persist == True`, save a `PricingRecord` with the full itemized `breakdown_json` and `retention_until = created_at + retention_years`.
13. Return `PricingCalculationResponse` with exact `Decimal` string serialization.

## 5. Configuration Schema

Supported configuration structure (`schema_version: 1`):

- `discount_rules`: array of objects with required `id`, `name`, `type` (`percentage` | `fixed_amount`), `value` (positive finite; `<= 100` for percentage), `priority` (integer `>= 0`), `is_active` (bool), `is_exclusive` (bool), `conditions` (object).
- `coupon_rules`: array of objects with required `id`, `code` (unique case-insensitively), `name`, `type`, `value`, `is_active`, `conditions`.
- `gst_slabs`: array of objects with required `id`, `rate` (finite `0..100`) and optional non-empty `name` / `description`.

Supported optional keys inside `conditions`:

- `min_purchase_amount` (non-negative finite number, evaluated against original `subtotal`)
- `min_quantity` (integer `>= 1`)
- `max_discount_amount` (positive finite number, caps individual rule reduction)
- `categories` (non-empty list of strings, case-insensitive match)
- `customer_tiers` (non-empty list of strings, case-insensitive match)
- `valid_from` / `valid_until` (ISO-8601 date or datetime; naive dates assume UTC; date-only `valid_until` is inclusive through `23:59:59.999999` UTC)

`config/pricing_rules.json` remains intentionally empty for backward compatibility with initial unit tests. `config/sample_pricing_rules.json` provides an illustrative example configuration loaded via `PRICING_CONFIG_PATH`.

## 6. Accuracy, Validation, and Reliability

- All monetary math uses Python `Decimal` converted via `Decimal(str(value))` to prevent binary float representation drift.
- Rounding uses `ROUND_HALF_UP` to `0.01` at each stage so the following invariants always hold:
  - `subtotal - discount_amount == amount_after_discounts`
  - `amount_after_discounts - coupon_discount == taxable_amount`
  - `taxable_amount + gst_amount == final_amount`
- Duplicate rule IDs are rejected during configuration validation and additionally guarded at runtime via a `seen_ids` / `applied_ids` set.
- `PricingError` subclasses map cleanly to `400`, `404`, `409`, and `500` responses; unhandled errors return a generic `500` JSON envelope without leaking stack traces.

## 7. Data Management

The `pricing_records` table stores:

- Core monetary breakdown columns (`Numeric(18, 2)` and `gst_rate` as `Numeric(7, 4)`).
- Full JSON breakdown (`applied_discounts`, `skipped_discounts`, `applied_coupon`, `calculation_order`).
- `reference_id` (UUID), `created_at`, and `updated_at` (UTC timestamps).
- `is_deleted` (indexed boolean) and `deleted_at` for soft deletion.
- `retention_until` defaulting to 7 years from `created_at` (leap-day safe).

No hard-delete endpoint is exposed. Records are separated by `status=active`, `status=archived`, and `status=all`, and archived records can be restored via `POST /api/v1/pricing/records/{record_id}/restore`.

## 8. API Surface

- `GET /` — root running confirmation (preserved).
- `GET /health` — health check (preserved).
- `GET /api/v1/config` — active validated configuration and `calculation_order`.
- `POST /api/v1/pricing/calculate` — execute calculation (optional `persist`).
- `GET /api/v1/pricing/records` — list paginated records with status filter.
- `GET /api/v1/pricing/records/{record_id}` — retrieve record (`include_deleted` supported).
- `DELETE /api/v1/pricing/records/{record_id}` — soft-delete (returns `409` if already archived).
- `POST /api/v1/pricing/records/{record_id}/restore` — restore archived record (returns `409` if already active).

## 9. Testing Strategy

Automated tests in `tests/` cover:

- Configuration loading, rule validation, condition validation, duplicate ID/code checks, and GST slab validation (`tests/unit/test_config_loader.py`, `tests/unit/test_config_loader_extensions.py`).
- Core engine calculations: percentage & fixed discounts, caps, sequential priority ordering, tie-breaking, exclusive rules, inactive/ineligible skipping, coupons (invalid, inactive, min purchase, date bounds, case-insensitivity), GST slabs, zero/negative/invalid inputs, Decimal precision and rounding invariants, determinism (`tests/unit/test_pricing_engine.py`).
- Repository persistence, pagination, soft-delete, restore, and leap-day retention calculation (`tests/unit/test_pricing_repository.py`).
- End-to-end FastAPI integration tests covering `/`, `/health`, `/openapi.json`, `/api/v1/config`, `/api/v1/pricing/calculate`, error envelopes, and the full soft-delete/restore lifecycle (`tests/integration/test_api.py`).

## 10. Documented Assumptions & Future Decisions

The implementation uses these documented assumptions until business stakeholders formally confirm alternatives:

1. Discount rules apply sequentially in `(priority ASC, id ASC)` order against the running remaining balance (rather than additive against `subtotal`).
2. Coupons apply **after** discount rules, while `min_purchase_amount` is evaluated against the original `subtotal`.
3. `is_exclusive` governs combinations among `discount_rules` in priority order and does not override already-applied higher-priority rules or block a separately supplied coupon.
4. GST is calculated on the post-discount, post-coupon `taxable_amount`.
5. Omitting `gst_slab_id` results in `0%` GST; specifying an unconfigured slab returns `404`.
6. Soft deletion and 7-year `retention_until` metadata are implemented; automated background purge jobs and authentication/authorization are outside the current scope.
