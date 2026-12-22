from decimal import Decimal

from payflow.factory import GatewayCreator, MobileGateway, PaymentGateway


class BkashGateway(MobileGateway):
    key = "bkash"
    label = "bKash"
    fee_rate = Decimal("0.015")
    min_amount = Decimal("10.00")
    max_amount = Decimal("25000.00")


class BkashCreator(GatewayCreator, key="bkash", label="bKash"):
    def create_gateway(self) -> PaymentGateway:
        return BkashGateway(self._simulator)
