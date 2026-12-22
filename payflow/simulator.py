from decimal import Decimal
from pathlib import Path

from payflow.models import Mode, Outcome
from payflow.storage import read_json, write_json_atomic


class ProviderSimulator:
    def __init__(self, ledger_path: Path) -> None:
        self._path = ledger_path
        self._modes: dict[str, Mode] = {}

    def set_mode(self, gateway_key: str, mode: Mode) -> None:
        self._modes[gateway_key] = mode

    def get_mode(self, gateway_key: str) -> Mode:
        return self._modes.get(gateway_key, Mode.ONLINE)

    def charge(self, gateway_key: str, reference: str, total: Decimal) -> Outcome:
        ledger = read_json(self._path)
        if reference in ledger:
            return Outcome.SUCCESS
        mode = self.get_mode(gateway_key)
        if mode is Mode.OFFLINE:
            return Outcome.UNAVAILABLE
        ledger[reference] = {
            "gateway_key": gateway_key,
            "total": f"{total:.2f}",
        }
        write_json_atomic(self._path, ledger)
        if mode in (Mode.TIMEOUT, Mode.BLACKOUT):
            return Outcome.TIMEOUT
        return Outcome.SUCCESS

    def lookup(self, gateway_key: str, reference: str) -> Outcome:
        if self.get_mode(gateway_key) in (Mode.OFFLINE, Mode.BLACKOUT):
            return Outcome.UNAVAILABLE
        if reference in read_json(self._path):
            return Outcome.FOUND
        return Outcome.NOT_FOUND
