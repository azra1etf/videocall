"""End-to-end PB-12 testovi sa stvarnim registrarom i klijentima."""

import asyncio
import threading
import time

import pytest

from client.call_controller import CallController, IDLE, INCOMING, IN_CALL
from client.connection import RegistrarConnection
from registrar.registry import BUSY, Registry
from registrar.server import RegistrarServer


@pytest.fixture
def registrar():
    registry = Registry()
    loop = asyncio.new_event_loop()
    ready = threading.Event()
    state = {}

    async def start():
        server = await RegistrarServer(registry).start("127.0.0.1", 0)
        state["server"] = server
        state["port"] = server.sockets[0].getsockname()[1]
        ready.set()

    def run():
        asyncio.set_event_loop(loop)
        loop.run_until_complete(start())
        loop.run_forever()

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    assert ready.wait(2)
    yield state["port"], registry
    async def stop():
        state["server"].close()
        await state["server"].wait_closed()
    asyncio.run_coroutine_threadsafe(stop(), loop).result(2)
    loop.call_soon_threadsafe(loop.stop)
    thread.join(2)


def wait_for(predicate, timeout=2):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        threading.Event().wait(0.01)
    return False


def controllers(port, names=("alice", "bob")):
    items = []
    for name in names:
        controller = CallController(RegistrarConnection("127.0.0.1", port))
        controller.start()
        assert controller.register(name)
        items.append(controller)
    return items


def close_all(items):
    for controller in items:
        controller.stop()
        controller.connection.close()


def establish(alice, bob):
    assert alice.call("bob")
    assert wait_for(lambda: bob.state == INCOMING)
    assert bob.accept()
    assert wait_for(lambda: alice.state == IN_CALL and bob.state == IN_CALL)


def test_real_clients_establish_and_end_call_in_both_directions(registrar):
    port, registry = registrar
    items = controllers(port)
    alice, bob = items
    try:
        establish(alice, bob)
        session = next(iter(registry._calls.values()))
        assert session.caller == "alice" and session.callee == "bob"
        assert registry.lookup("alice").status == BUSY
        assert bob.hangup()
        assert wait_for(lambda: alice.state == IDLE and bob.state == IDLE)
        assert not registry._calls

        establish(alice, bob)
        assert alice.hangup()
        assert wait_for(lambda: alice.state == IDLE and bob.state == IDLE)
        assert not registry._calls
    finally:
        close_all(items)


def test_real_clients_reject_unknown_and_busy_calls(registrar):
    port, registry = registrar
    items = controllers(port, ("alice", "bob", "carol"))
    alice, bob, carol = items
    try:
        assert alice.call("nobody")
        assert wait_for(lambda: alice.state == IDLE)
        assert not registry._calls

        assert alice.call("bob")
        assert wait_for(lambda: bob.state == INCOMING)
        assert carol.call("bob")
        assert wait_for(lambda: carol.state == IDLE)
        assert bob.reject()
        assert wait_for(lambda: alice.state == IDLE and bob.state == IDLE)
        assert not registry._calls
    finally:
        close_all(items)


def test_successive_calls_and_simultaneous_hangup_do_not_leave_busy_users(registrar):
    port, registry = registrar
    items = controllers(port)
    alice, bob = items
    try:
        establish(alice, bob)
        barrier = threading.Barrier(2)
        threads = [
            threading.Thread(target=lambda c=c: (barrier.wait(), c.hangup()))
            for c in (alice, bob)
        ]
        for thread in threads: thread.start()
        for thread in threads: thread.join(1)
        assert wait_for(lambda: alice.state == IDLE and bob.state == IDLE)
        assert not registry._calls
        assert registry.lookup("alice").status != BUSY
        assert registry.lookup("bob").status != BUSY

        establish(alice, bob)
        assert bob.reject() is False  # odbijanje aktivnog poziva nije dozvoljeno
        assert alice.hangup()
        assert wait_for(lambda: alice.state == IDLE and bob.state == IDLE)
    finally:
        close_all(items)
