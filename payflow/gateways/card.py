from decimal import Decimal
import re

from payflow.factory import GatewayCreator, PaymentGateway
from payflow.models import PayFlowError

CARD_RE = re.compile(r"^[0-9]{16}$")


def passes_luhn(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        num = int(char)
        if index % 2 == 1:
            num *= 2
            if num > 9:
                num -= 9
        total += num
    return total % 10 == 0


class CardGateway(PaymentGateway):
    key = "card"
    label = "Card"
    fee_rate = Decimal("0.02")
    min_amount = Decimal("50.00")
    max_amount = Decimal("200000.00")

    def validate_account(self, account: str) -> str:
        digits = account.replace(" ", "").replace("-", "").strip()
        if not CARD_RE.fullmatch(digits) or not passes_luhn(digits):
            raise PayFlowError(
                "Card number must be 16 digits passing Luhn check."
            )
        return digits

    def mask_account(self, account: str) -> str:
        digits = self.validate_account(account)
        return f"****-****-****-{digits[-4:]}"


class CardCreator(GatewayCreator, key="card", label="Card"):
    def create_gateway(self) -> PaymentGateway:
        return CardGateway(self._simulator)
