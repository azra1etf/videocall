"""Testovi pozadinskog prijema signalizacije na klijentu."""

import queue
import socket
import threading

import pytest

from client.connection import (
    ConnectionClosedError,
    RegistrarConnection,
    ResponseTimeoutError,
)
from signaling import message as msg


class ScriptedServer:
    def __init__(self):
        self.listener = socket.socket()
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(1)
        self.port = self.listener.getsockname()[1]
        self.connections = queue.Queue()
        self.thread = threading.Thread(target=self._accept, daemon=True)
        self.thread.start()

    def _accept(self):
        try:
            connection, _ = self.listener.accept()
            self.connections.put(connection)
        except OSError:
            pass

    def connection(self):
        return self.connections.get(timeout=1)

    def close(self):
        try:
            self.listener.close()
        finally:
            self.thread.join(timeout=1)


@pytest.fixture
def scripted_server():
    server = ScriptedServer()
    yield server
    server.close()


def request(method, sender="alice", receiver="registrar", call_id="id-1", sequence=1):
    return msg.make_request(method, sender, receiver, call_id=call_id, sequence=sequence)


def test_response_is_correlated_while_unsolicited_invite_becomes_event(scripted_server):
    with RegistrarConnection("127.0.0.1", scripted_server.port) as connection:
        server_connection = scripted_server.connection()
        register = request(msg.REGISTER)
        key = connection.send_request(register)
        incoming = request(msg.INVITE, "bob", "alice", "call-1", 3)
        response = msg.make_response(register, msg.OK, sender=msg.REGISTRAR_NAME)
        server_connection.sendall(msg.encode(incoming) + msg.encode(response))

        assert connection.wait_for_response(key) == response
        assert connection.get_event(timeout=1) == incoming
        server_connection.close()


def test_ringing_is_event_and_final_invite_response_completes_wait(scripted_server):
    with RegistrarConnection("127.0.0.1", scripted_server.port) as connection:
        server_connection = scripted_server.connection()
        invite = request(msg.INVITE, "alice", "bob", "call-1", 2)
        key = connection.send_request(invite)
        ringing = msg.make_response(invite, msg.RINGING, sender="bob")
        accepted = msg.make_response(invite, msg.ACCEPTED, sender="bob")
        server_connection.sendall(msg.encode(ringing) + msg.encode(accepted))

        assert connection.wait_for_response(key) == accepted
        assert connection.get_event(timeout=1) == ringing
        server_connection.close()


def test_response_with_wrong_sender_is_not_matched_to_request(scripted_server):
    with RegistrarConnection("127.0.0.1", scripted_server.port) as connection:
        server_connection = scripted_server.connection()
        register = request(msg.REGISTER)
        key = connection.send_request(register)
        wrong_sender = msg.make_response(register, msg.OK, sender="mallory")
        correct = msg.make_response(register, msg.OK, sender=msg.REGISTRAR_NAME)
        server_connection.sendall(msg.encode(wrong_sender) + msg.encode(correct))

        assert connection.wait_for_response(key) == correct
        assert connection.get_event(timeout=1) == wrong_sender
        server_connection.close()


def test_fragmented_message_is_reassembled(scripted_server):
    with RegistrarConnection("127.0.0.1", scripted_server.port) as connection:
        server_connection = scripted_server.connection()
        invite = request(msg.INVITE, "bob", "alice", "call-1", 2)
        raw = msg.encode(invite)
        server_connection.sendall(raw[:7])
        server_connection.sendall(raw[7:])
        assert connection.get_event(timeout=1) == invite
        server_connection.close()


def test_coalesced_ack_and_bye_are_separate_events(scripted_server):
    with RegistrarConnection("127.0.0.1", scripted_server.port) as connection:
        server_connection = scripted_server.connection()
        ack = request(msg.ACK, "alice", "bob", "call-1", 3)
        bye = request(msg.BYE, "bob", "alice", "call-1", 4)
        server_connection.sendall(msg.encode(ack) + msg.encode(bye))
        assert connection.get_event(timeout=1) == ack
        assert connection.get_event(timeout=1) == bye
        server_connection.close()


def test_idle_open_connection_does_not_time_out(scripted_server):
    with RegistrarConnection("127.0.0.1", scripted_server.port) as connection:
        server_connection = scripted_server.connection()
        with pytest.raises(ResponseTimeoutError):
            connection.get_event(timeout=0.05)
        assert connection.connected
        server_connection.close()


def test_late_response_after_timeout_is_event_not_response_for_reused_key(scripted_server):
    with RegistrarConnection("127.0.0.1", scripted_server.port) as connection:
        server_connection = scripted_server.connection()
        register = request(msg.REGISTER)
        key = connection.send_request(register)
        with pytest.raises(ResponseTimeoutError):
            connection.wait_for_response(key, timeout=0.05)
        response = msg.make_response(register, msg.OK, sender=msg.REGISTRAR_NAME)
        server_connection.sendall(msg.encode(response))
        assert connection.get_event(timeout=1) == response
        with pytest.raises(ValueError):
            connection.send_request(register)
        server_connection.close()


def test_invalid_or_oversized_data_closes_connection_controlled(scripted_server):
    with RegistrarConnection("127.0.0.1", scripted_server.port) as connection:
        server_connection = scripted_server.connection()
        server_connection.sendall(b"x" * (msg.MAX_MESSAGE_SIZE + 1))
        assert connection.wait_closed(timeout=1)
        assert isinstance(connection.disconnect_error, msg.ProtocolError)
        server_connection.close()


def test_close_releases_waiter_and_is_idempotent(scripted_server):
    connection = RegistrarConnection("127.0.0.1", scripted_server.port)
    connection.connect()
    server_connection = scripted_server.connection()
    result = queue.Queue()
    register = request(msg.REGISTER)

    def wait_for_register():
        try:
            connection.request(register, timeout=5)
        except BaseException as exc:
            result.put(exc)

    waiter = threading.Thread(target=wait_for_register)
    waiter.start()
    connection.close()
    waiter.join(timeout=1)
    assert isinstance(result.get(timeout=1), ConnectionClosedError)
    connection.close()
    assert not connection.connected
    server_connection.close()


def test_reconnect_uses_new_receiver_without_old_cleanup(scripted_server):
    connection = RegistrarConnection("127.0.0.1", scripted_server.port)
    connection.connect()
    old_connection = scripted_server.connection()
    old_connection.close()
    assert connection.wait_closed(timeout=1)
    connection.close()

    # Novi testni server prihvata drugu vezu na novom portu.
    second = ScriptedServer()
    try:
        connection.host = "127.0.0.1"
        connection.port = second.port
        connection.connect()
        new_connection = second.connection()
        event = request(msg.INVITE, "bob", "alice", "call-2", 2)
        new_connection.sendall(msg.encode(event))
        assert connection.get_event(timeout=1) == event
        new_connection.close()
    finally:
        connection.close()
        second.close()
