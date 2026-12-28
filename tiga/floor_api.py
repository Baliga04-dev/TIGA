"""Routes for the desks on the Agents page (floor.py): who is working on what, and the log behind it."""
from datetime import datetime, timezone

from fastapi import APIRouter

import floor
import services

router = APIRouter(prefix="/api")


@router.get("/floor")
def get_floor() -> dict:
    """Every desk as it is this second, and the latest work of all of them."""
    store = services.get_store()
    return {"ok": True, **floor.floor(store, datetime.now(timezone.utc)), "log": floor.log(store, limit=30)}


@router.get("/floor/{agent}/log")
def get_log(agent: str) -> dict:
    if agent not in floor.NAMES:
        return {"ok": False, "error": f"There is no agent called {agent}"}
    return {"ok": True, "items": floor.log(services.get_store(), agent, limit=60)}
