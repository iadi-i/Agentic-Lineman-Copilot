"""Telegram field channel: plain Bot API over HTTPS with long polling.

No webhook or public URL is needed: a daemon thread calls getUpdates in a loop.
Every network call is wrapped so Telegram errors are logged, never raised into
the server. If TELEGRAM_BOT_TOKEN is missing the bot is simply disabled and the
demo still works through POST /api/tickets/{id}/simulate-photo.
"""
import logging
import threading
import time

import requests

from . import database as db, messages, tts
from .config import TELEGRAM_BOT_TOKEN

log = logging.getLogger("telegram")

API = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"
FILE_API = f"https://api.telegram.org/file/bot{TELEGRAM_BOT_TOKEN}"

state = {"enabled": bool(TELEGRAM_BOT_TOKEN), "running": False, "bot_username": None, "last_error": None}
_stop = threading.Event()


def _call(method: str, http_timeout: float = 15, **params) -> dict | None:
    """POST a Bot API method. Returns the `result` field, or None on any failure.

    `http_timeout` is the network timeout. It must not be called `timeout`,
    because getUpdates has its own Bot API parameter named `timeout`.
    """
    if not state["enabled"]:
        return None
    try:
        r = requests.post(f"{API}/{method}", json=params, timeout=http_timeout)
        data = r.json()
        if not data.get("ok"):
            state["last_error"] = f"{method}: {data.get('description')}"
            log.warning("Telegram %s failed: %s", method, data.get("description"))
            return None
        return data["result"]
    except (requests.RequestException, ValueError) as e:
        # Strip the URL (it contains the token) from the logged error.
        state["last_error"] = f"{method}: {type(e).__name__}"
        log.warning("Telegram %s error: %s", method, type(e).__name__)
        return None


def send_message(chat_id: int | None, text: str, reply_markup: dict | None = None) -> bool:
    if not chat_id:
        return False
    params = {"chat_id": chat_id, "text": text[:4000]}
    if reply_markup:
        params["reply_markup"] = reply_markup
    return _call("sendMessage", **params) is not None


def send_voice(chat_id: int | None, audio: bytes, fmt: str) -> bool:
    """Upload a voice note (OGG/Opus or MP3); Telegram shows it as a playable voice message."""
    if not chat_id or not state["enabled"]:
        return False
    name, mime = ("voice.ogg", "audio/ogg") if fmt == "ogg" else ("voice.mp3", "audio/mpeg")
    try:
        r = requests.post(f"{API}/sendVoice", data={"chat_id": chat_id}, files={"voice": (name, audio, mime)}, timeout=30)
        data = r.json()
        if not data.get("ok"):
            log.warning("Telegram sendVoice failed: %s", data.get("description"))
            return False
        return True
    except (requests.RequestException, ValueError) as e:
        log.warning("Telegram sendVoice error: %s", type(e).__name__)
        return False


def send_voice_later(chat_id: int | None, text: str, language: str | None) -> None:
    """Speak `text` in the lineman's language and send it right after the text message.
    Runs in a background thread so the bot never waits on speech synthesis."""
    code = messages.LANG_CODE.get(language or "", "en")
    if not chat_id or not tts.available(code):
        return

    def work():
        audio = tts.speak(text, code)
        if audio:
            send_voice(chat_id, *audio)
    threading.Thread(target=work, name="voice", daemon=True).start()


def say(chat_id: int | None, key: str, language: str | None, reply_markup: dict | None = None, **kw) -> bool:
    """Send a bot reply as text and as a voice message, in the lineman's chosen language."""
    text = messages.reply(key, language, **kw)
    ok = send_message(chat_id, text, reply_markup)
    if ok:
        send_voice_later(chat_id, text, language)
    return ok


YES_NO_KEYBOARD = {"keyboard": [[{"text": "✅ YES"}, {"text": "❌ NO"}]], "resize_keyboard": True, "one_time_keyboard": True}
REMOVE_KEYBOARD = {"remove_keyboard": True}
YES_WORDS = {"yes", "y", "✅ yes", "haan", "ha", "हाँ", "हां", "ହଁ"}
NO_WORDS = {"no", "n", "❌ no", "nahi", "नहीं", "ନା"}
STOP_CONFIRM_SECONDS = 300
_pending_stop: dict[int, float] = {}   # chat_id -> time /stop was sent, waiting for YES / NO


def unlink_lineman(lineman_id: int, by: str = "lineman") -> dict | None:
    """Disconnect a lineman's Telegram chat. `by` is "lineman" (/stop) or "supervisor" (web button).
    Returns {name, was_linked, open_tickets}, or None if there is no such lineman."""
    lm = db.query_one("SELECT * FROM linemen WHERE id = ?", (lineman_id,))
    if not lm:
        return None
    chat_id = lm["telegram_chat_id"]
    open_n = db.query_one("SELECT COUNT(*) AS n FROM tickets WHERE lineman_id = ? AND status != 'closed'", (lineman_id,))["n"]
    if chat_id:
        if by == "supervisor":   # tell him before the chat id is forgotten
            say(chat_id, "removed_by_supervisor", messages.lang_of(lm), REMOVE_KEYBOARD)
        db.update_row("linemen", "id", lineman_id, {"telegram_chat_id": None, "linked_at": None})
        _pending_stop.pop(chat_id, None)
        who = "sent /stop" if by == "lineman" else "was unlinked by the supervisor"
        extra = f" {open_n} open work order(s) need a new lineman." if open_n else ""
        db.execute("INSERT INTO agent_log (agent, message, created_at) VALUES (?,?,?)",
                   ("Telegram", f"{lm['name']} {who}; Telegram unlinked.{extra}", db.now_iso()))
    return {"name": lm["name"], "was_linked": bool(chat_id), "open_tickets": open_n}


def download_file(file_id: str) -> bytes | None:
    info = _call("getFile", file_id=file_id)
    if not info or "file_path" not in info:
        return None
    try:
        r = requests.get(f"{FILE_API}/{info['file_path']}", timeout=30)
        r.raise_for_status()
        return r.content
    except requests.RequestException as e:
        log.warning("Telegram file download failed: %s", type(e).__name__)
        return None


# ----------------------------------------------------------------- handlers

def _lineman_by_chat(chat_id: int) -> dict | None:
    return db.query_one("SELECT * FROM linemen WHERE telegram_chat_id = ?", (chat_id,))


def _link(lineman: dict, chat_id: int) -> None:
    db.execute("UPDATE linemen SET telegram_chat_id = NULL WHERE telegram_chat_id = ?", (chat_id,))
    db.update_row("linemen", "id", lineman["id"], {"telegram_chat_id": chat_id, "linked_at": db.now_iso()})
    db.execute("INSERT INTO agent_log (agent, message, created_at) VALUES (?,?,?)",
               ("Telegram", f"{lineman['name']} linked Telegram chat (pressed Start).", db.now_iso()))


def _handle_start(chat_id: int, first_name: str, arg: str) -> None:
    _pending_register.pop(chat_id, None)
    mine = _lineman_by_chat(chat_id)
    if mine and db.lineman_status(mine) == "pending":
        say(chat_id, "reg_pending", messages.lang_of(mine), REMOVE_KEYBOARD)
        return
    lineman = None
    if arg.isdigit():
        lineman = db.query_one(f"SELECT * FROM linemen WHERE id = ? AND {db.ACTIVE_LINEMAN}", (int(arg),))
    if not lineman and first_name:
        for lm in db.query_all(f"SELECT * FROM linemen WHERE {db.ACTIVE_LINEMAN}"):
            if lm["name"].split()[0].lower() == first_name.strip().lower():
                lineman = lm
                break
    if not lineman:
        lineman = _lineman_by_chat(chat_id)  # already linked earlier
    if not lineman:
        roster = "\n".join(f"  {lm['id']} - {lm['name']}"
                           for lm in db.query_all(f"SELECT id, name FROM linemen WHERE {db.ACTIVE_LINEMAN} ORDER BY id"))
        send_message(chat_id, messages.reply("unknown_user", None, roster=roster) + "\n\n"
                     + messages.reply("reg_hint", None), REGISTER_BUTTON)
        return

    _link(lineman, chat_id)
    # Ask which language he wants; the welcome and any waiting work orders follow his choice.
    send_message(chat_id, messages.CHOOSE_LANGUAGE, messages.LANG_KEYBOARD)


def _set_language(chat_id: int, code: str) -> None:
    """He tapped ଓଡ଼ିଆ / हिन्दी / English: save it, welcome him in it, deliver waiting work."""
    lineman = _lineman_by_chat(chat_id)
    if not lineman:
        send_message(chat_id, "Please press Start (/start) first so I know who you are.", REMOVE_KEYBOARD)
        return
    name = messages.CODE_NAME[code]
    db.update_row("linemen", "id", lineman["id"], {"chat_lang": code})
    # open work orders switch language too, so the next message and voice match his choice
    db.execute("UPDATE tickets SET language = ? WHERE lineman_id = ? AND status != 'closed'", (name, lineman["id"]))
    db.execute("INSERT INTO agent_log (agent, message, created_at) VALUES (?,?,?)",
               ("Telegram", f"{lineman['name']} chose {name.title()} for messages and voice.", db.now_iso()))
    say(chat_id, "welcome", name, REMOVE_KEYBOARD, name=lineman["name"].split()[0])

    from . import agents  # local import avoids a circular import at module load
    for t in db.query_all("SELECT id FROM tickets WHERE lineman_id = ? AND status = 'assigned'", (lineman["id"],)):
        agents.deliver_ticket(t["id"])


def _handle_photo(chat_id: int, msg: dict) -> None:
    lineman = _lineman_by_chat(chat_id)
    if not lineman:
        send_message(chat_id, "Please press Start (/start) first so I know who you are.")
        return
    from . import agents
    ticket = agents.latest_ticket_awaiting_photo(lineman["id"])
    if not ticket:
        waiting = db.query_one("SELECT * FROM tickets WHERE lineman_id = ? AND status = 'awaiting_response'"
                               " ORDER BY id DESC LIMIT 1", (lineman["id"],))
        if waiting:   # he has to accept the work order before a photo counts
            from . import escalation
            say(chat_id, "accept_first", messages.lang_of(lineman),
                escalation.keyboard(waiting["id"], waiting["notice_level"] or 0), wo=waiting["wo_number"])
        else:
            say(chat_id, "no_ticket", messages.lang_of(lineman))
        return

    if msg.get("photo"):
        best = max(msg["photo"], key=lambda p: (p.get("file_size") or 0, p.get("width", 0) * p.get("height", 0)))
        file_id = best["file_id"]
    else:  # image sent "as file"
        file_id = msg["document"]["file_id"]

    content = download_file(file_id)
    if not content:
        send_message(chat_id, "Sorry, I could not download the photo. Please send it again.")
        return
    try:
        agents.verification_agent(ticket["id"], content, source="telegram", caption=msg.get("caption") or "")
    except ValueError as e:
        send_message(chat_id, f"Photo rejected: {e}")
        return
    say(chat_id, "photo_received", messages.lang_of(lineman))


def _handle_stop(chat_id: int) -> None:
    """/stop: ask the lineman to confirm before unlinking (a mis-tap must not cut him off)."""
    lineman = _lineman_by_chat(chat_id)
    if not lineman:
        send_message(chat_id, "This phone is not linked to any lineman. Press /start to link it.", REMOVE_KEYBOARD)
        return
    _pending_stop[chat_id] = time.time()
    say(chat_id, "stop_confirm", messages.lang_of(lineman), YES_NO_KEYBOARD)


def _handle_stop_answer(chat_id: int, yes: bool) -> None:
    asked = _pending_stop.pop(chat_id, None)
    lineman = _lineman_by_chat(chat_id)
    if not lineman:
        return
    if not yes or asked is None or time.time() - asked > STOP_CONFIRM_SECONDS:
        say(chat_id, "stop_cancelled", messages.lang_of(lineman), REMOVE_KEYBOARD)
        return
    unlink_lineman(lineman["id"], by="lineman")
    say(chat_id, "unlinked", messages.lang_of(lineman), REMOVE_KEYBOARD)


# ------------------------------------------------- response / penalty buttons (escalation.py)
REASON_WAIT_SECONDS = 900
_pending_reason: dict[int, tuple[int, int, float]] = {}   # chat_id -> (ticket id, notice level, time asked)


def _handle_callback(cq: dict) -> None:
    """Inline button tapped: ✅ Accept / ❌ Reject on a work order notice."""
    from . import escalation
    chat_id = (cq.get("message") or {}).get("chat", {}).get("id")
    msg_id = (cq.get("message") or {}).get("message_id")
    _call("answerCallbackQuery", callback_query_id=cq["id"])
    lineman = _lineman_by_chat(chat_id) if chat_id else None
    try:
        action, tid, level = (cq.get("data") or "").split(":")
        tid, level = int(tid), int(level)
    except ValueError:
        return
    if action in ("reg", "rgs", "rgc"):
        _register_callback(chat_id, msg_id, action)
        return
    if not lineman:
        send_message(chat_id, "Please press Start (/start) first so I know who you are.")
        return
    if db.lineman_status(lineman) != "active":
        say(chat_id, "reg_pending", messages.lang_of(lineman))
        return
    lang = messages.lang_of(lineman)

    def drop_buttons():
        if msg_id:
            _call("editMessageReplyMarkup", chat_id=chat_id, message_id=msg_id, reply_markup={"inline_keyboard": []})

    if action.startswith("bk"):
        _handle_backup_callback(chat_id, msg_id, lineman, action, tid, level)
        return
    try:
        if action == "acc":
            escalation.accept(tid, lineman["id"], level, source="telegram")
            drop_buttons()
        elif action == "rej":
            escalation.decline(tid, "Rejected the penalty ticket", lineman["id"], level, source="telegram")
            drop_buttons()
        elif action == "rsn":
            t = db.query_one("SELECT * FROM tickets WHERE id = ?", (tid,))
            escalation._check_lineman(t or {"status": None, "wo_number": tid}, lineman["id"], level)
            _pending_reason[chat_id] = (tid, level, time.time())
            say(chat_id, "ask_reason", lang, wo=t["wo_number"])
    except escalation.FlowError:
        drop_buttons()
        say(chat_id, "not_active", lang)


def _handle_reason_text(chat_id: int, text: str) -> None:
    from . import escalation
    tid, level, asked = _pending_reason.pop(chat_id)
    lineman = _lineman_by_chat(chat_id)
    if not lineman:
        return
    if time.time() - asked > REASON_WAIT_SECONDS:
        say(chat_id, "not_active", messages.lang_of(lineman))
        return
    try:
        escalation.decline(tid, text, lineman["id"], level, source="telegram")
    except escalation.FlowError:
        say(chat_id, "not_active", messages.lang_of(lineman))


def _handle_tickets(chat_id: int) -> None:
    """/tickets: show every open work order again, with the buttons that fit its current step.
    Work orders sent before the response flow existed (no buttons) are put into it here."""
    from . import agents, backup, escalation
    lineman = _lineman_by_chat(chat_id)
    if not lineman:
        send_message(chat_id, "Please press Start (/start) first so I know who you are.")
        return
    lang = messages.lang_of(lineman)
    rows = db.query_all("SELECT * FROM tickets WHERE lineman_id = ? AND status != 'closed' ORDER BY id", (lineman["id"],))
    if not rows:
        say(chat_id, "no_ticket", lang)
        return
    send_message(chat_id, messages.reply("tickets_header", lang, n=len(rows)), REMOVE_KEYBOARD)
    for t in rows:
        wo = t["wo_number"]
        if t["status"] == "assigned":
            agents.deliver_ticket(t["id"])                       # never reached him: send it now (with Accept)
        elif t["status"] == "awaiting_response":
            level = t["notice_level"] or 0
            key = {0: None, 1: "notice_normal", 2: "penalty_notice"}[min(level, 2)]
            text = (messages.reply(key, lang, wo=wo, mins=escalation._mins()) if key
                    else f"🔧 {wo} ({t['priority']})\n\n{t['message_text'] or ''}")
            send_message(chat_id, text, escalation.keyboard(t["id"], level))
        elif t["status"] in ("awaiting_photo", "retake") and not t["supervisor_assigned"] and not db.query_one(
                "SELECT id FROM ticket_attempts WHERE ticket_id = ? LIMIT 1", (t["id"],)):
            # sent before the update, never accepted: ask for Accept now
            escalation.on_delivered(t["id"])
            send_message(chat_id, f"🔧 {wo} ({t['priority']})\n\n{t['message_text'] or ''}", escalation.keyboard(t["id"], 0))
        elif t["status"] in ("awaiting_photo", "retake"):
            send_message(chat_id, messages.reply("ticket_send_photo", lang, wo=wo), backup.button(t["id"]))
        else:                                                      # pending_review, reason_review, penalty_review, ...
            send_message(chat_id, messages.reply("ticket_waiting", lang, wo=wo))


# ------------------------------------------------- "Need more linemen" dialog (backup.py)
BACKUP_WAIT_SECONDS = 900
_pending_backup: dict[int, dict] = {}   # chat_id -> {tid, count, step ('reason' | 'photo'), reason, at}


def _backup_refused(chat_id: int, lang: str, e: Exception, ticket: dict | None = None) -> None:
    from . import backup
    if isinstance(e, backup.AlreadyPending):
        say(chat_id, "backup_already", lang, backup.cancel_keyboard(e.request["id"]),
            n=e.request["requested_count"], wo=(ticket or {}).get("wo_number", ""))
    else:
        say(chat_id, getattr(e, "key", "not_active"), lang, wo=(ticket or {}).get("wo_number", ""))


def _backup_start(chat_id: int, lineman: dict, tid: int) -> None:
    """Ask 'how many more?' for ticket `tid` after checking he may ask for backup on it."""
    from . import backup
    lang = messages.lang_of(lineman)
    t = db.query_one("SELECT * FROM tickets WHERE id = ?", (tid,))
    if not t:
        say(chat_id, "not_active", lang)
        return
    try:
        backup.check_can_request(t, lineman["id"])
        pending = backup.pending_for(tid)
        if pending:
            raise backup.AlreadyPending(pending)
    except backup.BackupError as e:
        _pending_backup.pop(chat_id, None)
        _backup_refused(chat_id, lang, e, t)
        return
    _pending_backup.pop(chat_id, None)
    send_message(chat_id, messages.reply("backup_ask_count", lang, wo=t["wo_number"]), backup.count_keyboard(tid))


def _handle_morehelp(chat_id: int) -> None:
    """/morehelp: the lineman's accepted jobs; one -> straight to 'how many', several -> pick the job."""
    from . import backup
    lineman = _lineman_by_chat(chat_id)
    if not lineman:
        send_message(chat_id, "Please press Start (/start) first so I know who you are.")
        return
    lang = messages.lang_of(lineman)
    active = backup.active_tickets_for(lineman["id"])
    if len(active) == 1:
        _backup_start(chat_id, lineman, active[0]["id"])
    elif active:
        rows = [[{"text": f"👷 {t['wo_number']} · {t['transformer_id']}", "callback_data": f"bkp:{t['id']}:0"}] for t in active]
        send_message(chat_id, messages.reply("backup_choose_ticket", lang), {"inline_keyboard": rows})
    else:
        waiting = db.query_one("SELECT * FROM tickets WHERE lineman_id = ? AND status = 'awaiting_response'"
                               " ORDER BY id DESC LIMIT 1", (lineman["id"],))
        if waiting:
            from . import escalation
            say(chat_id, "backup_accept_first", lang, escalation.keyboard(waiting["id"], waiting["notice_level"] or 0),
                wo=waiting["wo_number"])
        else:
            say(chat_id, "backup_no_ticket", lang)


def _backup_submit(chat_id: int, lineman: dict, photo_path: str | None = None) -> None:
    from . import backup
    st = _pending_backup.pop(chat_id, None)
    lang = messages.lang_of(lineman)
    if not st:
        say(chat_id, "not_active", lang)
        return
    t = db.query_one("SELECT * FROM tickets WHERE id = ?", (st["tid"],)) or {}
    try:
        r = backup.create_request(st["tid"], lineman["id"], st["count"], st.get("reason", ""), photo_path, "telegram",
                                  st.get("voice"))
    except backup.BackupError as e:
        _backup_refused(chat_id, lang, e, t)
        return
    say(chat_id, "backup_sent", lang, backup.cancel_keyboard(r["id"]), wo=t.get("wo_number", ""), n=r["requested_count"])


def _handle_backup_callback(chat_id: int, msg_id: int | None, lineman: dict, action: str, tid: int, n: int) -> None:
    from . import backup
    lang = messages.lang_of(lineman)

    def drop_buttons():
        if msg_id:
            _call("editMessageReplyMarkup", chat_id=chat_id, message_id=msg_id, reply_markup={"inline_keyboard": []})

    st = _pending_backup.get(chat_id)
    if action == "bkp":                                   # "Need more linemen" on a work order
        _backup_start(chat_id, lineman, tid)
    elif action == "bkn":                                 # picked how many
        drop_buttons()
        t = db.query_one("SELECT * FROM tickets WHERE id = ?", (tid,))
        try:
            if not t or not 1 <= n <= backup.BACKUP_MAX_COUNT:
                raise backup.BackupError("bad count")
            backup.check_can_request(t, lineman["id"])
        except backup.BackupError as e:
            _backup_refused(chat_id, lang, e, t)
            return
        _pending_backup[chat_id] = {"tid": tid, "count": n, "step": "reason", "reason": "", "at": time.time()}
        say(chat_id, "backup_ask_reason", lang, backup.skip_keyboard(tid, "reason"), n=n)
    elif action in ("bks", "bkf", "bkq"):
        drop_buttons()
        if not st or st["tid"] != tid:
            say(chat_id, "not_active", lang)
        elif action == "bkq":                             # abandoned before sending
            _pending_backup.pop(chat_id, None)
            t = db.query_one("SELECT wo_number FROM tickets WHERE id = ?", (tid,)) or {}
            say(chat_id, "backup_cancelled", lang, wo=t.get("wo_number", ""))
        elif action == "bks":                             # no reason; ask for the photo
            st["step"] = "photo"
            say(chat_id, "backup_ask_photo", lang, backup.skip_keyboard(tid, "photo"))
        else:                                             # send without a photo
            _backup_submit(chat_id, lineman)
    elif action == "bkx":                                 # cancel a sent request (tid is the request id here)
        try:
            backup.cancel(tid, lineman["id"])             # tells him "cancelled"
            drop_buttons()
        except (backup.BackupError, backup.NotFound):
            drop_buttons()
            say(chat_id, "not_active", lang)


def _handle_backup_message(chat_id: int, msg: dict, text: str) -> None:
    """Text / voice (the reason) or a photo (the site picture) while the backup dialog is open."""
    from . import agents, backup, storage
    import uuid
    lineman = _lineman_by_chat(chat_id)
    st = _pending_backup.get(chat_id)
    if not lineman or not st:
        _pending_backup.pop(chat_id, None)
        return
    lang = messages.lang_of(lineman)
    if time.time() - st["at"] > BACKUP_WAIT_SECONDS:
        _pending_backup.pop(chat_id, None)
        say(chat_id, "not_active", lang)
        return
    is_photo = msg.get("photo") or msg.get("document", {}).get("mime_type", "").startswith("image/")
    if is_photo:
        file_id = (max(msg["photo"], key=lambda p: p.get("file_size") or 0)["file_id"] if msg.get("photo")
                   else msg["document"]["file_id"])
        if msg.get("caption") and not st.get("reason"):
            st["reason"] = msg["caption"].strip()[:500]
        content = download_file(file_id)
        path = None
        try:
            if not content:
                raise ValueError("download failed")
            if len(content) > agents.MAX_PHOTO_BYTES:
                raise ValueError("too large")
            ext = agents._image_ext(content)
            path = f"backup_{st['tid']}_{uuid.uuid4().hex}{ext}"
            storage.save_photo(path, content, ext)
        except (ValueError, RuntimeError) as e:
            log.warning("Backup site photo not stored: %s", e)
            path = None                                   # the request still goes; only the photo is missing
        _backup_submit(chat_id, lineman, path)
        return
    if st["step"] == "reason":
        if msg.get("voice") or msg.get("audio"):
            v = msg.get("voice") or msg.get("audio") or {}
            st["reason"] = f"🎤 Voice note ({v.get('duration') or 0} s)"
            st["voice"] = v.get("file_id")
        else:
            st["reason"] = text[:500]
        st["step"] = "photo"
        say(chat_id, "backup_ask_photo", lang, backup.skip_keyboard(st["tid"], "photo"))
    else:                                                 # text while we wait for a photo: send as is
        if text and not st.get("reason"):
            st["reason"] = text[:500]
        _backup_submit(chat_id, lineman)


# ------------------------------------------------- New lineman registration (registration.py)
REGISTER_WAIT_SECONDS = 1800
REGISTER_BUTTON = {"inline_keyboard": [[{"text": "📝 Register as a new lineman", "callback_data": "reg:0:0"}]]}
_pending_register: dict[int, dict] = {}   # chat_id -> {step: lang|name|phone|place|confirm, lang, name, phone, place, lat, lng, at}


def _reg_lang(st: dict) -> str:
    return messages.CODE_NAME.get(st.get("lang") or "en", "english")


def _register_start(chat_id: int) -> None:
    lm = _lineman_by_chat(chat_id)
    if lm and db.lineman_status(lm) == "active":
        say(chat_id, "reg_already", messages.lang_of(lm), REMOVE_KEYBOARD, name=lm["name"])
        return
    if lm and db.lineman_status(lm) == "pending":
        say(chat_id, "reg_pending", messages.lang_of(lm), REMOVE_KEYBOARD)
        return
    _pending_register[chat_id] = {"step": "lang", "at": time.time()}
    send_message(chat_id, messages.CHOOSE_LANGUAGE, messages.LANG_KEYBOARD)


def _register_message(chat_id: int, msg: dict, text: str) -> None:
    from . import registration
    st = _pending_register.get(chat_id)
    if not st:
        return
    if time.time() - st["at"] > REGISTER_WAIT_SECONDS:
        _pending_register.pop(chat_id, None)
        _register_start(chat_id)
        return
    st["at"] = time.time()
    lang = _reg_lang(st)
    if st["step"] == "lang":
        if text not in messages.LANG_BUTTONS:
            send_message(chat_id, messages.CHOOSE_LANGUAGE, messages.LANG_KEYBOARD)
            return
        st["lang"], st["step"] = messages.LANG_BUTTONS[text], "name"
        say(chat_id, "reg_ask_name", _reg_lang(st), REMOVE_KEYBOARD)
    elif st["step"] == "name":
        name = registration.clean_name(text)
        if not name:
            say(chat_id, "reg_bad_name", lang)
            return
        st["name"], st["step"] = name, "phone"
        kb = {"keyboard": [[{"text": "📱 Share my phone number", "request_contact": True}]],
              "resize_keyboard": True, "one_time_keyboard": True}
        say(chat_id, "reg_ask_phone", lang, kb, name=name.split()[0])
    elif st["step"] == "phone":
        phone = registration.clean_phone((msg.get("contact") or {}).get("phone_number") or text)
        if not phone:
            say(chat_id, "reg_bad_phone", lang)
            return
        st["phone"], st["step"] = phone, "place"
        kb = {"keyboard": [[{"text": "📍 Share my location", "request_location": True}]],
              "resize_keyboard": True, "one_time_keyboard": True}
        say(chat_id, "reg_ask_place", lang, kb)
    elif st["step"] == "place":
        loc = msg.get("location")
        if loc:
            st["lat"], st["lng"] = loc["latitude"], loc["longitude"]
            v, km = registration.nearest_village(st["lat"], st["lng"])
            st["place"] = v["name"] if km < 3 else f"near {v['name']} ({km:.0f} km)"
        elif text:
            st["place"], st["lat"], st["lng"] = text[:60], None, None
        else:
            say(chat_id, "reg_ask_place", lang)
            return
        st["step"] = "confirm"
        lang_label = {"or": "ଓଡ଼ିଆ", "hi": "हिन्दी", "en": "English"}[st["lang"]]
        send_message(chat_id, messages.reply("reg_confirm", lang, name=st["name"], phone=st["phone"],
                                             place=st["place"], lang=lang_label), REMOVE_KEYBOARD)
        send_message(chat_id, "✅ / ✖", {"inline_keyboard": [[{"text": "✅ Submit", "callback_data": "rgs:0:0"},
                                                             {"text": "✖ Cancel", "callback_data": "rgc:0:0"}]]})
    else:   # waiting for Submit / Cancel
        send_message(chat_id, "✅ / ✖", {"inline_keyboard": [[{"text": "✅ Submit", "callback_data": "rgs:0:0"},
                                                             {"text": "✖ Cancel", "callback_data": "rgc:0:0"}]]})


def _register_callback(chat_id: int, msg_id: int | None, action: str) -> None:
    from . import registration
    if msg_id and action != "reg":
        _call("editMessageReplyMarkup", chat_id=chat_id, message_id=msg_id, reply_markup={"inline_keyboard": []})
    if action == "reg":
        _register_start(chat_id)
        return
    st = _pending_register.pop(chat_id, None)
    lang = _reg_lang(st or {})
    if action == "rgc" or not st or st.get("step") != "confirm":
        say(chat_id, "reg_cancelled", lang, REMOVE_KEYBOARD)
        return
    try:
        registration.register_from_telegram(chat_id, st["name"], st["phone"], st["lang"], st["place"],
                                            st.get("lat"), st.get("lng"))
    except registration.RegistrationError:
        _register_start(chat_id)          # explains: already registered / already waiting
        return
    say(chat_id, "reg_sent", lang, REMOVE_KEYBOARD)


BOT_COMMANDS = [
    {"command": "tickets", "description": "My work orders (Accept / Reject)"},
    {"command": "morehelp", "description": "Need more linemen on my job"},
    {"command": "start", "description": "Link this phone to your lineman account"},
    {"command": "register", "description": "Register as a new lineman"},
    {"command": "language", "description": "Change language (Odia / Hindi / English)"},
    {"command": "stop", "description": "Unlink this phone"},
]


def _handle_update(upd: dict) -> None:
    if upd.get("callback_query"):
        _handle_callback(upd["callback_query"])
        return
    msg = upd.get("message") or upd.get("edited_message")
    if not msg or "chat" not in msg:
        return
    chat_id = msg["chat"]["id"]
    text = (msg.get("text") or "").strip()
    first_name = msg.get("from", {}).get("first_name", "")

    if text.split(maxsplit=1)[:1] in (["/register"], ["/join"]):
        _register_start(chat_id)
        return
    if chat_id in _pending_register and not text.startswith("/") and (text or msg.get("contact") or msg.get("location")):
        _register_message(chat_id, msg, text)
        return
    if not text.startswith("/start"):
        me = _lineman_by_chat(chat_id)
        if me and db.lineman_status(me) != "active":    # registered, not approved yet: no work, no commands
            say(chat_id, "reg_pending", messages.lang_of(me), REMOVE_KEYBOARD)
            return

    if text.startswith("/start"):
        parts = text.split(maxsplit=1)
        _handle_start(chat_id, first_name, parts[1].strip() if len(parts) > 1 else "")
    elif text.split(maxsplit=1)[:1] in (["/stop"], ["/leave"], ["/unlink"]):
        _handle_stop(chat_id)
    elif text.split(maxsplit=1)[:1] in (["/tickets"], ["/ticket"], ["/work"], ["/jobs"]):
        _handle_tickets(chat_id)
    elif text.split(maxsplit=1)[:1] == ["/language"]:
        send_message(chat_id, messages.CHOOSE_LANGUAGE, messages.LANG_KEYBOARD)
    elif text in messages.LANG_BUTTONS:
        _set_language(chat_id, messages.LANG_BUTTONS[text])
    elif chat_id in _pending_reason and text and not text.startswith("/"):
        _handle_reason_text(chat_id, text)
    elif chat_id in _pending_stop and text.lower() in YES_WORDS | NO_WORDS:
        _handle_stop_answer(chat_id, text.lower() in YES_WORDS)
    elif text.split(maxsplit=1)[:1] in (["/morehelp"], ["/backup"], ["/help_more"]):
        _handle_morehelp(chat_id)
    elif chat_id in _pending_backup and (msg.get("photo") or msg.get("voice") or msg.get("audio")
                                         or msg.get("document", {}).get("mime_type", "").startswith("image/")
                                         or (text and not text.startswith("/"))):
        _handle_backup_message(chat_id, msg, text)
    elif msg.get("photo") or (msg.get("document", {}).get("mime_type", "").startswith("image/")):
        _handle_photo(chat_id, msg)
    else:
        lm = _lineman_by_chat(chat_id)
        if lm:
            say(chat_id, "send_photo", messages.lang_of(lm))
        else:
            send_message(chat_id, "Namaskar! Please press Start (/start) to link your account.\n\n"
                         + messages.reply("reg_hint", None), REGISTER_BUTTON)


def _poll_loop() -> None:
    me = _call("getMe")
    if me:
        state["bot_username"] = me.get("username")
        log.info("Telegram bot @%s connected", state["bot_username"])
    _call("deleteWebhook")  # getUpdates does not work while a webhook is set
    _call("setMyCommands", commands=BOT_COMMANDS)   # the menu Telegram shows when he types "/"
    offset = None
    state["running"] = True
    backoff = 2
    while not _stop.is_set():
        params = {"timeout": 25, "allowed_updates": ["message", "edited_message", "callback_query"]}
        if offset is not None:
            params["offset"] = offset
        try:
            updates = _call("getUpdates", http_timeout=35, **params)
        except Exception as e:  # never let the polling thread die silently
            log.exception("Telegram polling error")
            state["last_error"] = f"getUpdates: {type(e).__name__}"
            updates = None
        if updates is None:
            _stop.wait(backoff)
            backoff = min(backoff * 2, 30)
            continue
        backoff = 2
        state["last_error"] = None
        for upd in updates:
            offset = upd["update_id"] + 1
            try:
                _handle_update(upd)
            except Exception:
                log.exception("Error handling Telegram update")
    state["running"] = False


def start() -> None:
    if not state["enabled"]:
        log.warning("TELEGRAM_BOT_TOKEN not set: Telegram bot disabled (use simulate-photo in the UI).")
        return
    threading.Thread(target=_poll_loop, name="telegram", daemon=True).start()


def stop() -> None:
    _stop.set()
