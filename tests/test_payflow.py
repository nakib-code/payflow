import ast
from decimal import Decimal
from pathlib import Path
import tempfile
import tokenize
import unittest

from payflow.cli import PayFlowCLI
from payflow.factory import GatewayCreator, PaymentGateway
from payflow.gateways import build_creators
from payflow.models import Mode, PayFlowError, Status
from payflow.service import PaymentService
from payflow.simulator import ProviderSimulator
from payflow.validation import parse_amount

ROOT = Path(__file__).resolve().parents[1]
TRIPLE_QUOTES = ('"' * 3, "'" * 3)


class PayFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.sleeps: list[float] = []
        self.sim = ProviderSimulator(self.base / "provider.json")
        self.creators = build_creators(self.sim)
        self.service = PaymentService(self.base / "payments.json", self.creators, self.sleeps.append)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_fees_and_limits(self) -> None:
        self.assertEqual(self.creators["bkash"].quote(Decimal("100.00"), "01712345678")[0], Decimal("1.50"))
        self.assertEqual(self.creators["nagad"].quote(Decimal("10.00"), "01812345678")[0], Decimal("0.13"))
        self.assertEqual(self.creators["card"].quote(Decimal("50.00"), "4111111111111111")[0], Decimal("1.00"))
        for key, acct, bad in [
            ("bkash", "01712345678", Decimal("9.99")),
            ("bkash", "01712345678", Decimal("25000.01")),
            ("nagad", "01812345678", Decimal("9.99")),
            ("nagad", "01812345678", Decimal("25000.01")),
            ("card", "4111111111111111", Decimal("49.99")),
            ("card", "4111111111111111", Decimal("200000.01")),
        ]:
            with self.assertRaises(PayFlowError):
                self.creators[key].quote(bad, acct)

    def test_account_validation_and_masking(self) -> None:
        self.assertEqual(self.creators["bkash"].quote(Decimal("100.00"), "01712345678")[2], "017*****678")
        self.assertEqual(self.creators["card"].quote(Decimal("100.00"), "4111-1111-1111-1111")[2], "****-****-****-1111")
        for bad in ["01212345678", "0171234567", "abc"]:
            with self.assertRaises(PayFlowError):
                self.creators["bkash"].quote(Decimal("100.00"), bad)
        with self.assertRaises(PayFlowError):
            self.creators["card"].quote(Decimal("100.00"), "4111111111111112")

    def test_invalid_amounts_rejected(self) -> None:
        for bad in ["abc", "0", "-5", "NaN", "Infinity", "10.123", "1e30", 10.5, True]:
            with self.assertRaises(PayFlowError):
                parse_amount(bad)

    def test_auto_registration_and_temporary_gateway(self) -> None:
        self.assertEqual(sorted(self.creators.keys()), ["bkash", "card", "nagad"])

        class TempGateway(PaymentGateway):
            key, label = "temp", "Temp"
            fee_rate, min_amount, max_amount = Decimal("0.01"), Decimal("10.00"), Decimal("100.00")

            def validate_account(self, account: str) -> str:
                return account

            def mask_account(self, account: str) -> str:
                return f"***{account[-2:]}"

        try:
            class TempCreator(GatewayCreator, key="temp", label="Temp"):
                def create_gateway(self) -> PaymentGateway:
                    return TempGateway(self._simulator)

            self.assertIn("temp", build_creators(self.sim))
        finally:
            GatewayCreator.unregister("temp")

    def test_duplicate_order_replays_without_charging(self) -> None:
        first = self.service.process_payment("ORD-1", "bkash", Decimal("100.00"), "01712345678")
        self.sim.set_mode("bkash", Mode.OFFLINE)
        second = self.service.process_payment("ORD-1", "bkash", Decimal("100.00"), "01712345678")
        self.assertEqual(first.status, Status.SUCCESS)
        self.assertEqual(second, first)
        self.assertEqual(self.sleeps, [])
        inputs = iter(["1", "ORD-1", "100", "0"])
        outputs: list[str] = []
        PayFlowCLI(self.service, self.creators, self.sim, lambda _: next(inputs), outputs.append).run()
        joined = "\n".join(outputs)
        self.assertIn("Already paid. No new charge was made.", joined)
        self.assertNotIn("Confirm payment", joined)

    def test_amount_conflict_rejected(self) -> None:
        self.service.process_payment("ORD-2", "bkash", Decimal("100.00"), "01712345678")
        with self.assertRaises(PayFlowError):
            self.service.process_payment("ORD-2", "bkash", Decimal("200.00"), "01712345678")

    def test_offline_retries_then_fallback(self) -> None:
        self.sim.set_mode("bkash", Mode.OFFLINE)
        inputs = iter(["1", "ORD-3", "100", "bkash", "01712345678", "y", "y", "nagad", "01812345678", "y", "0"])
        outputs: list[str] = []
        PayFlowCLI(self.service, self.creators, self.sim, lambda _: next(inputs), outputs.append).run()
        self.assertEqual(self.sleeps, [0.2, 0.4])
        saved = self.service.list_payments()[0]
        self.assertEqual((saved.gateway_key, saved.status), ("nagad", Status.SUCCESS))

    def test_timeout_recovers_immediately(self) -> None:
        self.sim.set_mode("bkash", Mode.TIMEOUT)
        result = self.service.process_payment("ORD-4", "bkash", Decimal("100.00"), "01712345678")
        self.assertEqual(result.status, Status.SUCCESS)

    def test_blackout_stays_pending_then_resolves_online(self) -> None:
        self.sim.set_mode("bkash", Mode.BLACKOUT)
        pending = self.service.process_payment("ORD-5", "bkash", Decimal("100.00"), "01712345678")
        self.assertEqual(pending.status, Status.PENDING)
        self.sim.set_mode("bkash", Mode.ONLINE)
        resolved = self.service.process_payment("ORD-5", "bkash", Decimal("100.00"), "01712345678")
        self.assertEqual(resolved.status, Status.SUCCESS)

    def test_recovery_after_restart(self) -> None:
        self.sim.set_mode("bkash", Mode.BLACKOUT)
        self.service.process_payment("ORD-6", "bkash", Decimal("100.00"), "01712345678")
        restarted_sim = ProviderSimulator(self.base / "provider.json")
        restarted_service = PaymentService(self.base / "payments.json", build_creators(restarted_sim), self.sleeps.append)
        resolved = restarted_service.process_payment("ORD-6", "bkash", Decimal("100.00"), "01712345678")
        self.assertEqual(resolved.status, Status.SUCCESS)

    def test_no_full_account_saved(self) -> None:
        self.service.process_payment("ORD-7", "bkash", Decimal("100.00"), "01798765432")
        self.assertNotIn("01798765432", (self.base / "payments.json").read_text(encoding="utf-8"))

    def test_no_comments_docstrings_or_triple_quotes(self) -> None:
        kinds = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        for path in sorted(ROOT.rglob("*.py")):
            with tokenize.open(path) as source:
                for tok in tokenize.generate_tokens(source.readline):
                    self.assertNotEqual(tok.type, tokenize.COMMENT, f"{path}:{tok.start[0]}")
                    if tokenize.tok_name[tok.type] in ("STRING", "FSTRING_START"):
                        self.assertFalse(tok.string.lstrip("rRbBuUfF").startswith(TRIPLE_QUOTES), str(path))
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, kinds):
                    self.assertIsNone(ast.get_docstring(node), str(path))
