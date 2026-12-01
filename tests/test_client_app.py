from client import app


def test_arguments_and_help_include_call_commands():
    args = app.parse_args(["--host", "10.0.0.5", "--port", "6000", "--user", "alice"])
    assert (args.host, args.port, args.user) == ("10.0.0.5", 6000, "alice")
    for command in ("call", "accept", "reject", "hangup", "quit"):
        assert command in app.HELP


def test_do_register_delegates_to_controller():
    class Controller:
        def __init__(self): self.username = None
        def register(self, username):
            self.username = username
            return True
    controller = Controller()
    assert app.do_register(controller, "alice")
    assert controller.username == "alice"
