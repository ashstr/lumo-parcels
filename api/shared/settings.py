"""Settings, read once when the server starts."""

import os

# "on" adds one endpoint to the original API: the address-change options.
# Any other value than "on" or "off" stops the server, so a typo can't go unnoticed.
ADDRESS_CHANGE_OPTIONS: bool = {"on": True, "off": False}[os.environ.get("LUMO_ADDRESS_CHANGE_OPTIONS", "off")]
