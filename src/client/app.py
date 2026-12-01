"""Terminalski klijent.

Komande:
  register <ime>   prijava na registrar
  help             spisak komandi
  quit             izlaz
"""

import argparse
import os

from signaling import message as msg
from client.connection import RegistrarConnection

HELP = """Komande:
  register <ime>   prijava na registrar
  help             spisak komandi
  quit             izlaz"""


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Klijent za video pozive")
    parser.add_argument("--host", default=os.getenv("REGISTRAR_HOST", "127.0.0.1"),
                        help="adresa registrara (default: REGISTRAR_HOST ili 127.0.0.1)")
    parser.add_argument("--port", type=int, default=int(os.getenv("REGISTRAR_PORT", 5000)),
                        help="TCP port registrara (default: REGISTRAR_PORT ili 5000)")
    parser.add_argument("--user", help="odmah se registruj pod ovim imenom")
    return parser.parse_args(argv)


def do_register(conn: RegistrarConnection, username: str) -> bool:
    if not conn.connected:
        conn.connect()
    response = conn.register(username)
    if response["status_code"] == 200:
        print(f"Registrovan kao {username}.")
        return True
    print(f"Registracija nije uspjela: {response['status_code']} {response['status_phrase']}")
    return False


def main(argv=None):
    args = parse_args(argv)
    conn = RegistrarConnection(args.host, args.port)
    print(f"Registrar: {args.host}:{args.port}. Upiši 'help' za komande.")

    try:
        if args.user:
            do_register(conn, args.user)

        while True:
            try:
                line = input("> ").strip()
            except EOFError:
                break
            if not line:
                continue
            command, *params = line.split()
            command = command.lower()

            try:
                if command == "quit":
                    break
                elif command == "help":
                    print(HELP)
                elif command == "register":
                    if len(params) != 1:
                        print("Upotreba: register <ime>")
                        continue
                    do_register(conn, params[0])
                else:
                    print(f"Nepoznata komanda '{command}'. Upiši 'help'.")
            except (ConnectionError, OSError) as exc:
                print(f"Greška u vezi s registrarom: {exc}")
                conn.close()
            except msg.ProtocolError as exc:
                print(f"Neispravan odgovor registrara: {exc}")
    except KeyboardInterrupt:
        print()
    finally:
        conn.close()
        print("Doviđenja.")


if __name__ == "__main__":
    main()
