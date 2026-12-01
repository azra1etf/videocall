"""Obrada signalizacijskih zahtjeva na registraru."""

import logging
import re

from signaling import message as msg
from registrar.registry import Registry, UsernameTaken

log = logging.getLogger("registrar")

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,32}$")


def handle_message(message: dict, connection, peer_address: str,
                   registry: Registry) -> dict:
    """Obradi jednu (već validiranu) poruku i vrati odgovor."""
    if message["type"] != msg.REQUEST:
        return msg.make_response(message, msg.BAD_REQUEST, sender=msg.REGISTRAR_NAME)

    if message["method"] == msg.REGISTER:
        return handle_register(message, connection, peer_address, registry)

    # INVITE, ACK i BYE dolaze u narednim pričama
    return msg.make_response(message, msg.NOT_IMPLEMENTED, sender=msg.REGISTRAR_NAME)


def handle_register(message, connection, peer_address, registry):
    username = message["from"]
    if not USERNAME_RE.match(username) or username == msg.REGISTRAR_NAME:
        log.info("REGISTER odbijen, neispravno ime: %r", username)
        return msg.make_response(message, msg.BAD_REQUEST, sender=msg.REGISTRAR_NAME)

    address = message.get("reply_address") or peer_address
    if not isinstance(address, str):
        return msg.make_response(message, msg.BAD_REQUEST, sender=msg.REGISTRAR_NAME)

    try:
        registry.register(username, address, connection)
    except UsernameTaken:
        log.info("REGISTER odbijen, ime zauzeto: %s", username)
        return msg.make_response(message, msg.USERNAME_TAKEN, sender=msg.REGISTRAR_NAME)

    log.info("Registrovan %s @ %s (ukupno %d)", username, address, len(registry))
    return msg.make_response(message, msg.OK, sender=msg.REGISTRAR_NAME)
