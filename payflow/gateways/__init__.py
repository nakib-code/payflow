import importlib
import pkgutil

from payflow.factory import GatewayCreator
from payflow.simulator import ProviderSimulator


def build_creators(simulator: ProviderSimulator) -> dict[str, GatewayCreator]:
    for info in pkgutil.iter_modules(__path__):
        importlib.import_module(f"{__name__}.{info.name}")
    registered = sorted(GatewayCreator.registered().items())
    return {key: cls(simulator) for key, cls in registered}
