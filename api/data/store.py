"""The data, held in memory. Starting the server, or calling reset(), loads it fresh."""

import json
from datetime import date, datetime
from pathlib import Path

from api.customers.models import Customer
from api.network.models import Depot, PickupPoint, Service
from api.parcels.models import AddressChange, Claim, PickupRequest, TrackingEvent
from api.parcels.parcel import Parcel
from api.shared.fields import Address

DATA_FILE = Path(__file__).parent / "data.json"


class Store:
    def __init__(self):
        self.reset()

    def reset(self) -> None:
        data = json.loads(DATA_FILE.read_text())

        self.now = datetime.fromisoformat(data["now"])
        self.customers_by_token = {row["token"]: Customer(**row) for row in data["customers"]}
        self.depots = {row["id"]: Depot(**row) for row in data["depots"]}
        self.services = {row["code"]: Service(**row) for row in data["services"]}
        self.pickup_points = {row["id"]: PickupPoint(**row) for row in data["pickup_points"]}
        self.parcels = {row["id"]: self._build_parcel(row) for row in data["parcels"]}

        self.address_changes: list[AddressChange] = []
        self.pickup_requests: list[PickupRequest] = []
        self.claims: list[Claim] = []

    @property
    def today(self) -> date:
        return self.now.date()

    def _build_parcel(self, row: dict) -> Parcel:
        return Parcel(
            id=row["id"],
            customer_id=row["customer_id"],
            sender=row["sender"],
            status=row["status"],
            expected_delivery_date=date.fromisoformat(row["expected_delivery_date"]),
            delivery_address=Address(**row["delivery_address"]),
            delivery_depot_id=row["delivery_depot_id"],
            service=self.services[row["service_code"]],
            events=[TrackingEvent(**event) for event in row["events"]],
        )


store = Store()  # the one store that the whole API uses
