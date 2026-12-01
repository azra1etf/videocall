"""Format signalizacijskih poruka (v0.1).

Transport: TCP. Svaka poruka je jedan JSON objekat kodiran u UTF-8 i
završen znakom novog reda (`\\n`), tj. jedna poruka = jedna linija.

Ovaj modul koriste i registrar i klijent, pa se parser/serializer ne
duplicira.
"""

import json
import uuid

VERSION = "0.1"
ENCODING = "utf-8"
MAX_MESSAGE_SIZE = 4096  # bajtova, uključujući '\n'

REQUEST = "REQUEST"
RESPONSE = "RESPONSE"
TYPES = {REQUEST, RESPONSE}

REGISTER = "REGISTER"
INVITE = "INVITE"
ACK = "ACK"
BYE = "BYE"
METHODS = {REGISTER, INVITE, ACK, BYE}

# Kodovi odgovora (po uzoru na SIP)
OK = (200, "OK")
RINGING = (180, "RINGING")
ACCEPTED = (200, "ACCEPTED")
BAD_REQUEST = (400, "BAD_REQUEST")
USER_NOT_FOUND = (404, "USER_NOT_FOUND")
USERNAME_TAKEN = (409, "USERNAME_TAKEN")
BUSY = (486, "BUSY")
NOT_IMPLEMENTED = (501, "NOT_IMPLEMENTED")
REJECTED = (603, "REJECTED")

REQUIRED_FIELDS = {
    "version": str,
    "type": str,
    "method": str,
    "call_id": str,
    "sequence": int,
    "from": str,
    "to": str,
}

OPTIONAL_FIELDS = ("status_code", "status_phrase", "reply_address", "media")

REGISTRAR_NAME = "registrar"


class ProtocolError(ValueError):
    """Poruka nije ispravna prema specifikaciji protokola."""


def encode(message: dict) -> bytes:
    """Pretvara poruku u bajtove spremne za slanje (JSON + '\\n')."""
    validate(message)
    data = json.dumps(message, ensure_ascii=False, separators=(",", ":"))
    raw = data.encode(ENCODING) + b"\n"
    if len(raw) > MAX_MESSAGE_SIZE:
        raise ProtocolError("poruka je prevelika")
    return raw


def decode(raw: bytes) -> dict:
    """Pretvara jednu primljenu liniju u poruku i provjerava je."""
    if len(raw) > MAX_MESSAGE_SIZE:
        raise ProtocolError("poruka je prevelika")
    try:
        message = json.loads(raw.decode(ENCODING))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProtocolError(f"neispravan JSON: {exc}") from exc
    validate(message)
    return message


def validate(message) -> None:
    """Baca ProtocolError ako poruka nema ispravna obavezna polja."""
    if not isinstance(message, dict):
        raise ProtocolError("poruka mora biti JSON objekat")

    for field, expected in REQUIRED_FIELDS.items():
        if field not in message:
            raise ProtocolError(f"nedostaje polje '{field}'")
        value = message[field]
        # bool je podklasa int-a u Pythonu, pa ga posebno isključujemo
        if not isinstance(value, expected) or isinstance(value, bool):
            raise ProtocolError(f"polje '{field}' ima pogrešan tip")

    if message["version"] != VERSION:
        raise ProtocolError(f"nepodržana verzija '{message['version']}'")
    if message["type"] not in TYPES:
        raise ProtocolError(f"nepoznat tip '{message['type']}'")
    if message["method"] not in METHODS:
        raise ProtocolError(f"nepoznata metoda '{message['method']}'")
    if message["sequence"] < 1:
        raise ProtocolError("polje 'sequence' mora biti >= 1")

    if message["type"] == RESPONSE:
        code = message.get("status_code")
        if not isinstance(code, int) or isinstance(code, bool):
            raise ProtocolError("odgovor mora imati cjelobrojni 'status_code'")
        if not isinstance(message.get("status_phrase"), str):
            raise ProtocolError("odgovor mora imati 'status_phrase'")


def new_call_id(prefix: str = "") -> str:
    return f"{prefix}{uuid.uuid4()}"


def make_request(method, sender, receiver, *, call_id=None, sequence=1,
                 reply_address=None, media=None) -> dict:
    message = {
        "version": VERSION,
        "type": REQUEST,
        "method": method,
        "status_code": None,
        "status_phrase": None,
        "call_id": call_id or new_call_id(),
        "sequence": sequence,
        "from": sender,
        "to": receiver,
        "reply_address": reply_address,
        "media": media,
    }
    validate(message)
    return message


def make_response(request: dict, status, *, sender=None, reply_address=None,
                  media=None) -> dict:
    """Pravi odgovor na zahtjev. `status` je par (kod, fraza), npr. OK."""
    code, phrase = status
    return {
        "version": VERSION,
        "type": RESPONSE,
        "method": request["method"],
        "status_code": code,
        "status_phrase": phrase,
        "call_id": request["call_id"],
        "sequence": request["sequence"],
        "from": sender or request["to"],
        "to": request["from"],
        "reply_address": reply_address,
        "media": media,
    }


def make_error_response(status, *, sender=REGISTRAR_NAME) -> dict:
    """Odgovor na poruku koja se nije mogla ni pročitati (nema zahtjeva)."""
    code, phrase = status
    return {
        "version": VERSION,
        "type": RESPONSE,
        "method": REGISTER,  # obavezno polje; stvarna metoda nije poznata
        "status_code": code,
        "status_phrase": phrase,
        "call_id": "unknown",
        "sequence": 1,
        "from": sender,
        "to": "unknown",
        "reply_address": None,
        "media": None,
    }
