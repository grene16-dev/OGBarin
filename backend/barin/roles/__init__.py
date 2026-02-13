import logging
from typing import Dict

from backend.barin.role_pack import RolePack

ROLE_PACKS: Dict[str, RolePack] = {}


def register_role(pack: RolePack) -> None:
    ROLE_PACKS[str(pack.role_id).strip().lower()] = pack


from backend.barin.roles.barkeep import BARKEEP_PACK, BarkeepRole
from backend.barin.roles.librarian import LIBRARIAN_PACK, LibrarianRole
from backend.barin.roles.vendor import VENDOR_PACK, VendorRole

ROLE_MAP = {
    "barkeep": BarkeepRole,
    "librarian": LibrarianRole,
    "vendor": VendorRole,
}

logger = logging.getLogger(__name__)
logger.info("Loaded roles: %s", list(ROLE_MAP.keys()))

__all__ = [
    "BARKEEP_PACK",
    "BarkeepRole",
    "LIBRARIAN_PACK",
    "LibrarianRole",
    "ROLE_PACKS",
    "ROLE_MAP",
    "VENDOR_PACK",
    "VendorRole",
    "register_role",
]
