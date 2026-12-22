from collections.abc import Callable
from decimal import Decimal

from payflow.factory import GatewayCreator
from payflow.models import Mode, PayFlowError, Payment, Status
from payflow.service import PaymentService
from payflow.simulator import ProviderSimulator
from payflow.validation import parse_amount, validate_order_id


class PayFlowCLI:
    def __init__(
        self,
        service: PaymentService,
        creators: dict[str, GatewayCreator],
        simulator: ProviderSimulator,
        input_fn: Callable[[str], str] = input,
        output_fn: Callable[[str], None] = print,
    ) -> None:
        self._service = service
        self._creators = creators
        self._simulator = simulator
        self._in = input_fn
        self._out = output_fn

    def _ask(self, prompt: str) -> str:
        return self._in(f"{prompt}: ").strip()

    def _confirm(self, prompt: str) -> bool:
        while True:
            ans = self._in(f"{prompt} (y/n): ").strip().lower()
            if ans in ("y", "yes"):
                return True
            if ans in ("n", "no"):
                return False
            self._out("Please enter y or n.")

    def _pick_gateway(self, exclude: str | None = None) -> GatewayCreator:
        options = [
            creator
            for key, creator in sorted(self._creators.items())
            if key != exclude
        ]
        for idx, creator in enumerate(options, start=1):
            self._out(f"  {idx}. {creator.label} ({creator.key})")
        while True:
            raw = self._ask("Gateway")
            if raw.isdecimal() and 1 <= int(raw) <= len(options):
                return options[int(raw) - 1]
            for creator in options:
                if raw.lower() == creator.key:
                    return creator
            self._out("Invalid gateway.")

    def _show(self, payment: Payment) -> None:
        self._out(
            f"{payment.order_id} | {payment.gateway_key} | "
            f"{payment.masked_account} | "
            f"{payment.amount:.2f} + {payment.fee:.2f} = "
            f"{payment.total:.2f} BDT | {payment.status.value}"
        )

    def _attempt(
        self,
        order_id: str,
        amount: Decimal,
        creator: GatewayCreator,
        fallback: bool,
    ) -> None:
        account = self._ask(f"{creator.label} account")
        fee, total, masked = self._service.quote(creator.key, amount, account)
        self._out(f"Fee: {fee:.2f} BDT | Total: {total:.2f} BDT ({masked})")
        if not self._confirm("Confirm payment"):
            self._out("Cancelled.")
            return
        result = self._service.process_payment(
            order_id, creator.key, amount, account
        )
        self._show(result)
        if fallback and result.status is Status.FAILED:
            if self._confirm("Try another gateway"):
                other = self._pick_gateway(exclude=creator.key)
                self._attempt(order_id, amount, other, fallback=False)

    def _new_payment(self) -> None:
        order_id = validate_order_id(self._ask("Order ID"))
        amount = parse_amount(self._ask("Amount (BDT)"))
        existing = self._service.get_payment(order_id)
        if existing is not None and existing.status is Status.SUCCESS:
            existing.require_amount(amount)
            self._out("Already paid. No new charge was made.")
            self._show(existing)
            return
        creator = self._pick_gateway()
        self._attempt(order_id, amount, creator, fallback=True)

    def _show_history(self) -> None:
        items = self._service.list_payments()
        if not items:
            self._out("No payments yet.")
            return
        for item in items:
            self._show(item)

    def _show_summary(self) -> None:
        paid = [
            item
            for item in self._service.list_payments()
            if item.status is Status.SUCCESS
        ]
        for key in sorted(self._creators):
            items = [item for item in paid if item.gateway_key == key]
            total = sum((item.total for item in items), Decimal("0"))
            self._out(f"  {key}: {len(items)} paid, {total:.2f} BDT")

    def _demo_mode(self) -> None:
        for key in sorted(self._creators):
            mode_name = self._simulator.get_mode(key).value
            self._out(f"  {key}: {mode_name}")
        creator = self._pick_gateway()
        modes = list(Mode)
        for idx, mode in enumerate(modes, start=1):
            self._out(f"  {idx}. {mode.value}")
        raw = self._ask("Mode")
        chosen: Mode | None = None
        if raw.isdecimal() and 1 <= int(raw) <= len(modes):
            chosen = modes[int(raw) - 1]
        else:
            for mode in modes:
                if mode.value == raw.upper():
                    chosen = mode
                    break
        if chosen is None:
            self._out("Invalid mode.")
            return
        self._simulator.set_mode(creator.key, chosen)
        self._out(f"{creator.label} mode set to {chosen.value}.")

    def run(self) -> None:
        try:
            while True:
                self._out("\n1. New payment  2. History  3. Demo mode  4. Summary  0. Exit")
                choice = self._ask("Choice")
                if choice == "0":
                    self._out("Goodbye.")
                    return
                try:
                    if choice == "1":
                        self._new_payment()
                    elif choice == "2":
                        self._show_history()
                    elif choice == "3":
                        self._demo_mode()
                    elif choice == "4":
                        self._show_summary()
                    else:
                        self._out("Invalid choice.")
                except PayFlowError as exc:
                    self._out(f"Error: {exc}")
        except (KeyboardInterrupt, EOFError):
            self._out("\nExiting PayFlow.")
