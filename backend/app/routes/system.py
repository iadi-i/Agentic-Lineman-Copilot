"""Linemen, agent log, planner queue, stats and reviewer login."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from typing import Literal

from pydantic import BaseModel, Field

from .. import agents, database as db, escalation, messages, registration, storage, telegram_bot
from ..auth import require_reviewer, verify

router = APIRouter(prefix="/api", tags=["system"])


class PinIn(BaseModel):
    pin: str


class LinemanIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=60)
    phone: str = Field("", max_length=20)
    language: Literal["odia", "hindi", "english"]
    base_village: str = Field(..., min_length=1, max_length=60)


class ApproveIn(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=60)
    phone: str | None = Field(None, max_length=20)
    language: Literal["odia", "hindi", "english"] | None = None
    base_village: str | None = Field(None, max_length=60)


class RejectIn(BaseModel):
    note: str = Field("", max_length=300)


def _reg(fn, *args):
    try:
        return fn(*args)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except registration.RegistrationError as e:
        raise HTTPException(409, str(e))


@router.get("/villages")
def list_villages():
    """Places a lineman can be based at (villages / localities with transformers)."""
    return registration.villages()


@router.get("/linemen/registrations")
def list_registrations():
    """New linemen who registered on Telegram and wait for approval."""
    return registration.pending()


@router.post("/linemen", status_code=201, dependencies=[Depends(require_reviewer)])
def add_lineman(body: LinemanIn):
    """Supervisor adds a lineman (active at once; no limit on how many). He links Telegram with /start <ID>."""
    lm = _reg(registration.add_by_supervisor, body.name, body.phone.strip() or None, body.language, body.base_village)
    return {"id": lm["id"], "name": lm["name"], "start_command": f"/start {lm['id']}"}


@router.post("/linemen/{lineman_id}/approve", dependencies=[Depends(require_reviewer)])
def approve_lineman(lineman_id: int, body: ApproveIn):
    lm = _reg(registration.approve, lineman_id, body.name, body.phone, body.language, body.base_village)
    return {"id": lm["id"], "name": lm["name"], "status": "active", "telegram_sent": lm["telegram_sent"]}


@router.post("/linemen/{lineman_id}/reject", dependencies=[Depends(require_reviewer)])
def reject_lineman(lineman_id: int, body: RejectIn):
    return _reg(registration.reject, lineman_id, body.note)


@router.get("/linemen")
def list_linemen():
    """Active linemen (the ones who get work). Pending registrations: GET /api/linemen/registrations."""
    rows = db.query_all("SELECT id, name, phone, language, chat_lang, base_village, linked_at, telegram_chat_id, registered_via"
                        f" FROM linemen WHERE {db.ACTIVE_LINEMAN} ORDER BY id")
    for r in rows:
        r["linked"] = r.pop("telegram_chat_id") is not None  # chat ids stay server-side
        r["language"] = messages.lang_of(r)                    # the language he chose in Telegram, if any
        r["lang_chosen"] = bool(r.pop("chat_lang"))
        r["open_tickets"] = db.query_one(
            "SELECT COUNT(*) n FROM tickets WHERE lineman_id = ? AND status != 'closed'", (r["id"],))["n"]
        # Sent as backup on someone else's open job: he is on a job too.
        bj = db.query_all("SELECT t.wo_number FROM ticket_crew c JOIN tickets t ON t.id = c.ticket_id"
                          " WHERE c.lineman_id = ? AND c.role = 'backup' AND c.status = 'assigned'"
                          " AND t.status NOT IN ('closed','escalated')", (r["id"],))
        r["backup_jobs"] = [b["wo_number"] for b in bj]
        r["on_job"] = bool(r["open_tickets"] or bj)
        p = db.query_one("SELECT COUNT(*) AS n, COALESCE(SUM(percent), 0) AS total FROM penalties WHERE lineman_id = ?",
                         (r["id"],))
        r["penalty_count"], r["penalty_total_pct"] = int(p["n"]), float(p["total"])
    return rows


@router.get("/penalties")
def list_penalties(limit: int = Query(200, ge=1, le=1000)):
    return escalation.penalties(limit)


@router.get("/response-settings")
def response_settings():
    from ..config import MAX_DECLINES, RESPONSE_TIMEOUT_SECONDS
    return {"response_timeout_seconds": RESPONSE_TIMEOUT_SECONDS, "max_declines": MAX_DECLINES,
            "penalty_min": escalation.PENALTY_MIN, "penalty_max": escalation.PENALTY_MAX}


class ReassignIn(BaseModel):
    to_lineman_id: int


@router.post("/linemen/{lineman_id}/unlink", dependencies=[Depends(require_reviewer)])
def unlink_lineman(lineman_id: int):
    """Supervisor removes a lineman's Telegram link (e.g. he left the job). He is told on Telegram first."""
    result = telegram_bot.unlink_lineman(lineman_id, by="supervisor")
    if result is None:
        raise HTTPException(404, "Lineman not found")
    return result


@router.post("/linemen/{lineman_id}/reassign", dependencies=[Depends(require_reviewer)])
def reassign_lineman_tickets(lineman_id: int, body: ReassignIn):
    try:
        moved = agents.reassign_open_tickets(lineman_id, body.to_lineman_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"moved": moved}


@router.get("/agent-log")
def agent_log(limit: int = Query(60, ge=1, le=500), after_id: int = Query(0, ge=0)):
    return db.query_all("SELECT * FROM agent_log WHERE id > ? ORDER BY id DESC LIMIT ?", (after_id, limit))


@router.get("/queue")
def maintenance_queue():
    return agents.rank_queue()


@router.get("/stats")
def stats():
    today = datetime.now(timezone.utc).date().isoformat()
    # One round trip (matters when the database is a remote Supabase instance).
    c = db.query_one(
        "SELECT (SELECT COUNT(*) FROM transformers) AS monitored,"
        " (SELECT COUNT(*) FROM transformers WHERE status='Critical') AS critical,"
        " (SELECT COUNT(*) FROM transformers WHERE status='Watch') AS watch,"
        " (SELECT COUNT(*) FROM tickets WHERE status != 'closed') AS open_tickets,"
        " (SELECT COUNT(*) FROM tickets WHERE status='pending_review') AS pending_review,"
        " (SELECT COUNT(*) FROM tickets WHERE status IN ('reason_review','penalty_review','supervisor_assign'))"
        " AS needs_supervisor,"
        " (SELECT COUNT(*) FROM tickets WHERE status='awaiting_response') AS awaiting_response,"
        " (SELECT COUNT(*) FROM backup_requests WHERE status='pending') AS backup_pending,"
        " (SELECT COUNT(*) FROM tickets WHERE status='closed' AND updated_at >= ?) AS closed_today,"
        " (SELECT COUNT(*) FROM linemen WHERE status = 'pending') AS pending_registrations,"
        f" (SELECT COUNT(*) FROM linemen WHERE telegram_chat_id IS NOT NULL AND {db.ACTIVE_LINEMAN}) AS linemen_linked",
        (today,))
    return {
        **{k: int(v) for k, v in c.items()},
        "storage": {"database": "Supabase Postgres" if db.IS_PG else "SQLite (local)",
                    "photos": "Supabase Storage" if storage.USE_SUPABASE else "local folder"},
        "telegram": {"enabled": telegram_bot.state["enabled"], "running": telegram_bot.state["running"],
                     "bot_username": telegram_bot.state["bot_username"],
                     "last_error": telegram_bot.state["last_error"]},
    }


@router.post("/auth/verify")
def verify_pin(body: PinIn, request: Request):
    if not verify(body.pin, request):
        raise HTTPException(401, "Wrong PIN")
    return {"ok": True}
