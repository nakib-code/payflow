from dataclasses import dataclass
from decimal import Decimal
from enum import Enum


class PayFlowError(Exception):
    pass


class Status(str, Enum):
    PENDING = "PENDING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"


class Mode(str, Enum):
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"
    TIMEOUT = "TIMEOUT"
    BLACKOUT = "BLACKOUT"


class Outcome(str, Enum):
    SUCCESS = "SUCCESS"
    UNAVAILABLE = "UNAVAILABLE"
    TIMEOUT = "TIMEOUT"
    FOUND = "FOUND"
    NOT_FOUND = "NOT_FOUND"


@dataclass(frozen=True)
class Payment:
    order_id: str
    gateway_key: str
    amount: Decimal
    fee: Decimal
    total: Decimal
    masked_account: str
    status: Status

    def require_amount(self, amount: Decimal) -> None:
        if self.amount != amount:
            raise PayFlowError(
                f"Order {self.order_id} already exists with amount "
                f"{self.amount:.2f} BDT."
            )

    def to_dict(self) -> dict[str, str]:
        return {
            "order_id": self.order_id,
            "gateway_key": self.gateway_key,
            "amount": f"{self.amount:.2f}",
            "fee": f"{self.fee:.2f}",
            "total": f"{self.total:.2f}",
            "masked_account": self.masked_account,
            "status": self.status.value,
        }

    @classmethod
    def from_dict(cls, data: dict[str, str]) -> "Payment":
        return cls(
            order_id=data["order_id"],
            gateway_key=data["gateway_key"],
            amount=Decimal(data["amount"]),
            fee=Decimal(data["fee"]),
            total=Decimal(data["total"]),
            masked_account=data["masked_account"],
            status=Status(data["status"]),
        )
