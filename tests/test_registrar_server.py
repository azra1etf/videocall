import asyncio
import socket

from registrar import server


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_args_from_env(monkeypatch):
    monkeypatch.setenv("REGISTRAR_BIND_HOST", "127.0.0.1")
    monkeypatch.setenv("REGISTRAR_PORT", "6123")
    args = server.parse_args([])
    assert args.host == "127.0.0.1"
    assert args.port == 6123


def test_cli_overrides_env(monkeypatch):
    monkeypatch.setenv("REGISTRAR_PORT", "6123")
    args = server.parse_args(["--port", "7000"])
    assert args.port == 7000


def test_registrar_accepts_tcp_connection():
    port = _free_port()

    async def scenario():
        task = asyncio.create_task(server.run("127.0.0.1", port))
        await asyncio.sleep(0.2)
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(b"hello\n")
        await writer.drain()
        writer.close()
        await writer.wait_closed()
        task.cancel()

    asyncio.run(scenario())
