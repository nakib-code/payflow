from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from payflow.factory import GatewayCreator
from payflow.models import Outcome, PayFlowError, Payment, Status
from payflow.storage import read_json, write_json_atomic
from payflow.validation import validate_order_id

RETRY_DELAYS: tuple[float, ...] = (0.2, 0.4)


class PaymentService:
    def __init__(
        self,
        payments_path: Path,
        creators: dict[str, GatewayCreator],
        sleep_fn: Callable[[float], None],
    ) -> None:
        self._path = payments_path
        self._creators = creators
        self._sleep = sleep_fn

    def _creator(self, key: str) -> GatewayCreator:
        if key not in self._creators:
            raise PayFlowError(f"Unknown gateway: {key}")
        return self._creators[key]

    def _save(self, payment: Payment) -> Payment:
        data = read_json(self._path)
        data[payment.order_id] = payment.to_dict()
        write_json_atomic(self._path, data)
        return payment

    def get_payment(self, order_id: str) -> Payment | None:
        raw = read_json(self._path).get(order_id)
        if raw is None:
            return None
        return Payment.from_dict(raw)

    def list_payments(self) -> list[Payment]:
        return [Payment.from_dict(v) for v in read_json(self._path).values()]

    def quote(
        self,
        gateway_key: str,
        amount: Decimal,
        account: str,
    ) -> tuple[Decimal, Decimal, str]:
        return self._creator(gateway_key).quote(amount, account)

    def _lookup_pending(self, payment: Payment) -> Payment:
        ref = f"{payment.order_id}:{payment.gateway_key}"
        outcome = self._creator(payment.gateway_key).lookup(ref)
        if outcome is Outcome.FOUND:
            return self._save(replace(payment, status=Status.SUCCESS))
        if outcome is Outcome.NOT_FOUND:
            return self._save(replace(payment, status=Status.FAILED))
        return payment

    def process_payment(
        self,
        order_id: str,
        gateway_key: str,
        amount: Decimal,
        account: str,
    ) -> Payment:
        clean_id = validate_order_id(order_id)
        creator = self._creator(gateway_key)
        fee, total, masked = creator.quote(amount, account)
        existing = self.get_payment(clean_id)
        if existing is not None:
            existing.require_amount(amount)
            if existing.status is Status.SUCCESS:
                return existing
            if existing.status is Status.PENDING:
                return self._lookup_pending(existing)
        pending = self._save(
            Payment(
                order_id=clean_id,
                gateway_key=gateway_key,
                amount=amount,
                fee=fee,
                total=total,
                masked_account=masked,
                status=Status.PENDING,
            )
        )
        ref = f"{clean_id}:{gateway_key}"
        outcome = creator.charge(ref, total)
        for delay in RETRY_DELAYS:
            if outcome is not Outcome.UNAVAILABLE:
                break
            self._sleep(delay)
            outcome = creator.charge(ref, total)
        if outcome is Outcome.SUCCESS:
            return self._save(replace(pending, status=Status.SUCCESS))
        if outcome is Outcome.TIMEOUT:
            return self._lookup_pending(pending)
        return self._save(replace(pending, status=Status.FAILED))
