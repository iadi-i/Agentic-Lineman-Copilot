"""Response, penalty and re-assignment flow for work orders.

    1. ALERT          The work order goes to the nearest lineman with ✅ Accept and ❌ Reject buttons
                      (Reject asks him for a reason, which goes to the supervisor).
    2. NORMAL TICKET  No answer within RESPONSE_TIMEOUT_SECONDS -> a ticket with the same two options:
                      ✅ Accept, or ❌ Reject with a reason. No answer again -> the supervisor
                      gets it as "No response".
    3. SUPERVISOR     verifies the reason on the website:
                        reason accepted -> no penalty, the job goes to the next lineman
                        reason rejected -> PENALTY TICKET to the same lineman
    4. PENALTY TICKET ✅ Accept, or ❌ Reject. Reject (or no answer) -> the supervisor applies a pay
                      deduction of 5-10 %, the lineman gets a text, and the job goes to the next lineman.
    5. NEXT LINEMAN   The nearest available linked lineman who has not been asked yet gets the same
                      flow. After MAX_DECLINES (3) linemen have declined, the ticket waits for the
                      supervisor to assign someone personally; that assignment cannot be declined.

Each lineman asked is one row in `ticket_attempts`; every deduction is a row in `penalties`.
All state changes go through `_lock`, because the Telegram thread, the timeout watcher and web
requests can act on the same ticket at the same moment.
"""
import logging
import threading
from datetime import datetime, timedelta, timezone

from . import backup, database as db, messages, telegram_bot
from .config import MAX_DECLINES, RESPONSE_TIMEOUT_SECONDS

log = logging.getLogger("escalation")

PENALTY_MIN, PENALTY_MAX = 5.0, 10.0
LEVEL_NAMES = {0: "Alert", 1: "Normal ticket", 2: "Penalty ticket"}
BUSY_STATUSES = ("awaiting_response", "awaiting_photo", "retake", "pending_review", "reason_review", "penalty_review")
NO_RESPONSE = "No response (timed out)"

_lock = threading.RLock()
_stop = threading.Event()


class FlowError(ValueError):
    """The action does not fit the ticket's current state (the API turns it into HTTP 409)."""


# ------------------------------------------------------------------ helpers

def _due() -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=RESPONSE_TIMEOUT_SECONDS)).isoformat(timespec="seconds")


def _mins() -> int:
    return max(1, round(RESPONSE_TIMEOUT_SECONDS / 60))


def _ticket(ticket_id: int) -> dict:
    t = db.query_one("SELECT * FROM tickets WHERE id = ?", (ticket_id,))
    if not t:
        raise FlowError(f"Ticket {ticket_id} not found")
    return t


def _lineman(lineman_id) -> dict | None:
    return db.query_one("SELECT * FROM linemen WHERE id = ?", (lineman_id,)) if lineman_id else None


def _log(message: str, t: dict) -> None:
    from . import agents
    agents.log_step("Response Agent", message, None, None, t["transformer_id"], t["id"])


def keyboard(ticket_id: int, level: int) -> dict:
    """Telegram inline buttons for the notice at `level` (0 alert, 1 normal ticket, 2 penalty ticket)."""
    accept = {"text": "✅ Accept", "callback_data": f"acc:{ticket_id}:{level}"}
    # Alert and normal ticket: Reject asks for a reason (sent to the supervisor).
    # Penalty ticket: Reject is final and leads to the deduction.
    action = "rsn" if level < 2 else "rej"
    row = [accept, {"text": "❌ Reject", "callback_data": f"{action}:{ticket_id}:{level}"}]
    return {"inline_keyboard": [row]}


def _tell(lm: dict | None, key: str, reply_markup: dict | None = None, extra: str = "", **kw) -> bool:
    """Text (and voice) to the lineman in his language. Returns True if Telegram accepted it."""
    if not lm or not lm["telegram_chat_id"]:
        return False
    lang = messages.lang_of(lm)
    text = messages.reply(key, lang, **kw) + extra
    ok = telegram_bot.send_message(lm["telegram_chat_id"], text, reply_markup)
    if ok:
        telegram_bot.send_voice_later(lm["telegram_chat_id"], messages.reply(key, lang, **kw), lang)
    return ok


def _open_attempt(t: dict, lineman_id: int, outcome: str = "open") -> None:
    db.execute("INSERT INTO ticket_attempts (ticket_id, lineman_id, attempt_no, outcome, created_at) VALUES (?,?,?,?,?)",
               (t["id"], lineman_id, t["attempt_no"] or 1, outcome, db.now_iso()))


def _current_attempt(ticket_id: int) -> dict | None:
    return db.query_one("SELECT * FROM ticket_attempts WHERE ticket_id = ? AND outcome = 'open' ORDER BY id DESC LIMIT 1",
                        (ticket_id,))


def _close_attempt(ticket_id: int, outcome: str, **fields) -> None:
    a = _current_attempt(ticket_id)
    if a:
        db.update_row("ticket_attempts", "id", a["id"], {"outcome": outcome, "closed_at": db.now_iso(), **fields})


def _update_attempt(ticket_id: int, **fields) -> None:
    a = _current_attempt(ticket_id)
    if a:
        db.update_row("ticket_attempts", "id", a["id"], fields)


# ------------------------------------------------------------------ delivery hook

def on_delivered(ticket_id: int) -> str:
    """Called by agents.deliver_ticket after Telegram accepted the work order. Returns the new status."""
    with _lock:
        t = _ticket(ticket_id)
        if t["supervisor_assigned"]:
            db.set_ticket_status(ticket_id, "awaiting_photo", response_due_at=None)
            return "awaiting_photo"
        if not _current_attempt(ticket_id):
            _open_attempt(t, t["lineman_id"])
        db.update_row("tickets", "id", ticket_id, {"notice_level": 0, "response_due_at": _due()})
        db.set_ticket_status(ticket_id, "awaiting_response")
        return "awaiting_response"


def delivery_markup(t: dict) -> dict | None:
    """Buttons to attach to the work order message itself."""
    return backup.button(t["id"]) if t["supervisor_assigned"] else keyboard(t["id"], 0)


# ------------------------------------------------------------------ lineman actions

def _check_lineman(t: dict, lineman_id: int | None, level: int | None, source: str = "telegram") -> None:
    # On the website the supervisor may also record an answer for an 'assigned' ticket
    # (Telegram not delivered, lineman answered by phone).
    ok = ("awaiting_response", "assigned") if source != "telegram" else ("awaiting_response",)
    if t["status"] not in ok:
        raise FlowError(f"{t['wo_number']} is '{t['status']}', it is not waiting for the lineman's answer")
    if lineman_id is not None and lineman_id != t["lineman_id"]:
        raise FlowError("This work order now belongs to another lineman")
    if level is not None and level != (t["notice_level"] or 0):
        raise FlowError("That button is from an older notice")


def accept(ticket_id: int, lineman_id: int | None = None, level: int | None = None, source: str = "telegram") -> dict:
    with _lock:
        t = _ticket(ticket_id)
        _check_lineman(t, lineman_id, level, source)
        if not _current_attempt(ticket_id):
            _open_attempt(t, t["lineman_id"])
        _close_attempt(ticket_id, "accepted")
        db.set_ticket_status(ticket_id, "awaiting_photo", response_due_at=None)
        lm = _lineman(t["lineman_id"])
        _log(f"{t['wo_number']}: {lm['name'] if lm else 'lineman'} accepted the "
             f"{LEVEL_NAMES[t['notice_level'] or 0].lower()} (via {source}).", t)
        _tell(lm, "accepted", backup.button(ticket_id), wo=t["wo_number"])
        return {"status": "awaiting_photo"}


def decline(ticket_id: int, reason: str = "", lineman_id: int | None = None, level: int | None = None,
            source: str = "telegram") -> dict:
    """'Reject' with a reason on an alert / normal ticket, or 'Reject' on a penalty ticket."""
    reason = (reason or "").strip()[:500]
    with _lock:
        t = _ticket(ticket_id)
        _check_lineman(t, lineman_id, level, source)
        if not _current_attempt(ticket_id):
            _open_attempt(t, t["lineman_id"])
        lm = _lineman(t["lineman_id"])
        who = lm["name"] if lm else "Lineman"
        if (t["notice_level"] or 0) >= 2:
            db.set_ticket_status(ticket_id, "penalty_review", response_due_at=None)
            db.add_ticket_event(ticket_id, "penalty_ticket_rejected", reason)
            _log(f"{t['wo_number']}: {who} rejected the penalty ticket (via {source}). Supervisor to set the deduction.", t)
            _tell(lm, "penalty_refused", wo=t["wo_number"])
            return {"status": "penalty_review"}
        if not reason:
            raise FlowError("A reason is required")
        _update_attempt(ticket_id, reason=reason)
        db.set_ticket_status(ticket_id, "reason_review", response_due_at=None, decline_reason=reason)
        db.add_ticket_event(ticket_id, "declined", reason)
        _log(f"{t['wo_number']}: {who} declined (via {source}): \"{reason}\". Waiting for the supervisor to verify.", t)
        _tell(lm, "reason_sent", wo=t["wo_number"])
        return {"status": "reason_review"}


# ------------------------------------------------------------------ supervisor actions

def _send_penalty_ticket(t: dict, note: str) -> bool:
    db.update_row("tickets", "id", t["id"], {"notice_level": 2, "response_due_at": _due()})
    db.set_ticket_status(t["id"], "awaiting_response")
    lm = _lineman(t["lineman_id"])
    return _tell(lm, "penalty_notice", keyboard(t["id"], 2), f"\n\nNote: {note}" if note else "",
                 wo=t["wo_number"], mins=_mins())


def _check_next(t: dict, next_lineman_id: int | None) -> None:
    """The supervisor's pick for the next lineman (None = automatic) must be someone else who exists."""
    if next_lineman_id is None:
        return
    if next_lineman_id == t["lineman_id"]:
        raise FlowError("Pick a different lineman; this one just declined the job")
    if not _lineman(next_lineman_id):
        raise FlowError("Lineman not found")
    if db.lineman_status(_lineman(next_lineman_id)) != "active":
        raise FlowError("That lineman is not approved yet")


def review_reason(ticket_id: int, decision: str, note: str = "", next_lineman_id: int | None = None) -> dict:
    with _lock:
        t = _ticket(ticket_id)
        if t["status"] != "reason_review":
            raise FlowError(f"{t['wo_number']} is '{t['status']}', there is no reason to verify")
        if decision == "accept":
            _check_next(t, next_lineman_id)
        lm = _lineman(t["lineman_id"])
        who = lm["name"] if lm else "lineman"
        if decision == "accept":
            _close_attempt(ticket_id, "excused", supervisor_note=note)
            db.add_ticket_event(ticket_id, "reason_accepted", note)
            _log(f"{t['wo_number']}: supervisor accepted {who}'s reason. No penalty; finding the next lineman.", t)
            sent = _tell(lm, "reason_accepted", wo=t["wo_number"])
            nxt = move_to_next_lineman(ticket_id, next_lineman_id)
            return {"status": nxt["status"], "telegram_sent": sent, "next": nxt}
        _update_attempt(ticket_id, supervisor_note=note)
        db.add_ticket_event(ticket_id, "reason_rejected", note)
        sent = _send_penalty_ticket(t, note)
        _log(f"{t['wo_number']}: supervisor rejected {who}'s reason; penalty ticket sent"
             + ("." if sent else " (lineman not reachable on Telegram)."), t)
        return {"status": "awaiting_response", "telegram_sent": sent}


def apply_penalty(ticket_id: int, percent: float, note: str = "", next_lineman_id: int | None = None) -> dict:
    if not PENALTY_MIN <= percent <= PENALTY_MAX:
        raise FlowError(f"The deduction must be between {PENALTY_MIN:g} and {PENALTY_MAX:g} %")
    percent = round(float(percent), 1)
    with _lock:
        t = _ticket(ticket_id)
        if t["status"] != "penalty_review":
            raise FlowError(f"{t['wo_number']} is '{t['status']}', no penalty is due")
        _check_next(t, next_lineman_id)
        lm = _lineman(t["lineman_id"])
        sent = _tell(lm, "penalty_applied", extra=f"\n\nNote: {note}" if note else "",
                     wo=t["wo_number"], pct=f"{percent:g}")
        db.execute("INSERT INTO penalties (ticket_id, lineman_id, percent, note, telegram_sent, created_at)"
                   " VALUES (?,?,?,?,?,?)", (ticket_id, t["lineman_id"], percent, note, int(sent), db.now_iso()))
        _close_attempt(ticket_id, "penalized", penalty_pct=percent, supervisor_note=note)
        db.add_ticket_event(ticket_id, "penalty", f"{percent:g}% deducted from {lm['name'] if lm else 'lineman'}"
                            + (f" ({note})" if note else ""))
        _log(f"{t['wo_number']}: {percent:g}% pay deduction applied to {lm['name'] if lm else 'lineman'}"
             + ("; lineman notified on Telegram." if sent else "; lineman not reachable on Telegram."), t)
        nxt = move_to_next_lineman(ticket_id, next_lineman_id)
        return {"status": nxt["status"], "telegram_sent": sent, "next": nxt}


def _declines(ticket_id: int) -> int:
    return db.query_one("SELECT COUNT(*) AS n FROM ticket_attempts WHERE ticket_id = ? AND outcome IN ('excused','penalized')",
                        (ticket_id,))["n"]


def candidates(ticket_id: int) -> list[dict]:
    """Linked linemen not yet asked for this ticket: free ones first, then nearest to the transformer."""
    from . import agents
    t = _ticket(ticket_id)
    tx = db.query_one("SELECT * FROM transformers WHERE id = ?", (t["transformer_id"],))
    asked = {a["lineman_id"] for a in db.query_all("SELECT lineman_id FROM ticket_attempts WHERE ticket_id = ?", (ticket_id,))}
    marks = ",".join("?" * len(BUSY_STATUSES))
    busy = {r["lineman_id"] for r in db.query_all(
        f"SELECT DISTINCT lineman_id FROM tickets WHERE status IN ({marks}) AND id != ?", (*BUSY_STATUSES, ticket_id))}
    out = []
    for lm in db.query_all(f"SELECT * FROM linemen WHERE telegram_chat_id IS NOT NULL AND {db.ACTIVE_LINEMAN}"):
        if lm["id"] in asked:
            continue
        km = agents.haversine_km(tx["lat"], tx["lng"], lm["base_lat"], lm["base_lng"])
        out.append({"lineman": lm, "distance_km": round(km, 1), "busy": lm["id"] in busy})
    out.sort(key=lambda c: (c["busy"], c["distance_km"]))
    return out


def move_to_next_lineman(ticket_id: int, lineman_id: int | None = None) -> dict:
    """Send the ticket to the next lineman: the one the supervisor picked (`lineman_id`), otherwise the
    nearest free linked lineman not asked yet. With nobody left (or MAX_DECLINES reached and no pick),
    the supervisor has to assign it personally."""
    from . import agents
    with _lock:
        t = _ticket(ticket_id)
        declines = _declines(ticket_id)
        pool = candidates(ticket_id)
        if lineman_id is not None:   # supervisor's choice: goes through the normal Accept / Reject flow
            lm = _lineman(lineman_id)
            if not lm:
                raise FlowError("Lineman not found")
            tx = db.query_one("SELECT lat, lng FROM transformers WHERE id = ?", (t["transformer_id"],))
            pool = [{"lineman": lm, "busy": False, "chosen": True,
                     "distance_km": round(agents.haversine_km(tx["lat"], tx["lng"], lm["base_lat"], lm["base_lng"]), 1)}]
        elif declines >= MAX_DECLINES or not pool:
            why = (f"{declines} linemen declined" if declines >= MAX_DECLINES
                   else "no other linked lineman is available nearby")
            db.update_row("tickets", "id", ticket_id, {"response_due_at": None})
            db.set_ticket_status(ticket_id, "supervisor_assign", reviewer_note=why)
            _log(f"{t['wo_number']}: {why}. The supervisor must assign a lineman personally.", t)
            return {"status": "supervisor_assign", "reason": why}
        pick = pool[0]
        lm = pick["lineman"]
        prev = _lineman(t["lineman_id"])
        db.update_row("tickets", "id", ticket_id, {
            "lineman_id": lm["id"], "language": messages.lang_of(lm), "attempt_no": (t["attempt_no"] or 1) + 1,
            "notice_level": 0, "response_due_at": None, "decline_reason": None, "telegram_sent": 0,
            "message_text": _message_for(t, lm), "updated_at": db.now_iso()})
        t = _ticket(ticket_id)
        _open_attempt(t, lm["id"])
        db.add_ticket_event(ticket_id, "reassigned", f"{prev['name'] if prev else '?'} → {lm['name']} "
                            f"(attempt {t['attempt_no']} of {MAX_DECLINES}, {pick['distance_km']} km)")
        _log(f"{t['wo_number']}: sent to {lm['name']} ({pick['distance_km']} km away"
             + (", chosen by the supervisor" if pick.get("chosen") else ", nearest free lineman")
             + f"), lineman {t['attempt_no']} of {MAX_DECLINES}.", t)
        db.set_ticket_status(ticket_id, "assigned")
        agents.deliver_ticket(ticket_id)
        return {"status": _ticket(ticket_id)["status"], "lineman": lm["name"], "distance_km": pick["distance_km"]}


def _message_for(t: dict, lm: dict) -> str | None:
    import json
    texts = json.loads(t["messages_json"] or "{}")
    return texts.get(messages.LANG_CODE.get(messages.lang_of(lm), "en")) or t["message_text"]


def supervisor_assign(ticket_id: int, lineman_id: int, note: str = "") -> dict:
    """The supervisor assigns the job personally. The lineman cannot decline it."""
    from . import agents
    with _lock:
        t = _ticket(ticket_id)
        if t["status"] not in db.RESPONSE_STATUSES:
            raise FlowError(f"{t['wo_number']} is '{t['status']}'; only tickets in the response flow can be assigned here")
        lm = _lineman(lineman_id)
        if not lm:
            raise FlowError("Lineman not found")
        if db.lineman_status(lm) != "active":
            raise FlowError(f"{lm['name']} is not approved yet")
        _close_attempt(ticket_id, "overridden", supervisor_note="supervisor assigned the job personally")
        db.update_row("tickets", "id", ticket_id, {
            "lineman_id": lm["id"], "language": messages.lang_of(lm), "supervisor_assigned": 1, "notice_level": 0,
            "response_due_at": None, "telegram_sent": 0, "message_text": _message_for(t, lm),
            "reviewer_note": note or None, "updated_at": db.now_iso()})
        t = _ticket(ticket_id)
        _open_attempt(t, lm["id"], outcome="supervisor_assigned")
        db.add_ticket_event(ticket_id, "supervisor_assigned", lm["name"] + (f" ({note})" if note else ""))
        _log(f"{t['wo_number']}: supervisor personally assigned {lm['name']} (mandatory).", t)
        db.set_ticket_status(ticket_id, "assigned")
        sent = agents.deliver_ticket(ticket_id)
        return {"status": _ticket(ticket_id)["status"], "telegram_sent": sent, "lineman": lm["name"]}


# ------------------------------------------------------------------ timeouts

def check_timeouts() -> int:
    """Advance every notice whose answer time has passed. Returns how many tickets moved."""
    now = db.now_iso()
    due = db.query_all("SELECT id FROM tickets WHERE status = 'awaiting_response' AND response_due_at IS NOT NULL"
                       " AND response_due_at <= ?", (now,))
    moved = 0
    for row in due:
        with _lock:
            t = _ticket(row["id"])
            if t["status"] != "awaiting_response" or not t["response_due_at"] or t["response_due_at"] > now:
                continue   # someone answered in the meantime
            level = t["notice_level"] or 0
            lm = _lineman(t["lineman_id"])
            who = lm["name"] if lm else "lineman"
            if level == 0:
                db.update_row("tickets", "id", t["id"], {"notice_level": 1, "response_due_at": _due()})
                db.add_ticket_event(t["id"], "timeout", "alert not accepted → normal ticket")
                sent = _tell(lm, "notice_normal", keyboard(t["id"], 1), wo=t["wo_number"], mins=_mins())
                _log(f"{t['wo_number']}: {who} did not accept the alert in time; normal ticket issued"
                     + ("." if sent else " (not reachable on Telegram)."), t)
            elif level == 1:
                _update_attempt(t["id"], reason=NO_RESPONSE)
                db.set_ticket_status(t["id"], "reason_review", response_due_at=None, decline_reason=NO_RESPONSE)
                _log(f"{t['wo_number']}: {who} did not answer the normal ticket. Sent to the supervisor as 'no response'.", t)
            else:
                db.set_ticket_status(t["id"], "penalty_review", response_due_at=None)
                db.add_ticket_event(t["id"], "timeout", "penalty ticket not answered")
                _log(f"{t['wo_number']}: {who} did not answer the penalty ticket. Supervisor to set the deduction.", t)
            moved += 1
    return moved


def _watch_loop() -> None:
    while not _stop.wait(5):
        try:
            check_timeouts()
        except Exception:
            log.exception("Response timeout check failed")


def start() -> None:
    threading.Thread(target=_watch_loop, name="response-timeouts", daemon=True).start()
    log.info("Response watcher started (answer time %ss, max %s declines)", RESPONSE_TIMEOUT_SECONDS, MAX_DECLINES)


def stop() -> None:
    _stop.set()


# ------------------------------------------------------------------ read models

def attempts_for(ticket_id: int) -> list[dict]:
    rows = db.query_all("SELECT a.*, l.name AS lineman_name FROM ticket_attempts a LEFT JOIN linemen l ON l.id = a.lineman_id"
                        " WHERE a.ticket_id = ? ORDER BY a.id", (ticket_id,))
    return rows


def penalties(limit: int = 200) -> list[dict]:
    return db.query_all("SELECT p.*, l.name AS lineman_name, t.wo_number, t.transformer_id FROM penalties p"
                        " LEFT JOIN linemen l ON l.id = p.lineman_id LEFT JOIN tickets t ON t.id = p.ticket_id"
                        " ORDER BY p.id DESC LIMIT ?", (limit,))
