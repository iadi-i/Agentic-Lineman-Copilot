"""'Need more linemen' (backup) requests. See backup.py for the flow."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, field_validator

from .. import backup, database as db, telegram_bot
from ..auth import require_reviewer
from ..config import BACKUP_MAX_COUNT

router = APIRouter(prefix="/api", tags=["backup"])


class BackupCreateIn(BaseModel):
    lineman_id: int
    count: int = Field(..., ge=1, le=BACKUP_MAX_COUNT)
    reason: str = Field("", max_length=500)


class BackupDecisionIn(BaseModel):
    decision: Literal["approve", "reject"]
    approved_count: int | None = Field(None, ge=1, le=BACKUP_MAX_COUNT)
    tools_final: list[str] | None = Field(None, max_length=backup.MAX_TOOLS)
    note: str = Field("", max_length=500)

    @field_validator("tools_final")
    @classmethod
    def _tools(cls, v):
        if v is not None and any(len(x) > backup.MAX_TOOL_LEN for x in v):
            raise ValueError(f"each tool or spare must be at most {backup.MAX_TOOL_LEN} characters")
        return v


class BackupCancelIn(BaseModel):
    lineman_id: int | None = None


class BackupCloseIn(BaseModel):
    note: str = Field("", max_length=300)


def _run(fn, *args):
    try:
        return fn(*args)
    except backup.NotFound as e:
        raise HTTPException(404, str(e))
    except backup.AlreadyPending as e:
        raise HTTPException(409, f"{e} (request {e.request['id']}); cancel it or wait for the supervisor")
    except backup.BackupError as e:
        raise HTTPException(409, str(e))


@router.post("/tickets/{ticket_id}/backup-requests", status_code=201)
def create_backup_request(ticket_id: int, body: BackupCreateIn):
    """Same check the Telegram bot uses: only the ticket's own lineman, only on an accepted, open job."""
    r = _run(backup.create_request, ticket_id, body.lineman_id, body.count, body.reason, None, "website")
    return backup.to_dict(r)


@router.get("/backup-requests")
def list_backup_requests(status: str | None = Query(None, description="comma-separated, e.g. pending,partially_fulfilled"),
                         ticket_id: int | None = Query(None)):
    statuses = [s.strip() for s in status.split(",") if s.strip()] if status else None
    bad = [s for s in statuses or [] if s not in db.BACKUP_STATUSES]
    if bad:
        raise HTTPException(422, f"Unknown status {bad}; valid: {db.BACKUP_STATUSES}")
    return backup.list_requests(statuses, ticket_id)


@router.get("/backup-requests/{request_id}/voice")
def backup_voice(request_id: int):
    """The lineman's voice-note reason, fetched from Telegram on demand."""
    r = db.query_one("SELECT voice_file_id FROM backup_requests WHERE id = ?", (request_id,))
    if not r or not r["voice_file_id"]:
        raise HTTPException(404, "No voice note for this request")
    audio = telegram_bot.download_file(r["voice_file_id"])
    if not audio:
        raise HTTPException(502, "Could not fetch the voice note from Telegram")
    return Response(audio, media_type="audio/ogg", headers={"Cache-Control": "private, max-age=3600"})


@router.get("/backup-settings")
def backup_settings():
    return {"max_count": BACKUP_MAX_COUNT}


@router.post("/backup-requests/{request_id}/decision", dependencies=[Depends(require_reviewer)])
def decide_backup_request(request_id: int, body: BackupDecisionIn):
    r = _run(backup.decide, request_id, body.decision, body.approved_count, body.tools_final, body.note)
    return {**backup.to_dict(r), "dispatch": r.get("dispatch"), "telegram_sent": r.get("telegram_sent")}


@router.post("/backup-requests/{request_id}/cancel")
def cancel_backup_request(request_id: int, body: BackupCancelIn | None = None):
    return backup.to_dict(_run(backup.cancel, request_id, body.lineman_id if body else None))


@router.post("/backup-requests/{request_id}/dispatch", dependencies=[Depends(require_reviewer)])
def retry_backup_dispatch(request_id: int):
    """Partially fulfilled: look again for free linemen."""
    return _run(backup.dispatch, request_id)


class BackupAssignIn(BaseModel):
    lineman_id: int
    note: str = Field("", max_length=300)


@router.get("/backup-requests/{request_id}/candidates")
def backup_candidates(request_id: int):
    """All approved linemen the supervisor can add by hand, including busy ones (marked)."""
    return _run(backup.crew_candidates, request_id)


@router.post("/backup-requests/{request_id}/assign", dependencies=[Depends(require_reviewer)])
def assign_backup(request_id: int, body: BackupAssignIn):
    """Supervisor adds a lineman of his choice as backup (even a busy one); it shows on the work order."""
    return _run(backup.assign_by_supervisor, request_id, body.lineman_id, body.note.strip())


@router.post("/backup-requests/{request_id}/close", dependencies=[Depends(require_reviewer)])
def close_backup_request(request_id: int, body: BackupCloseIn | None = None):
    return backup.to_dict(_run(backup.close, request_id, body.note if body else ""))
