"""Obrada i usmjeravanje signalizacijskih poruka na registraru."""

import logging
import re
from typing import Any

from signaling import message as msg
from registrar.calls import (
    CallError,
    InvalidCallTransition,
    UserBusy,
    UserNotRegistered,
    WAITING_FOR_ANSWER,
    UsernameChangeNotAllowed,
)
from registrar.registry import Registry, UsernameTaken

log = logging.getLogger("registrar")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,32}$")
Outgoing = tuple[Any, dict]


def handle_message(message: dict, connection, peer_address: str,
                   registry: Registry) -> list[Outgoing]:
    """Obradi poruku i vrati parove ``(TCP veza, poruka)`` za slanje."""
    if message["type"] == msg.REQUEST and message["method"] == msg.REGISTER:
        return [(connection, handle_register(message, connection, peer_address, registry))]

    sender = registry.lookup_by_connection(connection)
    if sender is None or message["from"] != sender.username:
        return [_error(connection, message, msg.BAD_REQUEST)]
    if message["type"] == msg.REQUEST:
        return _handle_request(message, connection, registry)
    return _handle_response(message, connection, registry)


def _handle_request(message: dict, connection, registry: Registry) -> list[Outgoing]:
    method = message["method"]
    if method == msg.INVITE:
        try:
            session = registry.start_call(
                message["call_id"], message["from"], message["to"], message["sequence"]
            )
        except UserNotRegistered:
            return [_error(connection, message, msg.USER_NOT_FOUND)]
        except UserBusy:
            return [_error(connection, message, msg.BUSY)]
        except CallError:
            return [_error(connection, message, msg.BAD_REQUEST)]
        return [(registry.lookup(session.callee).connection, message)]

    if method == msg.ACK:
        try:
            current = registry.lookup_call(message["call_id"])
            if current is None or message["to"] != current.callee:
                raise InvalidCallTransition(message["call_id"])
            session = registry.confirm_call(message["call_id"], message["from"])
        except CallError:
            return [_error(connection, message, msg.BAD_REQUEST)]
        return [(registry.lookup(session.callee).connection, message)]

    if method == msg.BYE:
        try:
            current = registry.lookup_call(message["call_id"])
            if current is None or message["to"] != _other_participant(current, message["from"]):
                raise InvalidCallTransition(message["call_id"])
            session = registry.begin_end_call(
                message["call_id"], message["from"], message["sequence"]
            )
            receiver = _other_participant(session, message["from"])
        except CallError:
            return [_error(connection, message, msg.BAD_REQUEST)]
        return [(registry.lookup(receiver).connection, message)]

    return [_error(connection, message, msg.BAD_REQUEST)]


def _handle_response(message: dict, connection, registry: Registry) -> list[Outgoing]:
    if message["method"] == msg.INVITE:
        return _handle_invite_response(message, connection, registry)
    if message["method"] == msg.BYE:
        return _handle_bye_response(message, connection, registry)
    return [_error(connection, message, msg.BAD_REQUEST)]


def _handle_invite_response(message: dict, connection, registry: Registry) -> list[Outgoing]:
    try:
        session = registry.lookup_call(message["call_id"])
        if (session is None
                or message["from"] != session.callee
                or message["to"] != session.caller
                or message["sequence"] != session.invite_sequence):
            raise InvalidCallTransition(message["call_id"])
        caller_connection = registry.lookup(session.caller).connection
        if _has_status(message, msg.RINGING) and session.phase == WAITING_FOR_ANSWER:
            return [(caller_connection, message)]
        if _has_status(message, msg.ACCEPTED):
            registry.accept_call(message["call_id"], message["from"])
            return [(caller_connection, message)]
        if _has_status(message, msg.REJECTED):
            registry.reject_call(message["call_id"], message["from"])
            return [(caller_connection, message)]
        raise InvalidCallTransition(message["call_id"])
    except CallError:
        return [_error(connection, message, msg.BAD_REQUEST)]


def _handle_bye_response(message: dict, connection, registry: Registry) -> list[Outgoing]:
    try:
        session = registry.lookup_call(message["call_id"])
        if (session is None
                or not _has_status(message, msg.OK)
                or message["from"] == session.bye_sender
                or message["to"] != session.bye_sender):
            raise InvalidCallTransition(message["call_id"])
        sender_connection = registry.lookup(session.bye_sender).connection
        registry.complete_end_call(
            message["call_id"], message["from"], message["sequence"]
        )
        return [(sender_connection, message)]
    except CallError:
        return [_error(connection, message, msg.BAD_REQUEST)]


def _other_participant(session, username: str) -> str:
    if username == session.caller:
        return session.callee
    if username == session.callee:
        return session.caller
    raise InvalidCallTransition(session.call_id)


def _error(connection, message: dict, status) -> Outgoing:
    return connection, msg.make_response(message, status, sender=msg.REGISTRAR_NAME)


def _has_status(message: dict, status) -> bool:
    return (message["status_code"], message["status_phrase"]) == status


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
    except UsernameChangeNotAllowed:
        log.info("REGISTER odbijen, korisnik zauzet u pozivu: %s", username)
        return msg.make_response(message, msg.BAD_REQUEST, sender=msg.REGISTRAR_NAME)
    log.info("Registrovan %s @ %s (ukupno %d)", username, address, len(registry))
    return msg.make_response(message, msg.OK, sender=msg.REGISTRAR_NAME)
