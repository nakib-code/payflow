import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from payflow.cli import PayFlowCLI
from payflow.gateways import build_creators
from payflow.models import PayFlowError, Status
from payflow.service import PaymentService
from payflow.simulator import ProviderSimulator
from payflow.storage import read_json
from payflow.validation import validate_order_id

MOBILE = "01712345678"


class MoreTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.simulator = ProviderSimulator(self.folder / "provider.json")
        self.creators = build_creators(self.simulator)
        self.service = PaymentService(
            self.folder / "payments.json", self.creators, lambda _: None
        )

    def run_cli(self, *answers: str) -> str:
        replies = iter(answers)
        lines: list[str] = []
        PayFlowCLI(
            self.service,
            self.creators,
            self.simulator,
            lambda _: next(replies),
            lines.append,
        ).run()
        return "\n".join(lines)

    def pay(self, order_id: str, key: str = "bkash") -> Status:
        payment = self.service.process_payment(order_id, key, Decimal("100"), MOBILE)
        return payment.status

    def test_nagad_payment(self) -> None:
        self.assertIs(self.pay("N-1", "nagad"), Status.SUCCESS)

    def test_bad_order_ids(self) -> None:
        for value in ("", "ab", "a b c", "x" * 41):
            with self.assertRaises(PayFlowError):
                validate_order_id(value)

    def test_unknown_gateway(self) -> None:
        with self.assertRaises(PayFlowError):
            self.pay("U-1", "none")

    def test_damaged_file(self) -> None:
        path = self.folder / "payments.json"
        for text in ("{bad", "[]"):
            path.write_text(text, encoding="utf-8")
            with self.assertRaises(PayFlowError):
                read_json(path)

    def test_cancel_saves_nothing(self) -> None:
        self.run_cli("1", "C-1", "100", "bkash", MOBILE, "n", "0")
        self.assertIsNone(self.service.get_payment("C-1"))

    def test_already_paid_message(self) -> None:
        self.pay("P-1")
        self.assertIn("Already paid", self.run_cli("1", "P-1", "100", "0"))

    def test_summary(self) -> None:
        self.pay("S-1")
        self.assertIn("bkash: 1 paid, 101.50 BDT", self.run_cli("4", "0"))

    def test_odd_digit_does_not_crash(self) -> None:
        output = self.run_cli("3", "\u00b2", "bkash", "\u00b2", "0")
        self.assertIn("Invalid mode", output)

    def test_end_of_input_exits(self) -> None:
        def closed(_: str) -> str:
            raise EOFError

        lines: list[str] = []
        PayFlowCLI(
            self.service, self.creators, self.simulator, closed, lines.append
        ).run()
        self.assertIn("Exiting", lines[-1])
