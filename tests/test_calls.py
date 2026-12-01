import pytest

from registrar.calls import (
    ACTIVE,
    TERMINATING,
    WAITING_FOR_ACK,
    WAITING_FOR_ANSWER,
    CallError,
    InvalidCall,
    InvalidCallTransition,
    UserBusy,
    UserNotRegistered,
    UsernameChangeNotAllowed,
)
from registrar.registry import BUSY, IDLE, Registry


def registered_users():
    registry = Registry()
    alice_connection = object()
    bob_connection = object()
    registry.register("alice", "10.0.0.1:5000", alice_connection)
    registry.register("bob", "10.0.0.2:5000", bob_connection)
    return registry, alice_connection, bob_connection


def active_call(registry):
    registry.start_call("call-1", "alice", "bob")
    registry.accept_call("call-1", "bob")
    return registry.confirm_call("call-1", "alice")


def test_start_call_reserves_both_registered_users():
    registry, _, _ = registered_users()

    session = registry.start_call("call-1", "alice", "bob")

    assert session.phase == WAITING_FOR_ANSWER
    assert registry.lookup("alice").status == BUSY
    assert registry.lookup("bob").status == BUSY
    assert registry.lookup_call("call-1") is session


@pytest.mark.parametrize(
    "call_id, caller, callee, error",
    [
        ("call-1", "alice", "nobody", UserNotRegistered),
        ("call-1", "alice", "alice", CallError),
        ("", "alice", "bob", InvalidCall),
    ],
)
def test_invalid_call_start_does_not_change_user_statuses(call_id, caller, callee, error):
    registry, _, _ = registered_users()

    with pytest.raises(error):
        registry.start_call(call_id, caller, callee)

    assert registry.lookup("alice").status == IDLE
    assert registry.lookup("bob").status == IDLE
    assert registry.lookup_call("call-1") is None


def test_busy_user_and_duplicate_call_id_are_rejected_without_partial_changes():
    registry, _, _ = registered_users()
    first = registry.start_call("call-1", "alice", "bob")

    with pytest.raises(UserBusy):
        registry.start_call("call-2", "alice", "bob")
    with pytest.raises(InvalidCall):
        registry.start_call("call-1", "alice", "bob")

    assert registry.lookup_call("call-1") is first
    assert registry.lookup_call("call-2") is None
    assert registry.lookup("alice").status == BUSY
    assert registry.lookup("bob").status == BUSY


def test_callee_accepts_then_caller_confirms_active_call():
    registry, _, _ = registered_users()
    registry.start_call("call-1", "alice", "bob")

    accepted = registry.accept_call("call-1", "bob")
    assert accepted.phase == WAITING_FOR_ACK

    confirmed = registry.confirm_call("call-1", "alice")

    assert confirmed.phase == ACTIVE


def test_wrong_participant_or_phase_does_not_change_session():
    registry, _, _ = registered_users()
    session = registry.start_call("call-1", "alice", "bob")

    with pytest.raises(InvalidCallTransition):
        registry.accept_call("call-1", "alice")
    with pytest.raises(InvalidCallTransition):
        registry.confirm_call("call-1", "alice")
    with pytest.raises(InvalidCallTransition):
        registry.end_call("call-1", "alice")

    assert registry.lookup_call("call-1") is session
    assert session.phase == WAITING_FOR_ANSWER


def test_reject_releases_both_users_and_allows_new_call():
    registry, _, _ = registered_users()
    registry.start_call("call-1", "alice", "bob")

    registry.reject_call("call-1", "bob")
    next_session = registry.start_call("call-2", "bob", "alice")

    assert registry.lookup_call("call-1") is None
    assert next_session.phase == WAITING_FOR_ANSWER
    assert registry.lookup("alice").status == BUSY
    assert registry.lookup("bob").status == BUSY


@pytest.mark.parametrize("participant", ["alice", "bob"])
def test_either_participant_can_end_active_call(participant):
    registry, _, _ = registered_users()
    active_call(registry)

    registry.end_call("call-1", participant)

    assert registry.lookup_call("call-1") is None
    assert registry.lookup("alice").status == IDLE
    assert registry.lookup("bob").status == IDLE
    assert registry.start_call("call-2", "alice", "bob").phase == WAITING_FOR_ANSWER


def test_non_participant_cannot_end_active_call():
    registry, _, _ = registered_users()
    active_call(registry)

    with pytest.raises(InvalidCallTransition):
        registry.end_call("call-1", "charlie")

    assert registry.lookup_call("call-1").phase == ACTIVE
    assert registry.lookup("alice").status == BUSY
    assert registry.lookup("bob").status == BUSY


def test_bye_transaction_keeps_call_until_other_participant_confirms():
    registry, _, _ = registered_users()
    active_call(registry)

    terminating = registry.begin_end_call("call-1", "alice", 7)
    assert terminating.phase == TERMINATING
    assert registry.lookup_call("call-1") is terminating

    completed = registry.complete_end_call("call-1", "bob", 7)
    assert completed is terminating
    assert registry.lookup_call("call-1") is None
    assert registry.lookup("alice").status == IDLE
    assert registry.lookup("bob").status == IDLE


def test_wrong_bye_confirmation_does_not_end_call():
    registry, _, _ = registered_users()
    active_call(registry)
    registry.begin_end_call("call-1", "alice", 7)

    with pytest.raises(InvalidCallTransition):
        registry.complete_end_call("call-1", "bob", 8)

    assert registry.lookup_call("call-1").phase == TERMINATING


def test_connection_removal_cleans_call_and_releases_other_participant():
    registry, alice_connection, _ = registered_users()
    registry.start_call("call-1", "alice", "bob")

    assert registry.remove_by_connection(alice_connection) == "alice"

    assert registry.lookup("alice") is None
    assert registry.lookup("bob").status == IDLE
    assert registry.lookup_call("call-1") is None


def test_late_cleanup_of_old_connection_does_not_damage_new_call():
    registry, old_alice_connection, _ = registered_users()
    registry.start_call("call-1", "alice", "bob")
    registry.remove_by_connection(old_alice_connection)

    new_alice_connection = object()
    registry.register("alice", "10.0.0.3:5000", new_alice_connection)
    new_session = registry.start_call("call-2", "alice", "bob")

    assert registry.remove_by_connection(old_alice_connection) is None
    assert registry.lookup_call("call-2") is new_session
    assert registry.lookup("alice").status == BUSY
    assert registry.lookup("bob").status == BUSY


def test_refreshing_registration_preserves_busy_status_and_session():
    registry, alice_connection, _ = registered_users()
    session = registry.start_call("call-1", "alice", "bob")

    refreshed = registry.register("alice", "10.0.0.9:6000", alice_connection)

    assert refreshed.address == "10.0.0.9:6000"
    assert refreshed.status == BUSY
    assert registry.lookup_call("call-1") is session


def test_free_user_can_change_name_but_busy_user_cannot():
    registry, alice_connection, _ = registered_users()

    registry.register("alice2", "10.0.0.1:5000", alice_connection)
    assert registry.usernames() == ["alice2", "bob"]

    registry.start_call("call-1", "alice2", "bob")
    with pytest.raises(UsernameChangeNotAllowed):
        registry.register("alice3", "10.0.0.1:5000", alice_connection)

    assert registry.usernames() == ["alice2", "bob"]
    assert registry.lookup_call("call-1").caller == "alice2"
