from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from .. import agents, backup, database as db, escalation
from ..auth import require_reviewer
from ..config import MAX_PHOTO_BYTES

router = APIRouter(prefix="/api/tickets", tags=["tickets"])


class ReviewIn(BaseModel):
    decision: Literal["approve", "reject", "escalate"]
    note: str = Field("", max_length=500)


class RespondIn(BaseModel):
    """Lineman's answer entered on the website (demo / phone call fallback, like simulate-photo)."""
    action: Literal["accept", "decline"]
    reason: str = Field("", max_length=500)


class ReasonReviewIn(BaseModel):
    decision: Literal["accept", "reject"]
    note: str = Field("", max_length=500)
    next_lineman_id: int | None = None   # who gets the job next; None = nearest free lineman


class PenaltyIn(BaseModel):
    percent: float = Field(..., ge=escalation.PENALTY_MIN, le=escalation.PENALTY_MAX)
    note: str = Field("", max_length=500)
    next_lineman_id: int | None = None   # who gets the job next; None = nearest free lineman


class AssignIn(BaseModel):
    lineman_id: int
    note: str = Field("", max_length=500)


def _flow(fn, *args):
    try:
        return fn(*args)
    except escalation.FlowError as e:
        raise HTTPException(409, str(e))


def _get(ticket_id: int) -> dict:
    t = db.query_one("SELECT * FROM tickets WHERE id = ?", (ticket_id,))
    if not t:
        raise HTTPException(404, f"Ticket {ticket_id} not found")
    return t


@router.get("")
def list_tickets(status: str | None = Query(None)):
    if status:
        statuses = [s.strip() for s in status.split(",")]
        bad = [s for s in statuses if s not in db.VALID_TICKET_STATUSES]
        if bad:
            raise HTTPException(422, f"Unknown status {bad}; valid: {db.VALID_TICKET_STATUSES}")
        marks = ",".join("?" * len(statuses))
        rows = db.query_all(f"SELECT * FROM tickets WHERE status IN ({marks}) ORDER BY updated_at DESC", statuses)
    else:
        rows = db.query_all("SELECT * FROM tickets ORDER BY id DESC")
    maps = db.lookup_maps()
    states = db.backup_state_by_ticket()
    return [_with_backup(db.ticket_to_dict(r, maps), states) for r in rows]


def _with_backup(t: dict, states: dict[int, str]) -> dict:
    # backup_pending: a lineman asked for more linemen and the supervisor has not decided yet.
    t["backup_state"] = states.get(t["id"])
    t["backup_pending"] = t["backup_state"] == "pending"
    return t


@router.get("/{ticket_id}")
def get_ticket(ticket_id: int):
    t = db.ticket_to_dict(_get(ticket_id))
    t["history"] = db.query_all("SELECT event, detail, created_at FROM ticket_events WHERE ticket_id = ? ORDER BY id",
                                (ticket_id,))
    t["attempts"] = escalation.attempts_for(ticket_id)
    _with_backup(t, db.backup_state_by_ticket())
    t["crew"] = [{"name": c["name"], "role": c["role"], "telegram_sent": bool(c["telegram_sent"]), "lineman_id": c["lineman_id"]}
                 for c in backup.crew_for(ticket_id)]
    t["backup_requests"] = backup.list_requests(ticket_id=ticket_id)
    return t


@router.get("/{ticket_id}/candidates")
def assign_candidates(ticket_id: int):
    """Linemen the supervisor can pick, nearest first (everyone, including those who declined)."""
    t = _get(ticket_id)
    tx = db.query_one("SELECT lat, lng FROM transformers WHERE id = ?", (t["transformer_id"],))
    asked = {a["lineman_id"]: a["outcome"] for a in escalation.attempts_for(ticket_id)}
    out = []
    for lm in db.query_all("SELECT id, name, base_village, base_lat, base_lng, telegram_chat_id FROM linemen"
                           f" WHERE {db.ACTIVE_LINEMAN}"):
        out.append({"id": lm["id"], "name": lm["name"], "base_village": lm["base_village"],
                    "linked": lm["telegram_chat_id"] is not None, "previous_outcome": asked.get(lm["id"]),
                    "distance_km": round(agents.haversine_km(tx["lat"], tx["lng"], lm["base_lat"], lm["base_lng"]), 1)})
    return sorted(out, key=lambda c: c["distance_km"])


@router.post("/{ticket_id}/respond", dependencies=[Depends(require_reviewer)])
def respond(ticket_id: int, body: RespondIn):
    _get(ticket_id)
    if body.action == "accept":
        return _flow(escalation.accept, ticket_id, None, None, "website")
    return _flow(escalation.decline, ticket_id, body.reason, None, None, "website")


@router.post("/{ticket_id}/reason-review", dependencies=[Depends(require_reviewer)])
def reason_review(ticket_id: int, body: ReasonReviewIn):
    _get(ticket_id)
    return _flow(escalation.review_reason, ticket_id, body.decision, body.note.strip(), body.next_lineman_id)


@router.post("/{ticket_id}/penalty", dependencies=[Depends(require_reviewer)])
def penalty(ticket_id: int, body: PenaltyIn):
    _get(ticket_id)
    return _flow(escalation.apply_penalty, ticket_id, body.percent, body.note.strip(), body.next_lineman_id)


@router.post("/{ticket_id}/assign", dependencies=[Depends(require_reviewer)])
def assign(ticket_id: int, body: AssignIn):
    _get(ticket_id)
    return _flow(escalation.supervisor_assign, ticket_id, body.lineman_id, body.note.strip())


@router.post("/{ticket_id}/review", dependencies=[Depends(require_reviewer)])
def review(ticket_id: int, body: ReviewIn):
    t = _get(ticket_id)
    if t["status"] != "pending_review":
        raise HTTPException(409, f"Ticket is '{t['status']}', only 'pending_review' tickets can be reviewed")
    return agents.apply_review(ticket_id, body.decision, body.note.strip())


@router.post("/{ticket_id}/simulate-photo", dependencies=[Depends(require_reviewer)])
async def simulate_photo(ticket_id: int, file: UploadFile = File(...)):
    """Demo fallback: upload a photo from the browser as if the lineman had sent it on Telegram."""
    t = _get(ticket_id)
    if t["status"] not in ("assigned", "awaiting_photo", "retake"):
        raise HTTPException(409, f"Ticket is '{t['status']}', it is not waiting for a photo")
    data = await file.read(MAX_PHOTO_BYTES + 1)
    try:
        suggestion = agents.verification_agent(ticket_id, data, source="browser upload (simulated Telegram)")
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"ok": True, "ai_suggestion": suggestion}


@router.post("/{ticket_id}/resend", dependencies=[Depends(require_reviewer)])
def resend(ticket_id: int):
    """Retry sending the work order on Telegram (e.g. after the lineman pressed Start)."""
    t = _get(ticket_id)
    if t["status"] != "assigned":
        raise HTTPException(409, "Only 'assigned' tickets can be re-sent")
    return {"sent": agents.deliver_ticket(ticket_id)}
