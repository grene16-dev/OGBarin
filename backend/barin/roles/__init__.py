import logging

from backend.barin.roles.barkeep import BarkeepRole
from backend.barin.roles.vendor import VendorRole

ROLE_MAP = {
    "barkeep": BarkeepRole,
    "vendor": VendorRole,
}

logger = logging.getLogger(__name__)
logger.info("Loaded roles: %s", list(ROLE_MAP.keys()))

__all__ = ["BarkeepRole", "VendorRole", "ROLE_MAP"]
