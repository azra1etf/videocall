"""Testovi registracije preko pravog TCP servera."""

import asyncio
import json
import socket
import threading
import time

import pytest

from client.connection import RegistrarConnection
from registrar.registry import Registry
from registrar.server import RegistrarServer
from signaling import message as msg


@pytest.fixture
def registrar():
    """Pokreće registrar na slobodnom portu u pozadinskoj niti."""
    registry = Registry()
    loop = asyncio.new_event_loop()
    started = threading.Event()
    state = {}

    async def start():
        server = await RegistrarServer(registry).start("127.0.0.1", 0)
        state["server"] = server
        state["port"] = server.sockets[0].getsockname()[1]
        started.set()

    def run():
        asyncio.set_event_loop(loop)
        loop.run_until_complete(start())
        loop.run_forever()

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    assert started.wait(5)

    yield state["port"], registry

    async def stop():
        state["server"].close()
        await state["server"].wait_closed()

    asyncio.run_coroutine_threadsafe(stop(), loop).result(5)
    loop.call_soon_threadsafe(loop.stop)
    thread.join(5)


def wait_until(condition, timeout=2.0):
    end = time.time() + timeout
    while time.time() < end:
        if condition():
            return True
        time.sleep(0.02)
    return False


def raw_exchange(port, payload: bytes) -> dict:
    with socket.create_connection(("127.0.0.1", port), timeout=3) as sock:
        sock.sendall(payload)
        line = sock.makefile("rb").readline()
    return json.loads(line)


def test_registrar_accepts_connection(registrar):
    port, _ = registrar
    with RegistrarConnection("127.0.0.1", port) as conn:
        assert conn.connected


def test_register_returns_ok_and_stores_user(registrar):
    port, registry = registrar
    with RegistrarConnection("127.0.0.1", port) as conn:
        response = conn.register("alice", reply_address="192.168.1.10:5000")
        assert response["type"] == msg.RESPONSE
        assert response["method"] == msg.REGISTER
        assert response["status_code"] == 200
        assert response["status_phrase"] == "OK"
        assert registry.lookup("alice").address == "192.168.1.10:5000"


def test_register_without_reply_address_uses_connection_address(registrar):
    port, registry = registrar
    with RegistrarConnection("127.0.0.1", port) as conn:
        request = msg.make_request(msg.REGISTER, "alice", msg.REGISTRAR_NAME)
        assert conn.request(request)["status_code"] == 200
        assert registry.lookup("alice").address.startswith("127.0.0.1:")


def test_two_users_can_register(registrar):
    port, registry = registrar
    with RegistrarConnection("127.0.0.1", port) as alice, \
            RegistrarConnection("127.0.0.1", port) as bob:
        assert alice.register("alice")["status_code"] == 200
        assert bob.register("bob")["status_code"] == 200
        assert registry.usernames() == ["alice", "bob"]


def test_duplicate_username_is_rejected(registrar):
    port, _ = registrar
    with RegistrarConnection("127.0.0.1", port) as first, \
            RegistrarConnection("127.0.0.1", port) as second:
        assert first.register("alice")["status_code"] == 200
        response = second.register("alice")
        assert response["status_code"] == 409
        assert response["status_phrase"] == "USERNAME_TAKEN"


def test_user_removed_when_connection_closes(registrar):
    port, registry = registrar
    with RegistrarConnection("127.0.0.1", port) as conn:
        conn.register("alice")
    assert wait_until(lambda: "alice" not in registry)


@pytest.mark.parametrize("payload", [
    b"ovo nije json\n",
    b"{}\n",
    b'{"version": "0.1", "type": "REQUEST"}\n',
    b"\xff\xfe\n",
])
def test_invalid_request_gets_400(registrar, payload):
    port, _ = registrar
    response = raw_exchange(port, payload)
    assert response["status_code"] == 400
    assert response["status_phrase"] == "BAD_REQUEST"


@pytest.mark.parametrize("username", ["", "ime sa razmakom", "registrar", "x" * 33])
def test_invalid_username_gets_400(registrar, username):
    port, registry = registrar
    request = msg.make_request(msg.REGISTER, username, msg.REGISTRAR_NAME)
    response = raw_exchange(port, json.dumps(request).encode() + b"\n")
    assert response["status_code"] == 400
    assert len(registry) == 0


def test_server_keeps_working_after_bad_message(registrar):
    port, _ = registrar
    with RegistrarConnection("127.0.0.1", port) as conn:
        conn._sock.sendall(b"smece\n")
        assert conn.receive()["status_code"] == 400
        # ista konekcija i dalje radi
        assert conn.register("alice")["status_code"] == 200


def test_invite_is_forwarded_to_registered_callee(registrar):
    port, registry = registrar
    with RegistrarConnection("127.0.0.1", port) as alice, \
            RegistrarConnection("127.0.0.1", port) as bob:
        assert alice.register("alice")["status_code"] == 200
        assert bob.register("bob")["status_code"] == 200
        invite = msg.make_request(msg.INVITE, "alice", "bob", call_id="call-1", sequence=2)
        alice.send(invite)
        assert bob.receive() == invite
        assert registry.lookup_call("call-1").caller == "alice"


def test_full_invite_ack_and_bye_flow_is_routed(registrar):
    port, registry = registrar
    with RegistrarConnection("127.0.0.1", port) as alice, \
            RegistrarConnection("127.0.0.1", port) as bob:
        alice.register("alice")
        bob.register("bob")
        invite = msg.make_request(msg.INVITE, "alice", "bob", call_id="call-1", sequence=2)
        alice.send(invite)
        assert bob.receive() == invite

        ringing = msg.make_response(invite, msg.RINGING, sender="bob")
        bob.send(ringing)
        assert alice.receive() == ringing
        accepted = msg.make_response(invite, msg.ACCEPTED, sender="bob")
        bob.send(accepted)
        assert alice.receive() == accepted

        ack = msg.make_request(msg.ACK, "alice", "bob", call_id="call-1", sequence=3)
        alice.send(ack)
        assert bob.receive() == ack
        assert registry.lookup_call("call-1").phase == "ACTIVE"

        bye = msg.make_request(msg.BYE, "bob", "alice", call_id="call-1", sequence=3)
        bob.send(bye)
        assert alice.receive() == bye
        ok = msg.make_response(bye, msg.OK, sender="alice")
        alice.send(ok)
        assert bob.receive() == ok
        assert registry.lookup_call("call-1") is None
        assert registry.lookup("alice").status == "IDLE"
        assert registry.lookup("bob").status == "IDLE"


def test_rejection_is_forwarded_and_releases_users(registrar):
    port, registry = registrar
    with RegistrarConnection("127.0.0.1", port) as alice, \
            RegistrarConnection("127.0.0.1", port) as bob:
        alice.register("alice")
        bob.register("bob")
        invite = msg.make_request(msg.INVITE, "alice", "bob", call_id="call-1", sequence=2)
        alice.send(invite)
        bob.receive()
        rejected = msg.make_response(invite, msg.REJECTED, sender="bob")
        bob.send(rejected)
        assert alice.receive() == rejected
        assert registry.lookup_call("call-1") is None
        assert registry.lookup("alice").status == "IDLE"
        assert registry.lookup("bob").status == "IDLE"


def test_spoofed_sender_and_invalid_transition_get_400_without_state_change(registrar):
    port, registry = registrar
    with RegistrarConnection("127.0.0.1", port) as alice, \
            RegistrarConnection("127.0.0.1", port) as bob:
        alice.register("alice")
        bob.register("bob")
        spoofed = msg.make_request(msg.INVITE, "bob", "alice", call_id="call-1", sequence=2)
        assert alice.request(spoofed)["status_code"] == 400
        assert registry.lookup_call("call-1") is None

        invite = msg.make_request(msg.INVITE, "alice", "bob", call_id="call-1", sequence=2)
        alice.send(invite)
        bob.receive()
        invalid_ack = msg.make_request(msg.ACK, "alice", "bob", call_id="call-1", sequence=3)
        assert alice.request(invalid_ack)["status_code"] == 400
        assert registry.lookup_call("call-1").phase == "WAITING_FOR_ANSWER"
