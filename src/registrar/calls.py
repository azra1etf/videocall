"""Model sesije poziva koji registrar čuva u memoriji."""

from dataclasses import dataclass


WAITING_FOR_ANSWER = "WAITING_FOR_ANSWER"
WAITING_FOR_ACK = "WAITING_FOR_ACK"
ACTIVE = "ACTIVE"
TERMINATING = "TERMINATING"


@dataclass
class CallSession:
    call_id: str
    caller: str
    callee: str
    phase: str = WAITING_FOR_ANSWER
    invite_sequence: int | None = None
    bye_sequence: int | None = None
    bye_sender: str | None = None


class CallError(ValueError):
    """Operacija nad pozivom nije dozvoljena."""


class UserNotRegistered(CallError):
    """Korisnik poziva nije registrovan."""


class UserBusy(CallError):
    """Korisnik je već rezervisan za drugi poziv."""


class InvalidCall(CallError):
    """Sesija ne postoji ili poziv nema valjan identifikator."""


class InvalidCallTransition(CallError):
    """Učesnik ili faza ne dozvoljavaju traženu promjenu."""


class UsernameChangeNotAllowed(CallError):
    """Zauzet korisnik ne može promijeniti ime registracije."""
