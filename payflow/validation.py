from decimal import Decimal, InvalidOperation
import re

from payflow.models import PayFlowError

CENT = Decimal("0.01")
MAX_AMOUNT = Decimal("1000000000")
ORDER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{3,40}$")
MOBILE_RE = re.compile(r"^01[3-9][0-9]{8}$")


def parse_amount(raw: str | Decimal | int) -> Decimal:
    if isinstance(raw, (bool, float)):
        raise PayFlowError("Amount must be a decimal number.")
    try:
        value = Decimal(raw.strip()) if isinstance(raw, str) else Decimal(raw)
    except InvalidOperation as exc:
        raise PayFlowError("Invalid amount.") from exc
    if not value.is_finite() or value <= 0 or value > MAX_AMOUNT:
        raise PayFlowError("Amount must be positive, finite, and within range.")
    exp = value.as_tuple().exponent
    if isinstance(exp, int) and exp < -2:
        raise PayFlowError("Amount may have at most 2 decimal places.")
    return value.quantize(CENT)


def validate_order_id(order_id: str) -> str:
    cleaned = order_id.strip()
    if not ORDER_ID_RE.fullmatch(cleaned):
        raise PayFlowError(
            "Order ID must be 3-40 chars: letters, digits, _ or -."
        )
    return cleaned


def validate_mobile(account: str, label: str) -> str:
    cleaned = account.strip()
    if not MOBILE_RE.fullmatch(cleaned):
        raise PayFlowError(
            f"{label} number must match 01[3-9] followed by 8 digits."
        )
    return cleaned


def mask_mobile(account: str, label: str) -> str:
    cleaned = validate_mobile(account, label)
    return f"{cleaned[:3]}*****{cleaned[-3:]}"
