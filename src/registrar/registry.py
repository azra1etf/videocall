"""Memorijski imenik registrovanih korisnika (bez baze)."""

from dataclasses import dataclass, field
from typing import Any

IDLE = "IDLE"
BUSY = "BUSY"


@dataclass
class User:
    username: str
    address: str          # adresa koju je klijent prijavio (reply_address) ili adresa konekcije
    connection: Any       # objekat konekcije (npr. asyncio StreamWriter)
    status: str = field(default=IDLE)


class UsernameTaken(Exception):
    """Ime je već registrovano preko druge aktivne konekcije."""


class Registry:
    def __init__(self):
        self._users: dict[str, User] = {}

    def register(self, username: str, address: str, connection) -> User:
        """Upisuje korisnika.

        Ista konekcija može ponovo poslati REGISTER (osvježava adresu).
        Ako je ime zauzeto preko druge konekcije, baca UsernameTaken.
        Ako se ista konekcija registruje pod novim imenom, staro ime se briše.
        """
        existing = self._users.get(username)
        if existing is not None and existing.connection is not connection:
            raise UsernameTaken(username)

        for name, user in list(self._users.items()):
            if user.connection is connection and name != username:
                del self._users[name]

        user = User(username=username, address=address, connection=connection)
        if existing is not None:
            user.status = existing.status
        self._users[username] = user
        return user

    def lookup(self, username: str):
        return self._users.get(username)

    def remove_by_connection(self, connection):
        """Briše korisnika čija je konekcija zatvorena. Vraća njegovo ime ili None."""
        for name, user in list(self._users.items()):
            if user.connection is connection:
                del self._users[name]
                return name
        return None

    def usernames(self):
        return sorted(self._users)

    def __len__(self):
        return len(self._users)

    def __contains__(self, username):
        return username in self._users
