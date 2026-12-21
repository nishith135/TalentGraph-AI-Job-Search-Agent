from datetime import datetime, timezone
import jwt

from scripts.create_local_user import create_user
from scripts.issue_local_token import issue_token
from scripts.local_auth import hash_password, verify_password


class FakeCursor:
    def __init__(self, rows=()):
        self.rows = list(rows)
        self.executed = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, sql, params=None):
        self.executed.append((sql, params))

    def fetchone(self):
        return self.rows.pop(0) if self.rows else None


class FakeConnection:
    def __init__(self, rows=()):
        self.cursor_obj = FakeCursor(rows)
        self.committed = False
        self.closed = False

    def cursor(self):
        return self.cursor_obj

    def commit(self):
        self.committed = True

    def rollback(self):
        self.committed = False

    def close(self):
        self.closed = True


def test_password_hash_is_salted_and_verifies():
    first = hash_password("correct horse battery staple")
    second = hash_password("correct horse battery staple")
    assert first != second
    assert verify_password("correct horse battery staple", first)
    assert not verify_password("wrong password", first)
    assert not verify_password("correct horse battery staple", "not-a-hash")


def test_create_user_parameterizes_values_and_commits(monkeypatch):
    connection = FakeConnection([("11111111-1111-1111-1111-111111111111",)])
    monkeypatch.setattr("scripts.create_local_user.connect", lambda _url: connection)

    user_id = create_user(" NISHI@example.com ", "Nishi", "a sufficiently long password")

    assert user_id == "11111111-1111-1111-1111-111111111111"
    assert connection.committed and connection.closed
    sql, params = connection.cursor_obj.executed[-1]
    assert "INSERT INTO app_users" in sql
    assert params[0:2] == ("nishi@example.com", "Nishi")
    assert params[2].startswith("scrypt$")


def test_issue_token_verifies_password_and_claims(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "x" * 40)
    password_hash = hash_password("a sufficiently long password")
    connection = FakeConnection([(
        "22222222-2222-2222-2222-222222222222",
        "nishi@example.com",
        "Nishi",
        password_hash,
    )])
    monkeypatch.setattr("scripts.issue_local_token.connect", lambda _url: connection)

    token = issue_token("nishi@example.com", "a sufficiently long password", ttl_seconds=600)
    claims = jwt.decode(token, "x" * 40, algorithms=["HS256"])

    assert claims["sub"] == "22222222-2222-2222-2222-222222222222"
    assert claims["email"] == "nishi@example.com"
    assert claims["display_name"] == "Nishi"
    assert claims["exp"] > datetime.now(timezone.utc).timestamp()


def test_issue_token_rejects_wrong_password_and_weak_secret(monkeypatch):
    password_hash = hash_password("a sufficiently long password")
    connection = FakeConnection([("22222222-2222-2222-2222-222222222222", "nishi@example.com", "Nishi", password_hash)])
    monkeypatch.setattr("scripts.issue_local_token.connect", lambda _url: connection)
    monkeypatch.setenv("JWT_SECRET", "x" * 40)

    try:
        issue_token("nishi@example.com", "incorrect password")
    except ValueError as error:
        assert str(error) == "invalid email or password"
    else:
        raise AssertionError("wrong password was accepted")

    monkeypatch.setenv("JWT_SECRET", "too-short")
    try:
        issue_token("nishi@example.com", "a sufficiently long password")
    except RuntimeError as error:
        assert "at least 32" in str(error)
    else:
        raise AssertionError("weak JWT secret was accepted")
