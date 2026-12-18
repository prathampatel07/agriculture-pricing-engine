# Agriculture Pricing Engine

## 1. Project Overview

The Agriculture Pricing Engine is a configuration-driven pricing application designed to calculate the final payable amount for agricultural products.

The system will support configurable business rules such as discounts, coupon offers, GST slabs, rule priorities and rule exclusivity.

The objective is to keep pricing logic separate from application code so that business rules can be modified through configuration without changing the core engine.

## 2. Technology Stack

| Component | Technology |
|---|---|
| Programming Language | Python 3.12 |
| API Framework | FastAPI |
| Configuration | JSON |
| Database | SQLite (initial proposal) |
| ORM | SQLAlchemy (initial proposal) |
| Testing | Pytest |
| Monetary Calculations | Decimal |
| Version Control | Git |

## 3. Application Architecture

The application will follow a layered architecture.

### API Layer
Responsible for receiving requests, validating input and returning responses.

### Service Layer
Coordinates pricing operations and connects the API with the pricing engine.

### Pricing Engine
Contains the core pricing calculation and rule execution logic.

### Configuration Layer
Stores configurable pricing rules, discount conditions, coupon settings and tax slabs.

### Repository Layer
Handles database operations and separates data access from business logic.

### Models and Schemas
Define database entities and API request/response structures.

## 4. Proposed Pricing Workflow

1. Receive cart and customer information.
2. Validate the incoming request.
3. Load the applicable pricing configuration.
4. Calculate the base product amount.
5. Identify eligible pricing rules.
6. Apply discounts according to configured priority and exclusivity.
7. Validate and apply coupon rules.
8. Calculate applicable GST.
9. Generate the final pricing breakdown.
10. Persist the pricing record where required.
11. Return the final result.

**Important:** The exact order of coupon application, discounts and GST must be confirmed against the assignment's business rules before implementation.

## 5. Configuration-Driven Design

Pricing rules should be maintained outside the Python business logic.

The configuration should eventually support:

- Discount types and values.
- Eligibility conditions.
- Minimum purchase requirements.
- Rule priority.
- Rule exclusivity.
- Coupon validity and restrictions.
- GST slabs.
- Rule activation and deactivation.

The configuration format and validation rules will be finalized before implementing the engine.

## 6. Accuracy and Reliability

- Use Python Decimal for monetary calculations.
- Validate all incoming data.
- Prevent invalid or negative pricing values.
- Handle missing or invalid configuration safely.
- Keep pricing calculations deterministic.
- Maintain a clear pricing breakdown for every calculation.

## 7. Data Management

The system will be designed to support:

- Persistent pricing records.
- Soft deletion where applicable.
- Restoration of soft-deleted records.
- Seven-year data retention, subject to the exact assignment requirements.
- Separation between active and archived records.

## 8. Testing Strategy

Automated tests will cover:

- Base price calculations.
- Individual discount rules.
- Multiple discount combinations.
- Rule priority.
- Exclusive rules.
- Coupon validation.
- GST calculations.
- Invalid configurations.
- Boundary conditions.
- Data retention and restoration.
- API validation and error handling.

The target is at least 25 meaningful automated tests.

## 9. Development Principles

- Clean and maintainable code.
- Separation of concerns.
- Single Responsibility Principle.
- Reusable components.
- Meaningful error handling.
- Type hints and clear naming.
- Automated testing.
- Small, meaningful Git commits.
- Documentation of important decisions.

## 10. Open Design Decisions

The following details must be verified or finalized before implementation:

1. Exact discount calculation order.
2. Whether discounts are additive or sequential.
3. Whether coupons apply before or after other discounts.
4. Whether GST is calculated before or after discounts.
5. Rule priority and exclusivity behaviour.
6. Exact data retention and restoration requirements.
7. Required API endpoints and request/response formats.