import json

import pytest

from signaling import message as msg


def register_request(username="alice"):
    return msg.make_request(msg.REGISTER, username, msg.REGISTRAR_NAME,
                            call_id="reg-1", reply_address="192.168.1.10:5000")


def test_encode_decode_roundtrip():
    request = register_request()
    raw = msg.encode(request)
    assert raw.endswith(b"\n")
    assert raw.count(b"\n") == 1
    assert msg.decode(raw) == request


def test_decode_invalid_json():
    with pytest.raises(msg.ProtocolError):
        msg.decode(b"ovo nije json\n")


def test_decode_not_utf8():
    with pytest.raises(msg.ProtocolError):
        msg.decode(b"\xff\xfe\n")


def test_decode_json_array_is_rejected():
    with pytest.raises(msg.ProtocolError):
        msg.decode(b"[1, 2, 3]\n")


@pytest.mark.parametrize("field", ["version", "type", "method", "call_id", "sequence", "from", "to"])
def test_missing_required_field(field):
    request = register_request()
    del request[field]
    with pytest.raises(msg.ProtocolError):
        msg.decode(json.dumps(request).encode() + b"\n")


@pytest.mark.parametrize("field, value", [
    ("method", "HELLO"),
    ("type", "QUESTION"),
    ("version", "9.9"),
    ("sequence", "1"),
    ("sequence", 0),
    ("sequence", True),
    ("from", 123),
])
def test_invalid_field_values(field, value):
    request = register_request()
    request[field] = value
    with pytest.raises(msg.ProtocolError):
        msg.validate(request)


def test_response_requires_status():
    response = msg.make_response(register_request(), msg.OK, sender="registrar")
    msg.validate(response)
    response["status_code"] = None
    with pytest.raises(msg.ProtocolError):
        msg.validate(response)


def test_make_response_mirrors_request():
    request = register_request("bob")
    response = msg.make_response(request, msg.OK, sender="registrar")
    assert response["type"] == msg.RESPONSE
    assert response["status_code"] == 200
    assert response["status_phrase"] == "OK"
    assert response["call_id"] == request["call_id"]
    assert response["sequence"] == request["sequence"]
    assert response["to"] == "bob"
    assert response["from"] == "registrar"


def test_too_large_message_rejected():
    with pytest.raises(msg.ProtocolError):
        msg.decode(b"x" * (msg.MAX_MESSAGE_SIZE + 1))
