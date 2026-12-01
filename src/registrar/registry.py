"""Memorijski imenik registrovanih korisnika i sesija poziva."""

from dataclasses import dataclass, field
from typing import Any

from registrar.calls import (
    ACTIVE,
    TERMINATING,
    WAITING_FOR_ACK,
    WAITING_FOR_ANSWER,
    CallError,
    CallSession,
    InvalidCall,
    InvalidCallTransition,
    UserBusy,
    UserNotRegistered,
    UsernameChangeNotAllowed,
)

IDLE = "IDLE"
BUSY = "BUSY"


@dataclass
class User:
    username: str
    address: str
    connection: Any
    status: str = field(default=IDLE)


class UsernameTaken(Exception):
    """Ime je već registrovano preko druge aktivne konekcije."""


class Registry:
    def __init__(self):
        self._users: dict[str, User] = {}
        self._calls: dict[str, CallSession] = {}

    def register(self, username: str, address: str, connection) -> User:
        """Upisuje korisnika ili osvježava njegovu registraciju."""
        existing = self._users.get(username)
        if existing is not None and existing.connection is not connection:
            raise UsernameTaken(username)

        old_name = self._username_for_connection(connection)
        if old_name is not None and old_name != username:
            if self.is_busy(old_name):
                raise UsernameChangeNotAllowed(old_name)
            del self._users[old_name]

        status = existing.status if existing is not None else IDLE
        user = User(username=username, address=address, connection=connection, status=status)
        self._users[username] = user
        return user

    def lookup(self, username: str):
        return self._users.get(username)

    def lookup_by_connection(self, connection):
        """Vraća korisnika vezanog za datu aktivnu TCP konekciju."""
        username = self._username_for_connection(connection)
        return self._users.get(username) if username is not None else None

    def is_busy(self, username: str) -> bool:
        user = self.lookup(username)
        return user is not None and user.status == BUSY

    def start_call(self, call_id: str, caller: str, callee: str,
                   invite_sequence: int | None = None) -> CallSession:
        """Rezerviše oba učesnika i kreira sesiju koja čeka odgovor."""
        if not isinstance(call_id, str) or not call_id.strip() or call_id in self._calls:
            raise InvalidCall(call_id)
        if caller == callee:
            raise CallError("pozivalac i pozvani moraju biti različiti")

        caller_user = self.lookup(caller)
        callee_user = self.lookup(callee)
        if caller_user is None:
            raise UserNotRegistered(caller)
        if callee_user is None:
            raise UserNotRegistered(callee)
        if caller_user.status != IDLE:
            raise UserBusy(caller)
        if callee_user.status != IDLE:
            raise UserBusy(callee)

        session = CallSession(
            call_id=call_id,
            caller=caller,
            callee=callee,
            invite_sequence=invite_sequence,
        )
        self._calls[call_id] = session
        caller_user.status = BUSY
        callee_user.status = BUSY
        return session

    def lookup_call(self, call_id: str):
        return self._calls.get(call_id)

    def accept_call(self, call_id: str, callee: str) -> CallSession:
        session = self._require_session(call_id)
        if session.callee != callee or session.phase != WAITING_FOR_ANSWER:
            raise InvalidCallTransition(call_id)
        session.phase = WAITING_FOR_ACK
        return session

    def confirm_call(self, call_id: str, caller: str) -> CallSession:
        session = self._require_session(call_id)
        if session.caller != caller or session.phase != WAITING_FOR_ACK:
            raise InvalidCallTransition(call_id)
        session.phase = ACTIVE
        return session

    def reject_call(self, call_id: str, callee: str) -> None:
        session = self._require_session(call_id)
        if session.callee != callee or session.phase != WAITING_FOR_ANSWER:
            raise InvalidCallTransition(call_id)
        self._remove_call(session)

    def end_call(self, call_id: str, participant: str) -> None:
        session = self._require_session(call_id)
        if participant not in (session.caller, session.callee) or session.phase != ACTIVE:
            raise InvalidCallTransition(call_id)
        self._remove_call(session)

    def begin_end_call(self, call_id: str, participant: str,
                       bye_sequence: int) -> CallSession:
        """Bilježi BYE dok drugi učesnik ne potvrdi prijem."""
        session = self._require_session(call_id)
        if (participant not in (session.caller, session.callee)
                or session.phase != ACTIVE):
            raise InvalidCallTransition(call_id)
        session.phase = TERMINATING
        session.bye_sender = participant
        session.bye_sequence = bye_sequence
        return session

    def complete_end_call(self, call_id: str, participant: str,
                          bye_sequence: int) -> CallSession:
        """Završava BYE transakciju i oslobađa oba učesnika."""
        session = self._require_session(call_id)
        if (session.phase != TERMINATING
                or participant not in (session.caller, session.callee)
                or participant == session.bye_sender
                or bye_sequence != session.bye_sequence):
            raise InvalidCallTransition(call_id)
        self._remove_call(session)
        return session

    def remove_by_connection(self, connection):
        """Briše korisnika i njegovu sesiju. Vraća ime ili ``None``."""
        username = self._username_for_connection(connection)
        if username is None:
            return None

        session = self._call_for_user(username)
        if session is not None:
            self._remove_call(session)
        del self._users[username]
        return username

    def usernames(self):
        return sorted(self._users)

    def __len__(self):
        return len(self._users)

    def __contains__(self, username):
        return username in self._users

    def _require_session(self, call_id: str) -> CallSession:
        session = self.lookup_call(call_id)
        if session is None:
            raise InvalidCall(call_id)
        return session

    def _username_for_connection(self, connection):
        for name, user in self._users.items():
            if user.connection is connection:
                return name
        return None

    def _call_for_user(self, username: str):
        for session in self._calls.values():
            if username in (session.caller, session.callee):
                return session
        return None

    def _remove_call(self, session: CallSession) -> None:
        current = self._calls.get(session.call_id)
        if current is not session:
            return
        del self._calls[session.call_id]
        for username in (session.caller, session.callee):
            user = self.lookup(username)
            if user is not None and self._call_for_user(username) is None:
                user.status = IDLE
