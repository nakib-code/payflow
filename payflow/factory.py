from abc import ABC, abstractmethod
from decimal import Decimal, ROUND_HALF_UP

from payflow.models import Outcome, PayFlowError
from payflow.simulator import ProviderSimulator
from payflow.validation import CENT, mask_mobile, validate_mobile


class PaymentGateway(ABC):
    key: str
    label: str
    fee_rate: Decimal
    min_amount: Decimal
    max_amount: Decimal

    def __init__(self, simulator: ProviderSimulator) -> None:
        self._simulator = simulator

    @abstractmethod
    def validate_account(self, account: str) -> str:
        pass

    @abstractmethod
    def mask_account(self, account: str) -> str:
        pass

    def fee(self, amount: Decimal) -> Decimal:
        if amount < self.min_amount or amount > self.max_amount:
            raise PayFlowError(
                f"{self.label} limit is "
                f"{self.min_amount:.2f}-{self.max_amount:.2f} BDT."
            )
        return (amount * self.fee_rate).quantize(CENT, rounding=ROUND_HALF_UP)

    def charge(self, reference: str, total: Decimal) -> Outcome:
        return self._simulator.charge(self.key, reference, total)

    def lookup(self, reference: str) -> Outcome:
        return self._simulator.lookup(self.key, reference)


class MobileGateway(PaymentGateway):
    def validate_account(self, account: str) -> str:
        return validate_mobile(account, self.label)

    def mask_account(self, account: str) -> str:
        return mask_mobile(account, self.label)


class GatewayCreator(ABC):
    key: str = ""
    label: str = ""
    _registry: dict[str, type["GatewayCreator"]] = {}

    def __init_subclass__(
        cls,
        key: str | None = None,
        label: str | None = None,
        **kwargs: object,
    ) -> None:
        super().__init_subclass__(**kwargs)
        if key is None:
            return
        if key in GatewayCreator._registry:
            raise PayFlowError(f"Duplicate gateway key: {key}")
        cls.key = key
        cls.label = label or key
        GatewayCreator._registry[key] = cls

    def __init__(self, simulator: ProviderSimulator) -> None:
        self._simulator = simulator

    @abstractmethod
    def create_gateway(self) -> PaymentGateway:
        pass

    def quote(self, amount: Decimal, account: str) -> tuple[Decimal, Decimal, str]:
        gateway = self.create_gateway()
        cleaned = gateway.validate_account(account)
        fee = gateway.fee(amount)
        return fee, amount + fee, gateway.mask_account(cleaned)

    def charge(self, reference: str, total: Decimal) -> Outcome:
        return self.create_gateway().charge(reference, total)

    def lookup(self, reference: str) -> Outcome:
        return self.create_gateway().lookup(reference)

    @classmethod
    def registered(cls) -> dict[str, type["GatewayCreator"]]:
        return dict(cls._registry)

    @classmethod
    def unregister(cls, key: str) -> None:
        cls._registry.pop(key, None)
