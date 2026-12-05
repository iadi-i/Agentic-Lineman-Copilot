"""New linemen: self-registration from Telegram (approved by a supervisor) and supervisor-added linemen.

    TELEGRAM   An unknown phone taps "📝 Register as a new lineman" (or /register): language, full name,
               phone number (share button or typed), base village (share location or type it), then
               Submit. He is saved as a lineman with status 'pending' and his chat linked, but he gets
               NO work orders, alerts or backup jobs until a supervisor approves him.
    WEBSITE    Field team shows each pending registration (the whole site gets a toast). The supervisor
               can correct the details, pick the base village, then Approve or Reject (with a note).
               The supervisor can also add a lineman directly; he then links his phone with /start <ID>.

There is no limit on how many linemen can register or be added.
Lineman status: 'active' (gets work), 'pending' (waiting for approval), 'rejected' (kept for history).
"""
import logging
import re
import threading

from . import database as db, messages, telegram_bot

log = logging.getLogger("registration")

LANG_COLUMNS = {"or": ("odia", "or"), "hi": ("hindi", "hi"), "en": ("odia", "en")}   # (language column, chat_lang)
NAME_RE = re.compile(r"^[^\d/@#<>{}]{2,60}$")

_lock = threading.RLock()


class RegistrationError(ValueError):
    pass


# ------------------------------------------------------------------ helpers

def _agent_log(message: str) -> None:
    db.execute("INSERT INTO agent_log (agent, message, created_at) VALUES (?,?,?)", ("Registration", message, db.now_iso()))


def villages() -> list[dict]:
    """Places linemen can be based at: every village / locality that has transformers."""
    rows = db.query_all("SELECT village, AVG(lat) AS lat, AVG(lng) AS lng, COUNT(*) AS n FROM transformers"
                        " GROUP BY village ORDER BY village")
    return [{"name": r["village"], "lat": round(float(r["lat"]), 5), "lng": round(float(r["lng"]), 5),
             "transformers": int(r["n"])} for r in rows]


def match_village(text: str) -> dict | None:
    """'khordha', 'ଖୋର୍ଦ୍ଧା' or 'खोरधा' -> the Khordha entry (also in the lineman's own script)."""
    t = " ".join((text or "").split()).lower()
    if not t:
        return None
    for v in villages():
        names = {v["name"].lower(), *(x.lower() for x in messages.VILLAGE_LOCAL.get(v["name"], {}).values())}
        if t in names:
            return v
    return None


def nearest_village(lat: float, lng: float) -> tuple[dict, float]:
    from . import agents
    best = min(villages(), key=lambda v: agents.haversine_km(lat, lng, v["lat"], v["lng"]))
    return best, agents.haversine_km(lat, lng, best["lat"], best["lng"])


def clean_phone(s: str | None) -> str | None:
    """Keep '+' and digits; a real number has 10 to 13 digits."""
    s = (s or "").strip()
    digits = re.sub(r"\D", "", s)
    if not 10 <= len(digits) <= 13:
        return None
    return ("+" if s.startswith("+") else "") + digits


def clean_name(s: str | None) -> str | None:
    s = " ".join((s or "").split())
    return s.title() if NAME_RE.match(s) else None


def _next_id() -> int:
    return int((db.query_one("SELECT COALESCE(MAX(id), 0) AS m FROM linemen") or {"m": 0})["m"]) + 1


def _same_phone(phone: str | None, exclude_id: int | None = None) -> dict | None:
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)[-10:]
    for lm in db.query_all(f"SELECT id, name, phone FROM linemen WHERE {db.ACTIVE_LINEMAN}"):
        if lm["id"] != exclude_id and lm["phone"] and re.sub(r"\D", "", lm["phone"])[-10:] == digits:
            return lm
    return None


def _send(lm: dict | None, key: str, extra: str = "", **kw) -> bool:
    if not lm or not lm.get("telegram_chat_id"):
        return False
    try:
        lang = messages.lang_of(lm)
        text = messages.reply(key, lang, **kw) + extra
        ok = telegram_bot.send_message(lm["telegram_chat_id"], text, telegram_bot.REMOVE_KEYBOARD)
        if ok:
            telegram_bot.send_voice_later(lm["telegram_chat_id"], messages.reply(key, lang, **kw), lang)
        return ok
    except Exception:
        log.exception("Telegram send failed")
        return False


# ------------------------------------------------------------------ Telegram self-registration

def register_from_telegram(chat_id: int, name: str, phone: str, lang_code: str, place: str,
                           lat: float | None = None, lng: float | None = None) -> dict:
    """Save a 'pending' lineman linked to this chat. He gets no work until a supervisor approves him."""
    with _lock:
        current = db.query_one("SELECT * FROM linemen WHERE telegram_chat_id = ?", (chat_id,))
        if current and db.lineman_status(current) == "active":
            raise RegistrationError(f"This phone is already linked to {current['name']}")
        if current and db.lineman_status(current) == "pending":
            raise RegistrationError("A registration from this phone is already waiting for approval")
        if lat is not None and lng is not None:
            v, km = nearest_village(lat, lng)
            village, base_lat, base_lng = (f"{v['name']}" if km < 3 else f"near {v['name']} ({km:.0f} km)"), lat, lng
        else:
            v = match_village(place)
            village, base_lat, base_lng = (v["name"], v["lat"], v["lng"]) if v else ((place or "").strip()[:60], None, None)
        language, chat_lang = LANG_COLUMNS.get(lang_code, LANG_COLUMNS["en"])
        lid = _next_id()
        now = db.now_iso()
        db.execute("INSERT INTO linemen (id, name, phone, telegram_chat_id, language, chat_lang, base_village, base_lat,"
                   " base_lng, linked_at, status, registered_at, registered_via) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (lid, name, phone, chat_id, language, chat_lang, village, base_lat, base_lng, now, "pending", now,
                    "telegram"))
        _agent_log(f"New lineman registering from Telegram: {name} ({phone}), base {village}. "
                   "Waiting for supervisor approval; no work orders until then.")
        return db.query_one("SELECT * FROM linemen WHERE id = ?", (lid,))


# ------------------------------------------------------------------ supervisor actions

def _place(village: str | None) -> dict:
    v = match_village(village or "")
    if not v:
        raise RegistrationError("Choose the base village from the list")
    return v


def add_by_supervisor(name: str, phone: str | None, language: str, village: str) -> dict:
    """A supervisor adds a lineman directly (active at once). He links his phone with /start <ID>."""
    name = clean_name(name)
    if not name:
        raise RegistrationError("Enter the lineman's full name (letters only)")
    if phone and not clean_phone(phone):
        raise RegistrationError("Phone number must have 10 to 13 digits")
    phone = clean_phone(phone) if phone else None
    dup = _same_phone(phone)
    if dup:
        raise RegistrationError(f"{dup['name']} (ID {dup['id']}) already has this phone number")
    v = _place(village)
    lang_col, chat_lang = LANG_COLUMNS[{"odia": "or", "hindi": "hi", "english": "en"}[language]]
    with _lock:
        lid = _next_id()
        now = db.now_iso()
        db.execute("INSERT INTO linemen (id, name, phone, language, chat_lang, base_village, base_lat, base_lng, status,"
                   " registered_at, registered_via, approved_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                   (lid, name, phone, lang_col, chat_lang if language == "english" else None, v["name"], v["lat"],
                    v["lng"], "active", now, "supervisor", now))
    _agent_log(f"Supervisor added lineman {name} (ID {lid}), base {v['name']}. He links Telegram with /start {lid}.")
    return db.query_one("SELECT * FROM linemen WHERE id = ?", (lid,))


def approve(lineman_id: int, name: str | None = None, phone: str | None = None, language: str | None = None,
            village: str | None = None) -> dict:
    with _lock:
        lm = db.query_one("SELECT * FROM linemen WHERE id = ?", (lineman_id,))
        if not lm:
            raise LookupError("Lineman not found")
        if db.lineman_status(lm) != "pending":
            raise RegistrationError(f"{lm['name']} is not waiting for approval")
        upd = {"status": "active", "approved_at": db.now_iso()}
        if name is not None:
            upd["name"] = clean_name(name) or _bad("Enter the lineman's full name (letters only)")
        if phone:
            upd["phone"] = clean_phone(phone) or _bad("Phone number must have 10 to 13 digits")
        if language:
            upd["language"], chat_lang = LANG_COLUMNS[{"odia": "or", "hindi": "hi", "english": "en"}[language]]
            upd["chat_lang"] = chat_lang
        if village:
            v = _place(village)
            upd.update(base_village=v["name"], base_lat=v["lat"], base_lng=v["lng"])
        elif lm["base_lat"] is None or lm["base_lng"] is None:
            raise RegistrationError("Choose his base village first (his location is not known)")
        dup = _same_phone(upd.get("phone", lm["phone"]), lineman_id)
        if dup:
            raise RegistrationError(f"{dup['name']} (ID {dup['id']}) already has this phone number")
        db.update_row("linemen", "id", lineman_id, upd)
        lm = db.query_one("SELECT * FROM linemen WHERE id = ?", (lineman_id,))
    sent = _send(lm, "reg_approved", name=lm["name"].split()[0], id=lm["id"])
    _agent_log(f"Supervisor approved new lineman {lm['name']} (ID {lm['id']}), base {lm['base_village']}."
               + (" Told on Telegram." if sent else ""))
    return {**lm, "telegram_sent": sent}


def reject(lineman_id: int, note: str = "") -> dict:
    note = (note or "").strip()[:300]
    with _lock:
        lm = db.query_one("SELECT * FROM linemen WHERE id = ?", (lineman_id,))
        if not lm:
            raise LookupError("Lineman not found")
        if db.lineman_status(lm) != "pending":
            raise RegistrationError(f"{lm['name']} is not waiting for approval")
        sent = _send(lm, "reg_rejected", ("\n\n" + messages.reply("backup_note", messages.lang_of(lm), note=note)) if note else "")
        # Unlink, so the phone can register again; the row stays for the record.
        db.update_row("linemen", "id", lineman_id, {"status": "rejected", "telegram_chat_id": None,
                                                    "registration_note": note or None})
    _agent_log(f"Supervisor rejected the registration of {lm['name']}" + (f" ('{note}')" if note else "") + ".")
    return {"id": lineman_id, "name": lm["name"], "status": "rejected", "telegram_sent": sent}


def _bad(msg: str):
    raise RegistrationError(msg)


def pending() -> list[dict]:
    rows = db.query_all("SELECT * FROM linemen WHERE status = 'pending' ORDER BY registered_at")
    out = []
    for r in rows:
        dup = _same_phone(r["phone"], r["id"])
        out.append({"id": r["id"], "name": r["name"], "phone": r["phone"], "language": messages.lang_of(r),
                    "base_village": r["base_village"], "location_known": r["base_lat"] is not None,
                    "base_lat": r["base_lat"], "base_lng": r["base_lng"], "registered_at": r["registered_at"],
                    "registered_via": r["registered_via"], "linked": r["telegram_chat_id"] is not None,
                    "same_phone_as": f"{dup['name']} (ID {dup['id']})" if dup else None})
    return out
