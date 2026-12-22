# Agriculture Pricing Engine

A configuration-driven REST API and pricing calculation engine for agricultural products, built with Python 3.12, FastAPI, SQLAlchemy (SQLite), Decimal arithmetic, and Pytest.

## Features

- **Configuration-driven pricing rules** loaded and validated from JSON (`discount_rules`, `coupon_rules`, `gst_slabs`).
- **Accurate monetary calculations** using Python `Decimal` with `ROUND_HALF_UP` rounding to 2 decimal places (no floating-point drift).
- **Discount engine** supporting:
  - `percentage` and `fixed_amount` discounts.
  - Active/inactive status filtering.
  - Rule priority ordering and exclusive rule handling.
  - Optional eligibility conditions (`min_purchase_amount`, `min_quantity`, `max_discount_amount`, `categories`, `customer_tiers`, `valid_from`, `valid_until`).
  - Prevention of duplicate rule application and excessive/negative discounts.
  - Transparent `applied_discounts` and `skipped_discounts` breakdown with skip reasons.
- **Coupon validation & application** (case-insensitive lookup, active check, eligibility validation, cap enforcement).
- **GST slab calculation** using configured slabs only.
- **REST API with OpenAPI/Swagger documentation** and consistent JSON error envelopes.
- **Lightweight SQLite persistence** via SQLAlchemy 2.x for pricing records, including:
  - Soft-delete (archive) and restore workflow.
  - Active vs. archived record separation.
  - Configurable retention metadata (`retention_until`, default 7 years).
- **Backward compatibility** with the original `/`, `/health`, and `config/pricing_rules.json` behavior.

## Technology Stack

| Component | Technology |
| --- | --- |
| Language | Python 3.12 |
| API Framework | FastAPI |
| ASGI Server | Uvicorn |
| Validation & Schemas | Pydantic v2 |
| Monetary Math | Python `Decimal` (`ROUND_HALF_UP`) |
| Configuration | JSON |
| Persistence / ORM | SQLite + SQLAlchemy 2.x |
| Testing | Pytest + FastAPI `TestClient` (`httpx`) |

## Project Structure

```text
agriculture-pricing-engine/
├── app/
│   ├── api/
│   │   └── routes.py              # Versioned /api/v1 REST routes
│   ├── core/
│   │   ├── config_loader.py       # JSON config loader and schema/rule validators
│   │   ├── database.py            # SQLAlchemy engine, DeclarativeBase, session helper
│   │   ├── exceptions.py          # Domain exception hierarchy
│   │   └── settings.py            # Environment-driven runtime settings
│   ├── engines/
│   │   └── pricing_engine.py      # Pure Decimal pricing calculation engine
│   ├── models/
│   │   └── pricing_record.py      # SQLAlchemy ORM model for pricing_records
│   ├── repositories/
│   │   └── pricing_repository.py  # Data access, pagination, soft-delete, restore
│   ├── schemas/
│   │   └── pricing.py             # Pydantic request, response, and error schemas
│   ├── services/
│   │   └── pricing_service.py     # Orchestration between config, engine, and repo
│   └── main.py                    # FastAPI app, lifespan, exception handlers, / & /health
├── config/
│   ├── pricing_rules.json         # Default empty configuration (backward compatible)
│   └── sample_pricing_rules.json  # Example configuration for discounts, coupons, GST
├── docs/
│   └── DESIGN.md                  # Implemented architecture and design decisions
├── tests/
│   ├── integration/
│   │   └── test_api.py            # End-to-end API & persistence lifecycle tests
│   └── unit/
│       ├── test_config_loader.py
│       ├── test_config_loader_extensions.py
│       ├── test_pricing_engine.py
│       └── test_pricing_repository.py
├── requirements.txt
└── README.md
```

## Installation & Environment Setup

### 1. Create and activate a virtual environment

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Environment variables (optional)

| Variable | Default | Description |
| --- | --- | --- |
| `PRICING_CONFIG_PATH` | `config/pricing_rules.json` | Path to the JSON pricing rules file (absolute, relative to cwd, or relative to project root). |
| `DATABASE_URL` | `sqlite:///.../data/pricing_engine.db` | SQLAlchemy database connection URL. |
| `RETENTION_YEARS` | `7` | Number of years added to `created_at` to populate `retention_until`. |

> **Note:** `config/pricing_rules.json` intentionally remains empty (`[]` for discounts, coupons, and GST slabs) to preserve backward compatibility with the existing configuration test suite and avoid presenting unconfirmed business rules as defaults. To test discounts, coupons, and GST slabs immediately, point `PRICING_CONFIG_PATH` to `config/sample_pricing_rules.json`.

## Running the Application

### With default configuration

```powershell
uvicorn app.main:app --reload
```

### With the example pricing rules

**Windows (PowerShell):**

```powershell
$env:PRICING_CONFIG_PATH = "config/sample_pricing_rules.json"
uvicorn app.main:app --reload
```

**macOS / Linux:**

```bash
PRICING_CONFIG_PATH=config/sample_pricing_rules.json uvicorn app.main:app --reload
```

Once running:
- Interactive Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc UI: `http://127.0.0.1:8000/redoc`
- OpenAPI JSON: `http://127.0.0.1:8000/openapi.json`

## API Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/` | Root status endpoint. |
| `GET` | `/health` | Health check endpoint. |
| `GET` | `/api/v1/config` | Returns the active validated pricing configuration and calculation order. |
| `POST` | `/api/v1/pricing/calculate` | Calculates pricing using the configured rules and optionally persists the record (`persist: true` by default). |
| `GET` | `/api/v1/pricing/records` | Lists persisted pricing records (`status=active\|archived\|all`, `limit`, `offset`). |
| `GET` | `/api/v1/pricing/records/{record_id}` | Fetches a persisted pricing record (`include_deleted=false` by default). |
| `DELETE` | `/api/v1/pricing/records/{record_id}` | Soft-deletes (archives) an active pricing record. |
| `POST` | `/api/v1/pricing/records/{record_id}/restore` | Restores an archived pricing record back to active status. |

### Example Request: Calculate Pricing

Using `config/sample_pricing_rules.json`:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/pricing/calculate \
  -H "Content-Type: application/json" \
  -d '{
    "product_name": "Organic Wheat Seeds",
    "product_category": "seeds",
    "customer_tier": "gold",
    "base_price": "500.00",
    "quantity": 10,
    "coupon_code": "WELCOME10",
    "gst_slab_id": "GST_5",
    "persist": true
  }'
```

### Example Response (`200 OK`)

```json
{
  "record_id": 1,
  "reference_id": "9d8a0f44-...",
  "product_name": "Organic Wheat Seeds",
  "product_category": "seeds",
  "customer_tier": "gold",
  "base_price": "500.00",
  "quantity": 10,
  "subtotal": "5000.00",
  "applied_discounts": [
    {
      "id": "SEASONAL_EXCLUSIVE_20",
      "name": "Seasonal Exclusive 20% Off",
      "type": "percentage",
      "configured_value": "20",
      "applied_amount": "1000.00",
      "priority": 1,
      "is_exclusive": true,
      "code": null
    }
  ],
  "skipped_discounts": [
    { "id": "INACTIVE_PROMO_15", "name": "Retired Promo 15% Off", "reason": "inactive" },
    { "id": "BULK_FLAT_250", "name": "Bulk Order Flat 250 Off", "reason": "exclusive_rule_applied" },
    { "id": "MEMBER_10", "name": "Member Loyalty 10% Off", "reason": "exclusive_rule_applied" },
    { "id": "SEEDS_5", "name": "Seeds Category 5% Off", "reason": "exclusive_rule_applied" }
  ],
  "discount_amount": "1000.00",
  "amount_after_discounts": "4000.00",
  "applied_coupon": {
    "id": "COUPON_WELCOME_10",
    "name": "Welcome 10% Coupon",
    "type": "percentage",
    "configured_value": "10",
    "applied_amount": "400.00",
    "priority": null,
    "is_exclusive": false,
    "code": "WELCOME10"
  },
  "coupon_discount": "400.00",
  "taxable_amount": "3600.00",
  "gst_slab_id": "GST_5",
  "gst_rate": "5",
  "gst_amount": "180.00",
  "final_amount": "3780.00",
  "calculation_order": [
    "subtotal",
    "eligible_discounts_sequential_by_priority",
    "coupon_after_discounts",
    "gst_on_taxable_amount",
    "final_payable_amount"
  ],
  "persisted": true,
  "created_at": "2026-12-22T07:45:00+00:00"
}
```

### Error Format

All 4xx and 5xx errors return a consistent JSON envelope:

```json
{
  "status": "error",
  "error": {
    "code": "coupon_not_found",
    "message": "Coupon code 'BADCODE' is invalid.",
    "details": null
  }
}
```

## Pricing Calculation Assumptions

Because the exact business rules were not finalized in the initial design document, the following **documented engineering assumptions** are implemented in `app/engines/pricing_engine.py` and kept isolated so they can be changed easily:

1. **Calculation order:**
   1. `subtotal = round_half_up(base_price * quantity)`
   2. Active, eligible discount rules applied **sequentially** against the running remaining amount, ordered by `(priority ASC, id ASC)` (lower numeric priority executes first).
   3. Coupon code (if provided) validated case-insensitively and applied against `amount_after_discounts`.
   4. `taxable_amount = amount_after_discounts - coupon_discount`.
   5. `gst_amount = round_half_up(taxable_amount * gst_rate / 100)`.
   6. `final_amount = taxable_amount + gst_amount`.
2. **Minimum purchase checks:** `min_purchase_amount` is evaluated against the original `subtotal` for both discount rules and coupons.
3. **Exclusivity semantics:** `is_exclusive: true` applies among `discount_rules` strictly in priority order:
   - If an exclusive rule applies first, all later discount rules are skipped (`exclusive_rule_applied`).
   - If a higher-priority non-exclusive rule already applied, a later exclusive rule is skipped (`cannot_combine_with_applied_discounts`).
   - Coupons are evaluated separately after discount rules because the coupon schema does not define `is_exclusive`.
4. **Capping & non-negativity:** Each rule honors an optional `max_discount_amount` cap and is capped at the remaining amount so totals never become negative.
5. **GST slab omission:** If `gst_slab_id` is omitted, `gst_rate` defaults to `0%`. If provided, it must match a configured slab ID or the API returns `404`.
6. **Zero base price vs. quantity:** `base_price` must be `>= 0` (allowing free items); `quantity` must be an integer `>= 1`.
7. **Rounding:** Monetary values are rounded to 2 decimal places with `ROUND_HALF_UP` at each step so every displayed breakdown line reconciles exactly.
8. **Date bounds:** Naive ISO-8601 dates are interpreted in UTC; date-only `valid_until` values are inclusive through `23:59:59.999999` UTC.
9. **Persistence:** Pricing records are soft-deleted only (no hard-delete endpoint) with `retention_until` defaulting to 7 years after `created_at`.

## Running Tests

```bash
pytest -v
```
