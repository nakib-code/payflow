from decimal import Decimal

from payflow.factory import GatewayCreator, MobileGateway, PaymentGateway


class NagadGateway(MobileGateway):
    key = "nagad"
    label = "Nagad"
    fee_rate = Decimal("0.0125")
    min_amount = Decimal("10.00")
    max_amount = Decimal("25000.00")


class NagadCreator(GatewayCreator, key="nagad", label="Nagad"):
    def create_gateway(self) -> PaymentGateway:
        return NagadGateway(self._simulator)
