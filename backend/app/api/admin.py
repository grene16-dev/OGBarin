from fastapi import APIRouter
from backend.app.core.seed import seed_tavern_keeper

router = APIRouter()

@router.post("/admin/seed/tavern-keeper")
def seed():
    return seed_tavern_keeper()
