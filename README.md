# PayFlow

PayFlow is a small terminal payment simulator for bKash, Nagad, and Card demonstrating the Factory Method pattern in Python.

## Understand It in 30 Seconds
`BkashCreator.create_gateway()` returns a `BkashGateway`. `GatewayCreator` uses that method to quote, charge and look up, so it never needs to know which gateway it is working with. Read `gateways/bkash.py` first, then `factory.py`, then `service.py`.

## Features
- Summary of successful payments per gateway
- Clear error message if a data file is damaged
- Self-registering payment gateways (bKash, Nagad, Card) with auto-discovery
- Exact `Decimal` money math (`ROUND_HALF_UP`) and atomic JSON storage
- Deterministic provider simulator (`ONLINE`, `OFFLINE`, `TIMEOUT`, `BLACKOUT`)
- Idempotent order handling, 3-attempt retry on `UNAVAILABLE`, timeout lookup, and safe fallback on `FAILED`
- Masked account storage; never asks for PIN, OTP, or CVV

## Requirements & Commands
- Python 3.10+ (standard library only)
- Run: `python3.12 main.py`
- Test: `python3.12 -m unittest discover -s tests -v`

## Folder Structure
- `main.py` — wires storage, simulator, gateways, service, and CLI
- `payflow/models.py` — `PayFlowError`, `Status`, `Mode`, `Outcome`, `Payment`
- `payflow/validation.py` — amount, order ID, and mobile account validation/masking
- `payflow/simulator.py` — deterministic `ProviderSimulator` backed by `data/provider.json`
- `payflow/factory.py` — `PaymentGateway`, `MobileGateway`, `GatewayCreator`
- `payflow/service.py` — payment rules (idempotency, retries, lookup, state updates)
- `payflow/storage.py` — JSON read and atomic file write
- `payflow/cli.py` — terminal menus, prompts, and fallback flow
- `payflow/gateways/__init__.py` — discovers and instantiates registered gateways via `pkgutil`
- `payflow/gateways/bkash.py` — bKash gateway and creator (1.50%, 10–25000 BDT)
- `payflow/gateways/nagad.py` — Nagad gateway and creator (1.25%, 10–25000 BDT)
- `payflow/gateways/card.py` — Card gateway and creator (2.00%, 50–200000 BDT, Luhn check)
- `tests/test_payflow.py` — unit tests and clean-code check
- `tests/test_more.py` — tests for menus, bad input and damaged files

## Factory Method
`GatewayCreator` declares `create_gateway()` and uses it in `quote()`, `charge()`, and `lookup()`. Concrete creators register themselves via `__init_subclass__(key=..., label=...)`.

```mermaid
classDiagram
    class PaymentGateway {
        <<abstract>>
        +fee(amount)
        +charge(reference, total)
        +lookup(reference)
        +validate_account(account)*
        +mask_account(account)*
    }
    class MobileGateway {
        +validate_account(account)
        +mask_account(account)
    }
    class GatewayCreator {
        <<abstract>>
        +create_gateway()*
        +quote(amount, account)
        +charge(reference, total)
        +lookup(reference)
    }
    PaymentGateway <|-- MobileGateway
    MobileGateway <|-- BkashGateway
    MobileGateway <|-- NagadGateway
    PaymentGateway <|-- CardGateway
    GatewayCreator <|-- BkashCreator
    GatewayCreator <|-- NagadCreator
    GatewayCreator <|-- CardCreator
    BkashCreator ..> BkashGateway
    NagadCreator ..> NagadGateway
    CardCreator ..> CardGateway
```

## Payment Flow
```mermaid
flowchart LR
    Start --> SavePending[Save PENDING] --> Charge
    Charge -->|SUCCESS| Done[SUCCESS]
    Charge -->|UNAVAILABLE x3| Fail[FAILED]
    Charge -->|TIMEOUT| Lookup
    Lookup -->|FOUND| Done
    Lookup -->|NOT_FOUND| Fail
    Lookup -->|UNAVAILABLE| Pending[PENDING]
```

## Duplicate & Timeout Handling
- **Duplicate `SUCCESS`**: returns the saved payment without charging again.
- **Amount conflict**: same order ID with a different amount is rejected.
- **`TIMEOUT` / `PENDING`**: looks up `order_id:gateway_key` in `data/provider.json` instead of charging again (`FOUND` -> `SUCCESS`, `NOT_FOUND` -> `FAILED`, `UNAVAILABLE` -> stays `PENDING`). Fallback is only offered on `FAILED`.

## Adding a New Gateway
Add one file in `payflow/gateways/` subclassing `PaymentGateway` and `GatewayCreator(key=..., label=...)`. `payflow/gateways/__init__.py` imports it automatically and the CLI menu includes it without other edits.

## Demo Script
1. **Success**: `1` -> `ORD-1`, `100`, `bkash`, `01712345678`, `y` -> `SUCCESS`.
2. **Same order again**: `1` -> `ORD-1`, `100` -> prints `Already paid. No new charge was made.` with the saved `SUCCESS` payment (no confirmation prompt).
3. **OFFLINE with fallback**: `3` -> `bkash` -> `OFFLINE`; `1` -> `ORD-2`, `100`, `bkash`, `01712345678`, `y` -> `FAILED`, fallback `y` -> `nagad`, `01812345678`, `y` -> `SUCCESS`.
4. **TIMEOUT**: `3` -> `bkash` -> `TIMEOUT`; `1` -> `ORD-3`, `100`, `bkash`, `01712345678`, `y` -> lookup recovers `SUCCESS`.
5. **BLACKOUT then ONLINE**: `3` -> `bkash` -> `BLACKOUT`; `1` -> `ORD-4`, `100`, `bkash`, `01712345678`, `y` -> `PENDING`; `3` -> `bkash` -> `ONLINE`; resubmit `ORD-4` -> `SUCCESS`.

## Limitations
Simulation only: no real network, provider API, or money movement. Not a production payment system.
