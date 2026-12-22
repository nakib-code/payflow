from pathlib import Path
import time

from payflow.cli import PayFlowCLI
from payflow.gateways import build_creators
from payflow.service import PaymentService
from payflow.simulator import ProviderSimulator


def main() -> None:
    data_dir = Path(__file__).resolve().parent / "data"
    simulator = ProviderSimulator(data_dir / "provider.json")
    creators = build_creators(simulator)
    service = PaymentService(data_dir / "payments.json", creators, time.sleep)
    PayFlowCLI(service, creators, simulator).run()


if __name__ == "__main__":
    main()
