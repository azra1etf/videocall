import pytest

from registrar.registry import IDLE, Registry, UsernameTaken


def test_register_stores_username_and_address():
    registry = Registry()
    conn = object()
    registry.register("alice", "192.168.1.10:5000", conn)

    user = registry.lookup("alice")
    assert user.username == "alice"
    assert user.address == "192.168.1.10:5000"
    assert user.connection is conn
    assert user.status == IDLE


def test_two_different_users():
    registry = Registry()
    registry.register("alice", "10.0.0.1:5000", object())
    registry.register("bob", "10.0.0.2:5000", object())
    assert registry.usernames() == ["alice", "bob"]
    assert len(registry) == 2


def test_same_name_from_other_connection_is_rejected():
    registry = Registry()
    registry.register("alice", "10.0.0.1:5000", object())
    with pytest.raises(UsernameTaken):
        registry.register("alice", "10.0.0.9:5000", object())
    assert registry.lookup("alice").address == "10.0.0.1:5000"


def test_same_connection_can_refresh_address():
    registry = Registry()
    conn = object()
    registry.register("alice", "10.0.0.1:5000", conn)
    registry.register("alice", "10.0.0.1:6000", conn)
    assert registry.lookup("alice").address == "10.0.0.1:6000"
    assert len(registry) == 1


def test_same_connection_new_name_replaces_old():
    registry = Registry()
    conn = object()
    registry.register("alice", "10.0.0.1:5000", conn)
    registry.register("alice2", "10.0.0.1:5000", conn)
    assert registry.usernames() == ["alice2"]


def test_remove_by_connection():
    registry = Registry()
    conn_a, conn_b = object(), object()
    registry.register("alice", "10.0.0.1:5000", conn_a)
    registry.register("bob", "10.0.0.2:5000", conn_b)

    assert registry.remove_by_connection(conn_a) == "alice"
    assert "alice" not in registry
    assert "bob" in registry
    assert registry.remove_by_connection(conn_a) is None


def test_lookup_unknown_user():
    assert Registry().lookup("nepostojeci") is None
