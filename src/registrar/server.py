"""Ulazna tačka registrara.

Registrar sluša na TCP portu. Svaka poruka je jedna JSON linija
(vidi `signaling.message`). Trenutno je podržan REGISTER; INVITE, ACK
i BYE dodaju se u narednim pričama.
"""

import argparse
import asyncio
import logging
import os

from signaling import message as msg
from registrar.handlers import handle_message
from registrar.registry import Registry

log = logging.getLogger("registrar")

DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 5000


def parse_args(argv=None):
    """Argumenti komandne linije imaju prednost nad varijablama okruženja."""
    parser = argparse.ArgumentParser(description="Registrar za video pozive")
    parser.add_argument(
        "--host",
        default=os.getenv("REGISTRAR_BIND_HOST", DEFAULT_HOST),
        help="adresa na kojoj registrar sluša (default: REGISTRAR_BIND_HOST ili 0.0.0.0)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("REGISTRAR_PORT", DEFAULT_PORT)),
        help="TCP port registrara (default: REGISTRAR_PORT ili 5000)",
    )
    return parser.parse_args(argv)


class RegistrarServer:
    def __init__(self, registry=None):
        self.registry = registry if registry is not None else Registry()

    async def handle_connection(self, reader, writer):
        peer = writer.get_extra_info("peername")
        peer_address = f"{peer[0]}:{peer[1]}" if peer else "unknown"
        log.info("Nova konekcija: %s", peer_address)
        try:
            while True:
                try:
                    line = await reader.readline()
                except ValueError:
                    # linija duža od dozvoljenog limita; ne može se pouzdano nastaviti
                    await self._send(writer, msg.make_error_response(msg.BAD_REQUEST))
                    break
                if not line:
                    break  # klijent je zatvorio konekciju
                if not line.strip():
                    continue

                try:
                    request = msg.decode(line)
                except msg.ProtocolError as exc:
                    log.info("Neispravna poruka od %s: %s", peer_address, exc)
                    await self._send(writer, msg.make_error_response(msg.BAD_REQUEST))
                    continue

                try:
                    outgoing = handle_message(request, writer, peer_address, self.registry)
                except Exception:  # greška u handleru ne smije srušiti server
                    log.exception("Greška pri obradi poruke od %s", peer_address)
                    outgoing = [(writer, msg.make_error_response(msg.BAD_REQUEST))]
                for target, response in outgoing:
                    try:
                        await self._send(target, response)
                    except (ConnectionError, OSError) as exc:
                        removed = self.registry.remove_by_connection(target)
                        log.warning("Slanje prema %s nije uspjelo: %s", removed or "klijentu", exc)
                        if target is writer:
                            return
        except (ConnectionError, OSError) as exc:
            log.warning("Konekcija %s prekinuta: %s", peer_address, exc)
        finally:
            removed = self.registry.remove_by_connection(writer)
            if removed:
                log.info("Odjavljen %s (konekcija zatvorena)", removed)
            writer.close()
            log.info("Konekcija zatvorena: %s", peer_address)

    @staticmethod
    async def _send(writer, message):
        writer.write(msg.encode(message))
        await writer.drain()

    async def start(self, host, port):
        return await asyncio.start_server(
            self.handle_connection, host, port, limit=msg.MAX_MESSAGE_SIZE
        )


async def run(host, port, registry=None):
    server = await RegistrarServer(registry).start(host, port)
    log.info("Registrar sluša na %s:%d (TCP)", host, port)
    async with server:
        await server.serve_forever()


def main(argv=None):
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = parse_args(argv)
    try:
        asyncio.run(run(args.host, args.port))
    except KeyboardInterrupt:
        log.info("Registrar zaustavljen.")


if __name__ == "__main__":
    main()
