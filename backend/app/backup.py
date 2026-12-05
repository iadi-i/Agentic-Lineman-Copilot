"""'Need more linemen': a lineman in the field asks for backup, a supervisor decides.

    1. REQUEST   The lineman on an accepted work order taps "👷 Need more linemen" (or /morehelp) in
                 Telegram, picks how many (1..BACKUP_MAX_COUNT), gives a short reason and optionally
                 one site photo. One pending request per ticket; he can cancel it until it is decided.
    2. DECISION  The supervisor (Review queue) approves as requested, approves a different number,
                 edits the tools and spares for the bigger crew, or rejects with a note.
    3. DISPATCH  The Planner Agent picks the nearest free linemen (requester, current crew and anyone
                 already on a job excluded). The Messaging Agent sends each one the job in his own
                 language. If fewer are free than approved the request stays 'partially_fulfilled'
                 and the supervisor can try again later or close it.

Ticket statuses never change here. The request has its own status (database.BACKUP_STATUSES) and
the extra linemen are rows in `ticket_crew` (role 'backup'). Every step is written to ticket_events
and agent_log. Telegram failures are logged and never raised.
"""
import json
import logging
import threading

from . import database as db, messages, storage, telegram_bot
from .config import BACKUP_MAX_COUNT

log = logging.getLogger("backup")

# The lineman must have accepted the job (and not finished it) to ask for backup.
ACTIVE_STATUSES = ("awaiting_photo", "retake")
FINISHED_STATUSES = ("closed", "escalated")
# Statuses in which a ticket's lineman holds the job, so he is not free to be sent as backup.
ON_JOB_STATUSES = ("assigned", "awaiting_response", "awaiting_photo", "retake", "pending_review")
MAX_TOOLS, MAX_TOOL_LEN = 30, 80

_lock = threading.RLock()


class BackupError(ValueError):
    """The request does not fit the current state (the API turns it into HTTP 409)."""


class AlreadyPending(BackupError):
    def __init__(self, request: dict):
        super().__init__(f"A request for {request['requested_count']} more linemen is already pending on this ticket")
        self.request = request


class NotFound(LookupError):
    pass


# ------------------------------------------------------------------ helpers

def _log(agent: str, message: str, t: dict) -> None:
    from . import agents
    agents.log_step(agent, message, None, None, t["transformer_id"], t["id"])


def _ticket(ticket_id: int) -> dict:
    t = db.query_one("SELECT * FROM tickets WHERE id = ?", (ticket_id,))
    if not t:
        raise NotFound(f"Ticket {ticket_id} not found")
    return t


def _request(request_id: int) -> dict:
    r = db.query_one("SELECT * FROM backup_requests WHERE id = ?", (request_id,))
    if not r:
        raise NotFound(f"Backup request {request_id} not found")
    return r


def _lineman(lineman_id) -> dict | None:
    return db.query_one("SELECT * FROM linemen WHERE id = ?", (lineman_id,)) if lineman_id else None


def _send(lm: dict | None, text: str, reply_markup: dict | None = None, voice: bool = True) -> bool:
    """Text (and voice) to a lineman. Never raises: a Telegram problem must not undo a decision."""
    if not lm or not lm["telegram_chat_id"]:
        return False
    try:
        ok = telegram_bot.send_message(lm["telegram_chat_id"], text, reply_markup)
        if ok and voice:
            telegram_bot.send_voice_later(lm["telegram_chat_id"], text, messages.lang_of(lm))
        return ok
    except Exception:
        log.exception("Telegram send failed for lineman %s", lm.get("id"))
        return False


def clean_tools(tools: list[str] | None) -> list[str]:
    out, seen = [], set()
    for x in tools or []:
        x = " ".join(str(x).split())[:MAX_TOOL_LEN]
        if x and x.lower() not in seen:
            seen.add(x.lower())
            out.append(x)
    return out[:MAX_TOOLS]


def pending_for(ticket_id: int) -> dict | None:
    return db.query_one("SELECT * FROM backup_requests WHERE ticket_id = ? AND status = 'pending' ORDER BY id DESC LIMIT 1",
                        (ticket_id,))


def check_can_request(t: dict, lineman_id: int) -> None:
    """Raise BackupError with a lineman-facing reason key in .key if he may not ask for backup now."""
    if lineman_id != t["lineman_id"]:
        raise _err("Only the lineman assigned to this work order can ask for more linemen", "not_active")
    if t["status"] in FINISHED_STATUSES:
        raise _err(f"{t['wo_number']} is {t['status']}; more linemen cannot be sent", "backup_closed")
    if t["status"] == "awaiting_response":
        raise _err(f"{t['wo_number']} has not been accepted yet", "backup_accept_first")
    if t["status"] not in ACTIVE_STATUSES:
        raise _err(f"{t['wo_number']} is '{t['status']}'; backup can only be asked for an accepted job", "backup_no_ticket")


def _err(text: str, key: str) -> BackupError:
    e = BackupError(text)
    e.key = key
    return e


def active_tickets_for(lineman_id: int) -> list[dict]:
    marks = ",".join("?" * len(ACTIVE_STATUSES))
    return db.query_all(f"SELECT * FROM tickets WHERE lineman_id = ? AND status IN ({marks}) ORDER BY id DESC",
                        (lineman_id, *ACTIVE_STATUSES))


# ------------------------------------------------------------------ Telegram keyboards

def button(ticket_id: int) -> dict:
    """'Need more linemen' button attached to an accepted work order."""
    return {"inline_keyboard": [[{"text": "👷 Need more linemen", "callback_data": f"bkp:{ticket_id}:0"}]]}


def count_keyboard(ticket_id: int) -> dict:
    nums = [{"text": str(n), "callback_data": f"bkn:{ticket_id}:{n}"} for n in range(1, BACKUP_MAX_COUNT + 1)]
    rows = [nums[i:i + 5] for i in range(0, len(nums), 5)]
    return {"inline_keyboard": rows + [[{"text": "✖ Cancel", "callback_data": f"bkq:{ticket_id}:0"}]]}


def skip_keyboard(ticket_id: int, step: str) -> dict:
    label, action = ("⏭ Skip", "bks") if step == "reason" else ("📨 Send without photo", "bkf")
    return {"inline_keyboard": [[{"text": label, "callback_data": f"{action}:{ticket_id}:0"},
                                 {"text": "✖ Cancel", "callback_data": f"bkq:{ticket_id}:0"}]]}


def cancel_keyboard(request_id: int) -> dict:
    return {"inline_keyboard": [[{"text": "✖ Cancel request", "callback_data": f"bkx:{request_id}:0"}]]}


# ------------------------------------------------------------------ lineman side

def create_request(ticket_id: int, lineman_id: int, count: int, reason: str = "", photo_path: str | None = None,
                   source: str = "telegram", voice_file_id: str | None = None) -> dict:
    if not 1 <= int(count) <= BACKUP_MAX_COUNT:
        raise _err(f"Ask for between 1 and {BACKUP_MAX_COUNT} linemen", "not_active")
    reason = (reason or "").strip()[:500]
    with _lock:
        t = _ticket(ticket_id)
        check_can_request(t, lineman_id)
        existing = pending_for(ticket_id)
        if existing:
            raise AlreadyPending(existing)
        rid = db.execute(
            "INSERT INTO backup_requests (ticket_id, requested_by_lineman_id, requested_count, reason, photo_path,"
            " voice_file_id, status, tools_original, tools_final, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (ticket_id, lineman_id, int(count), reason, photo_path, voice_file_id, "pending", t["tools_and_spares"] or "[]",
             t["tools_and_spares"] or "[]", db.now_iso()))
        lm = _lineman(lineman_id)
        db.add_ticket_event(ticket_id, "backup_requested", f"{count} more linemen" + (f": {reason}" if reason else ""))
        _log("Field request", f"{t['wo_number']}: {lm['name'] if lm else 'Lineman'} asked for {count} more "
             f"linemen (via {source})" + (f": \"{reason}\"" if reason else "") + ". Waiting for the supervisor.", t)
        return _request(rid)


def cancel(request_id: int, lineman_id: int | None = None) -> dict:
    with _lock:
        r = _request(request_id)
        if lineman_id is not None and lineman_id != r["requested_by_lineman_id"]:
            raise BackupError("Only the lineman who asked can cancel this request")
        if r["status"] != "pending":
            raise BackupError(f"The request is already {r['status'].replace('_', ' ')}; it can no longer be cancelled")
        db.update_row("backup_requests", "id", request_id, {"status": "cancelled", "decided_at": db.now_iso()})
        t = _ticket(r["ticket_id"])
        lm = _lineman(r["requested_by_lineman_id"])
        db.add_ticket_event(t["id"], "backup_cancelled", "by the lineman")
        _log("Field request", f"{t['wo_number']}: {lm['name'] if lm else 'Lineman'} cancelled the request for more linemen.", t)
        _send(lm, messages.reply("backup_cancelled", messages.lang_of(lm), wo=t["wo_number"]), voice=False)
        return _request(request_id)


# ------------------------------------------------------------------ supervisor side

def decide(request_id: int, decision: str, approved_count: int | None = None, tools_final: list[str] | None = None,
           note: str = "") -> dict:
    """decision 'approve' (optionally with a different count / tools) or 'reject'. Final."""
    note = (note or "").strip()[:500]
    with _lock:
        r = _request(request_id)
        if r["status"] != "pending":
            raise BackupError(f"The request is already {r['status'].replace('_', ' ')}")
        t = _ticket(r["ticket_id"])
        lm = _lineman(r["requested_by_lineman_id"])
        lang = messages.lang_of(lm)
        now = db.now_iso()

        if decision == "reject":
            db.update_row("backup_requests", "id", request_id,
                          {"status": "rejected", "supervisor_note": note, "decided_at": now})
            db.add_ticket_event(t["id"], "backup_rejected", note)
            text = messages.reply("backup_rejected", lang, wo=t["wo_number"])
            if note:
                text += "\n\n" + messages.reply("backup_note", lang, note=note)
            sent = _send(lm, text)
            _log("Reviewer", f"{t['wo_number']}: request for {r['requested_count']} more linemen rejected"
                 + (f" ('{note}')" if note else "") + ("; lineman told on Telegram." if sent else
                                                      "; lineman not reachable on Telegram."), t)
            return {**_request(request_id), "telegram_sent": sent, "dispatch": None}

        if t["status"] in FINISHED_STATUSES:
            raise BackupError(f"{t['wo_number']} is already {t['status']}; reject the request instead")
        count = int(approved_count or r["requested_count"])
        if not 1 <= count <= BACKUP_MAX_COUNT:
            raise BackupError(f"Approve between 1 and {BACKUP_MAX_COUNT} linemen")
        original = json.loads(r["tools_original"] or "[]")
        tools = clean_tools(original if tools_final is None else tools_final)
        status = "approved" if count == r["requested_count"] and tools == original else "modified"
        db.update_row("backup_requests", "id", request_id,
                      {"status": status, "approved_count": count, "tools_final": json.dumps(tools),
                       "supervisor_note": note, "decided_at": now})
        changes = []
        if count != r["requested_count"]:
            changes.append(f"{r['requested_count']} → {count} linemen")
        if tools != original:
            added = [x for x in tools if x not in original]
            removed = [x for x in original if x not in tools]
            changes += [f"+{x}" for x in added] + [f"−{x}" for x in removed]
        db.add_ticket_event(t["id"], f"backup_{status}", "; ".join(changes) or f"{count} linemen")
        _log("Reviewer", f"{t['wo_number']}: backup {'approved' if status == 'approved' else 'approved with changes'}: "
             f"{count} more linemen" + (f" ({'; '.join(changes)})" if changes else "") + ".", t)
        result = dispatch(request_id)
        return {**_request(request_id), "dispatch": result}


def _busy_lineman_ids() -> set[int]:
    marks = ",".join("?" * len(ON_JOB_STATUSES))
    busy = {r["lineman_id"] for r in db.query_all(
        f"SELECT DISTINCT lineman_id FROM tickets WHERE status IN ({marks}) AND lineman_id IS NOT NULL", ON_JOB_STATUSES)}
    busy |= {r["lineman_id"] for r in db.query_all(
        "SELECT DISTINCT c.lineman_id FROM ticket_crew c JOIN tickets t ON t.id = c.ticket_id "
        "WHERE c.role = 'backup' AND c.status = 'assigned' AND t.status NOT IN ('closed','escalated')")}
    return busy


def free_linemen(t: dict) -> list[dict]:
    """Nearest-first linemen who could join `t` now (reuses the Planner's distance logic)."""
    from . import agents
    tx = db.query_one("SELECT * FROM transformers WHERE id = ?", (t["transformer_id"],))
    on_ticket = {r["lineman_id"] for r in db.query_all("SELECT lineman_id FROM ticket_crew WHERE ticket_id = ?", (t["id"],))}
    exclude = _busy_lineman_ids() | on_ticket | {t["lineman_id"]}
    everyone = db.query_all(f"SELECT * FROM linemen WHERE {db.ACTIVE_LINEMAN}")
    # Only linemen on Telegram can be told to go; if nobody uses Telegram (local demo) use everyone.
    pool = [lm for lm in everyone if lm["telegram_chat_id"]] if any(lm["telegram_chat_id"] for lm in everyone) else everyone
    out = []
    for lm in pool:
        if lm["id"] in exclude:
            continue
        lm = dict(lm)
        lm["distance_km"] = round(agents.haversine_km(tx["lat"], tx["lng"], lm["base_lat"], lm["base_lng"]), 1)
        out.append(lm)
    return sorted(out, key=lambda x: x["distance_km"])


def dispatch(request_id: int) -> dict:
    """Send the approved (still missing) number of linemen. Safe to call again for a partial request."""
    with _lock:
        r = _request(request_id)
        if r["status"] not in ("approved", "modified", "partially_fulfilled"):
            raise BackupError(f"The request is {r['status'].replace('_', ' ')}; nothing to dispatch")
        t = _ticket(r["ticket_id"])
        if t["status"] in FINISHED_STATUSES:
            raise BackupError(f"{t['wo_number']} is already {t['status']}; close the request instead")
        need = (r["approved_count"] or 0) - (r["dispatched_count"] or 0)
        tx = db.query_one("SELECT * FROM transformers WHERE id = ?", (t["transformer_id"],))
        lead = _lineman(t["lineman_id"])
        tools = json.loads(r["tools_final"] or r["tools_original"] or "[]")
        picked = free_linemen(t)[:max(need, 0)]
        now = db.now_iso()

        if not db.query_one("SELECT id FROM ticket_crew WHERE ticket_id = ? AND role = 'primary'", (t["id"],)):
            db.execute("INSERT INTO ticket_crew (ticket_id, lineman_id, role, status, created_at) VALUES (?,?,?,?,?)",
                       (t["id"], t["lineman_id"], "primary", "assigned", now))
        short = need - len(picked)
        chosen = ", ".join("%s (%s km)" % (p["name"], p["distance_km"]) for p in picked)
        _log("Planner Agent", f"{t['wo_number']}: backup needed {need}. "
             + (f"Picked the nearest free: {chosen}" if picked else "No lineman is free")
             + (f"; short by {short}." if short else "."), t)

        sent_to, not_sent = [], []
        texts_cache = None
        for p in picked:
            db.execute("INSERT INTO ticket_crew (ticket_id, lineman_id, role, status, backup_request_id, created_at)"
                       " VALUES (?,?,?,?,?,?)", (t["id"], p["id"], "backup", "assigned", request_id, now))
            texts_cache = texts_cache or messages.build_backup_message(
                tx, t["wo_number"], t["likely_fault"], tools, lead["name"] if lead else "the lead lineman",
                lead.get("phone") if lead else None)
            code = messages.LANG_CODE.get(messages.lang_of(p), "en")
            ok = _send(p, texts_cache[code])
            if ok:
                db.execute("UPDATE ticket_crew SET telegram_sent = 1 WHERE ticket_id = ? AND lineman_id = ? AND role = 'backup'",
                           (t["id"], p["id"]))
            (sent_to if ok else not_sent).append(p["name"])

        done = (r["dispatched_count"] or 0) + len(picked)
        status = "fulfilled" if done >= (r["approved_count"] or 0) else "partially_fulfilled"
        db.update_row("backup_requests", "id", request_id, {"dispatched_count": done, "status": status})
        if picked:
            db.add_ticket_event(t["id"], "backup_dispatched", ", ".join(p["name"] for p in picked))
        if short:
            db.add_ticket_event(t["id"], "backup_short", f"{short} of {r['approved_count']} not available yet")
        if picked:
            _log("Messaging Agent", f"{t['wo_number']}: backup orders sent on Telegram to "
                 f"{', '.join(sent_to) or 'nobody'}" + (f"; not reachable: {', '.join(not_sent)}" if not_sent else "") + ".", t)

        # Tell the lead lineman who is coming.
        lang = messages.lang_of(lead)
        all_names = [c["name"] for c in crew_for(t["id"]) if c["role"] == "backup" and c["backup_request_id"] == request_id]
        if picked:
            text = messages.reply("backup_on_way", lang, n=len(picked), wo=t["wo_number"],
                                  names=", ".join(p["name"] for p in picked))
            if status == "partially_fulfilled":
                text += " " + messages.reply("backup_short", lang, total=r["approved_count"],
                                             missing=r["approved_count"] - done)
        else:
            text = messages.reply("backup_none_free", lang, total=r["approved_count"], wo=t["wo_number"])
        if r["supervisor_note"] and not r["dispatched_count"]:
            text += "\n\n" + messages.reply("backup_note", lang, note=r["supervisor_note"])
        lead_told = _send(lead, text)
        return {"status": status, "approved": r["approved_count"], "dispatched_now": [p["name"] for p in picked],
                "dispatched_total": done, "crew": all_names, "short": max(0, r["approved_count"] - done),
                "telegram_sent_to": sent_to, "not_reachable": not_sent, "lead_notified": lead_told}


def crew_candidates(request_id: int) -> list[dict]:
    """Every active lineman the supervisor could add by hand (busy ones included), free first, then nearest."""
    from . import agents
    r = _request(request_id)
    t = _ticket(r["ticket_id"])
    tx = db.query_one("SELECT * FROM transformers WHERE id = ?", (t["transformer_id"],))
    on_ticket = {c["lineman_id"] for c in crew_for(t["id"])} | {t["lineman_id"]}
    busy = _busy_lineman_ids()
    out = []
    for lm in db.query_all(f"SELECT * FROM linemen WHERE {db.ACTIVE_LINEMAN}"):
        if lm["id"] in on_ticket or lm["base_lat"] is None:
            continue
        out.append({"id": lm["id"], "name": lm["name"], "busy": lm["id"] in busy,
                    "linked": lm["telegram_chat_id"] is not None,
                    "distance_km": round(agents.haversine_km(tx["lat"], tx["lng"], lm["base_lat"], lm["base_lng"]), 1)})
    return sorted(out, key=lambda c: (c["busy"], c["distance_km"]))


def assign_by_supervisor(request_id: int, lineman_id: int, note: str = "") -> dict:
    """The supervisor adds a lineman of his choice as backup, even one who is busy on another job."""
    with _lock:
        r = _request(request_id)
        if r["status"] not in ("approved", "modified", "partially_fulfilled"):
            raise BackupError(f"The request is {r['status'].replace('_', ' ')}; approve it first")
        t = _ticket(r["ticket_id"])
        if t["status"] in FINISHED_STATUSES:
            raise BackupError(f"{t['wo_number']} is already {t['status']}")
        p = _lineman(lineman_id)
        if not p or db.lineman_status(p) != "active":
            raise BackupError("Choose an approved lineman")
        if lineman_id == t["lineman_id"] or db.query_one(
                "SELECT id FROM ticket_crew WHERE ticket_id = ? AND lineman_id = ?", (t["id"], lineman_id)):
            raise BackupError(f"{p['name']} is already on this job")
        was_busy = lineman_id in _busy_lineman_ids()
        now = db.now_iso()
        if not db.query_one("SELECT id FROM ticket_crew WHERE ticket_id = ? AND role = 'primary'", (t["id"],)):
            db.execute("INSERT INTO ticket_crew (ticket_id, lineman_id, role, status, created_at) VALUES (?,?,?,?,?)",
                       (t["id"], t["lineman_id"], "primary", "assigned", now))
        db.execute("INSERT INTO ticket_crew (ticket_id, lineman_id, role, status, backup_request_id, created_at)"
                   " VALUES (?,?,?,?,?,?)", (t["id"], lineman_id, "backup", "assigned", request_id, now))
        tx = db.query_one("SELECT * FROM transformers WHERE id = ?", (t["transformer_id"],))
        lead = _lineman(t["lineman_id"])
        tools = json.loads(r["tools_final"] or r["tools_original"] or "[]")
        texts = messages.build_backup_message(tx, t["wo_number"], t["likely_fault"], tools,
                                              lead["name"] if lead else "the lead lineman", lead.get("phone") if lead else None)
        text = "📌 " + texts[messages.LANG_CODE.get(messages.lang_of(p), "en")]
        if note:
            text += "\n\n" + messages.reply("backup_note", messages.lang_of(p), note=note)
        sent = _send(p, text)
        if sent:
            db.execute("UPDATE ticket_crew SET telegram_sent = 1 WHERE ticket_id = ? AND lineman_id = ? AND role = 'backup'",
                       (t["id"], lineman_id))
        done = (r["dispatched_count"] or 0) + 1
        status = "fulfilled" if done >= (r["approved_count"] or 0) else "partially_fulfilled"
        db.update_row("backup_requests", "id", request_id, {"dispatched_count": done, "status": status})
        db.add_ticket_event(t["id"], "backup_assigned_by_supervisor",
                            p["name"] + (" (was on another job)" if was_busy else ""))
        _log("Reviewer", f"{t['wo_number']}: supervisor assigned {p['name']} as backup"
             + (" (taken from another job)" if was_busy else "") + ("; sent on Telegram." if sent else "; not reachable on Telegram."), t)
        lead_told = _send(lead, messages.reply("backup_on_way", messages.lang_of(lead), n=1, wo=t["wo_number"], names=p["name"]))
        return {"status": status, "lineman": p["name"], "was_busy": was_busy, "telegram_sent": sent,
                "lead_notified": lead_told, "dispatched_total": done, "approved": r["approved_count"],
                "short": max(0, (r["approved_count"] or 0) - done)}


def close(request_id: int, note: str = "") -> dict:
    """Supervisor stops looking for the missing linemen of a partially fulfilled request."""
    with _lock:
        r = _request(request_id)
        if r["status"] != "partially_fulfilled":
            raise BackupError("Only a partially fulfilled request can be closed")
        db.update_row("backup_requests", "id", request_id,
                      {"status": "fulfilled", "supervisor_note": ((r["supervisor_note"] or "") + f" Closed with "
                       f"{r['dispatched_count']} of {r['approved_count']}. {note}").strip()})
        t = _ticket(r["ticket_id"])
        db.add_ticket_event(t["id"], "backup_closed", f"{r['dispatched_count']} of {r['approved_count']} sent")
        _log("Reviewer", f"{t['wo_number']}: backup request closed with {r['dispatched_count']} of "
             f"{r['approved_count']} linemen.", t)
        return _request(request_id)


# ------------------------------------------------------------------ read side

def crew_for(ticket_id: int) -> list[dict]:
    return db.query_all("SELECT c.*, l.name FROM ticket_crew c LEFT JOIN linemen l ON l.id = c.lineman_id "
                        "WHERE c.ticket_id = ? ORDER BY c.id", (ticket_id,))


def to_dict(r: dict, maps: tuple[dict, dict] | None = None) -> dict:
    txs, lms = maps or db.lookup_maps()
    t = db.query_one("SELECT id, wo_number, transformer_id, likely_fault, priority, risk_at_creation, status, lineman_id"
                     " FROM tickets WHERE id = ?", (r["ticket_id"],)) or {}
    tx = txs.get(t.get("transformer_id"))
    risk_now = db.query_one("SELECT risk_score, status FROM transformers WHERE id = ?", (t.get("transformer_id"),)) if t else None
    lm = lms.get(r["requested_by_lineman_id"])
    out = dict(r)
    out["tools_original"] = json.loads(r["tools_original"] or "[]")
    out["tools_final"] = json.loads(r["tools_final"] or "[]")
    out["photo_url"] = storage.photo_url(r["photo_path"])
    out.pop("photo_path", None)
    # The voice note stays on Telegram; the backend streams it (the bot token never reaches the browser).
    out["voice_url"] = f"/api/backup-requests/{r['id']}/voice" if r.get("voice_file_id") else None
    out.pop("voice_file_id", None)
    out["ticket"] = {**t, "transformer": tx, "risk_now": risk_now["risk_score"] if risk_now else None,
                     "transformer_status": risk_now["status"] if risk_now else None}
    out["lineman"] = {"id": lm["id"], "name": lm["name"], "linked": lm["telegram_chat_id"] is not None} if lm else None
    out["crew"] = [{"name": c["name"], "role": c["role"], "telegram_sent": bool(c["telegram_sent"])}
                   for c in db.query_all("SELECT c.role, c.telegram_sent, l.name FROM ticket_crew c LEFT JOIN linemen l "
                                         "ON l.id = c.lineman_id WHERE c.backup_request_id = ? ORDER BY c.id", (r["id"],))]
    out["max_count"] = BACKUP_MAX_COUNT
    return out


def list_requests(statuses: list[str] | None = None, ticket_id: int | None = None) -> list[dict]:
    where, params = [], []
    if statuses:
        where.append(f"status IN ({','.join('?' * len(statuses))})")
        params += statuses
    if ticket_id is not None:
        where.append("ticket_id = ?")
        params.append(ticket_id)
    rows = db.query_all("SELECT * FROM backup_requests" + (f" WHERE {' AND '.join(where)}" if where else "")
                        + " ORDER BY id DESC LIMIT 200", params)
    maps = db.lookup_maps()
    return [to_dict(r, maps) for r in rows]
