"""Demo customers, addresses and calls that several tests use."""

MILA = {"Authorization": "Bearer lumo-demo-mila-4c81"}
JONAS = {"Authorization": "Bearer lumo-demo-jonas-9f27"}

NEW_ADDRESS = {"street": "Wilgenweg 5", "postal_code": "3512 AA", "city": "Utrecht", "country": "NL"}
BELGIAN_ADDRESS = {"street": "Eikstraat 9", "postal_code": "2018", "city": "Antwerp", "country": "BE"}


def change_address(client, parcel_id, address=NEW_ADDRESS, headers=MILA):
    return client.post(f"/parcels/{parcel_id}/address-changes", json={"new_address": address}, headers=headers)


def get_options(client, parcel_id, headers=MILA):
    return client.get(f"/parcels/{parcel_id}/address-change-options", headers=headers)
