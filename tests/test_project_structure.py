import importlib
import pytest


@pytest.mark.parametrize("package", [
    "registrar",
    "client",
    "signaling",
    "codec",
    "transport"
])
def test_package_import(package):
    assert importlib.import_module(package) is not None