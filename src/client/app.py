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
from client.call_controller import CallController

HELP = """Komande:
  register <ime>   prijava na registrar
  call <ime>       pozovi korisnika
  accept           prihvati dolazni poziv
  reject           odbij dolazni poziv
  hangup           prekini aktivni poziv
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


def do_register(controller: CallController, username: str) -> bool:
    return controller.register(username)


def main(argv=None):
    args = parse_args(argv)
    conn = RegistrarConnection(args.host, args.port)
    controller = CallController(conn, notify=print)
    controller.start()
    print(f"Registrar: {args.host}:{args.port}. Upiši 'help' za komande.")

    try:
        if args.user:
            do_register(controller, args.user)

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
                    do_register(controller, params[0])
                elif command == "call":
                    if len(params) != 1:
                        print("Upotreba: call <ime>")
                    else:
                        controller.call(params[0])
                elif command == "accept":
                    if params:
                        print("Upotreba: accept")
                    else:
                        controller.accept()
                elif command == "reject":
                    if params:
                        print("Upotreba: reject")
                    else:
                        controller.reject()
                elif command == "hangup":
                    if params:
                        print("Upotreba: hangup")
                    else:
                        controller.hangup()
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
        controller.stop()
        conn.close()
        print("Doviđenja.")


if __name__ == "__main__":
    main()
