"""Ulazna tačka registrara.

Trenutno je ovo minimalni TCP server koji samo prima konekcije na
konfigurisanom portu, kako bi se registrar mogao pokrenuti u Docker
kontejneru i kako bi se provjerilo da je port dostupan klijentima.

Obrada signalizacijskih poruka (REGISTER, INVITE, ACK, BYE) bit će dodana
u zasebnoj priči.
"""

import argparse
import asyncio
import logging
import os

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
        help="port registrara (default: REGISTRAR_PORT ili 5000)",
    )
    return parser.parse_args(argv)


async def handle_tcp(reader, writer):
    peer = writer.get_extra_info("peername")
    log.info("TCP konekcija od %s", peer)
    try:
        while data := await reader.read(4096):
            log.info("TCP %s -> %r", peer, data[:200])
    except (ConnectionError, OSError) as exc:
        log.warning("TCP greška za %s: %s", peer, exc)
    finally:
        writer.close()
        log.info("TCP konekcija zatvorena: %s", peer)


async def run(host, port):
    tcp_server = await asyncio.start_server(handle_tcp, host, port)
    log.info("Registrar sluša na %s:%d (TCP)", host, port)
    async with tcp_server:
        await tcp_server.serve_forever()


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
