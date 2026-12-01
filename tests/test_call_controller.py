import queue

from client.call_controller import (
    CALLING, IDLE, INCOMING, IN_CALL, RINGING, TERMINATING, UNREGISTERED,
    WAIT_ACK, CallController,
)
from signaling import message as msg


class FakeConnection:
    def __init__(self):
        self.connected = True
        self.sent = []
        self.sequence = 0
        self.responses = queue.Queue()

    def connect(self): self.connected = True
    def next_sequence(self):
        self.sequence += 1
        return self.sequence
    def register(self, username, timeout=None): return self.responses.get_nowait()
    def send(self, message): self.sent.append(message)
    def send_request(self, message):
        self.sent.append(message)
        return message
    def wait_for_response(self, key, timeout=None): return self.responses.get()


def response(request, status, sender):
    return msg.make_response(request, status, sender=sender)


def registered_controller():
    connection = FakeConnection()
    controller = CallController(connection)
    connection.responses.put(msg.make_response(
        msg.make_request(msg.REGISTER, "alice", "registrar", call_id="reg", sequence=1), msg.OK,
        sender="registrar"))
    assert controller.register("alice")
    return controller, connection


def test_registration_and_invalid_commands():
    controller = CallController(FakeConnection())
    assert controller.state == UNREGISTERED
    assert not controller.call("bob")
    assert not controller.accept()
    assert not controller.reject()
    assert not controller.hangup()


def test_outgoing_ringing_accepted_sends_ack_and_enters_call():
    controller, connection = registered_controller()
    assert controller.call("bob")
    invite = connection.sent[-1]
    controller._handle_event(response(invite, msg.RINGING, "bob"))
    assert controller.state == RINGING
    controller._outgoing_final(response(invite, msg.ACCEPTED, "bob"))
    assert connection.sent[-1]["method"] == msg.ACK
    assert controller.state == IN_CALL


def test_outgoing_failure_returns_to_idle():
    controller, connection = registered_controller()
    controller.call("bob")
    invite = connection.sent[-1]
    controller._outgoing_final(response(invite, msg.BUSY, "registrar"))
    assert controller.state == IDLE


def test_incoming_invite_rings_accepts_and_ack_activates():
    controller, connection = registered_controller()
    invite = msg.make_request(msg.INVITE, "bob", "alice", call_id="call-1", sequence=2)
    controller._handle_event(invite)
    assert controller.state == INCOMING
    assert connection.sent[-1]["status_code"] == msg.RINGING[0]
    assert controller.accept()
    assert controller.state == WAIT_ACK
    assert connection.sent[-1]["status_code"] == msg.ACCEPTED[0]
    controller._handle_event(msg.make_request(msg.ACK, "bob", "alice", call_id="call-1", sequence=3))
    assert controller.state == IN_CALL


def test_reject_and_unrelated_messages_do_not_damage_state():
    controller, connection = registered_controller()
    invite = msg.make_request(msg.INVITE, "bob", "alice", call_id="call-1", sequence=2)
    controller._handle_event(invite)
    controller._handle_event(msg.make_request(msg.ACK, "eve", "alice", call_id="other", sequence=3))
    assert controller.state == INCOMING
    assert controller.reject()
    assert controller.state == IDLE
    assert connection.sent[-1]["status_code"] == msg.REJECTED[0]


def test_hangup_and_final_ok_return_to_idle():
    controller, connection = registered_controller()
    controller.call("bob")
    invite = connection.sent[-1]
    controller._outgoing_final(response(invite, msg.ACCEPTED, "bob"))
    assert controller.hangup()
    bye = connection.sent[-1]
    assert controller.state == TERMINATING
    controller._bye_final(response(bye, msg.OK, "bob"))
    assert controller.state == IDLE


def test_incoming_bye_sends_ok_and_clears_call():
    controller, connection = registered_controller()
    controller.call("bob")
    invite = connection.sent[-1]
    controller._outgoing_final(response(invite, msg.ACCEPTED, "bob"))
    bye = msg.make_request(msg.BYE, "bob", "alice", call_id=invite["call_id"], sequence=4)
    controller._handle_event(bye)
    assert connection.sent[-1]["status_code"] == msg.OK[0]
    assert controller.state == IDLE
