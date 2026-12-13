"""Fallback dependency stubs when optional runtime packages are absent in test env."""

import sys
import types
from unittest.mock import MagicMock


def ensure_test_dependencies():
    """Provide fallback stubs when optional runtime packages are absent."""
    if "dotenv" not in sys.modules:
        try:
            import dotenv  # noqa: F401
        except ImportError:
            dotenv_stub = types.ModuleType("dotenv")
            dotenv_stub.load_dotenv = lambda *args, **kwargs: None
            sys.modules["dotenv"] = dotenv_stub

    if "mysql.connector" not in sys.modules:
        try:
            import mysql.connector  # noqa: F401
        except ImportError:
            mysql_pkg = types.ModuleType("mysql")
            connector_mod = types.ModuleType("mysql.connector")

            class _FakeMySQLError(Exception):
                pass

            connector_mod.Error = _FakeMySQLError
            connector_mod.pooling = types.SimpleNamespace(MySQLConnectionPool=MagicMock())
            mysql_pkg.connector = connector_mod
            sys.modules["mysql"] = mysql_pkg
            sys.modules["mysql.connector"] = connector_mod
