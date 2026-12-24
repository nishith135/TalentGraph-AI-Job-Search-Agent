from __future__ import annotations

import pytest

from db.postgres import PostgresClient


class FakeCursor:
    def __init__(self, rows: list[tuple] = (), columns: list[str] = ()) -> None:
        self.rows = rows
        self.description = [(column,) for column in columns]
        self.executed: tuple[str, tuple] | None = None

    def execute(self, sql: str, params: tuple) -> None:
        self.executed = (sql, params)

    def fetchall(self) -> list[tuple]:
        return self.rows

    def close(self) -> None:
        return None


class FakeConnection:
    def __init__(self, cursor: FakeCursor) -> None:
        self.fake_cursor = cursor
        self.commits = 0
        self.rollbacks = 0

    def cursor(self) -> FakeCursor:
        return self.fake_cursor

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1


def client_for(cursor: FakeCursor) -> tuple[PostgresClient, FakeConnection]:
    connection = FakeConnection(cursor)
    return PostgresClient("postgresql://fake", lambda _url: connection), connection


def test_table_select_parameterizes_filters_and_maps_rows() -> None:
    cursor = FakeCursor([(7, "Acme")], ["id", "company"])
    client, connection = client_for(cursor)

    response = client.table("job_postings").select("id, company").eq("source", "adzuna").limit(1).execute()

    assert response.data == [{"id": 7, "company": "Acme"}]
    assert cursor.executed == (
        "SELECT id, company FROM job_postings WHERE source = %s LIMIT %s",
        ("adzuna", 1),
    )
    assert connection.commits == 1


def test_table_update_and_insert_return_rows() -> None:
    cursor = FakeCursor([(7,)], ["id"])
    client, _ = client_for(cursor)

    response = client.table("job_postings").update({"title": "Engineer"}).eq("id", 7).execute()
    assert response.data == [{"id": 7}]
    assert cursor.executed == (
        "UPDATE job_postings SET title = %s WHERE id = %s RETURNING *",
        ("Engineer", 7),
    )


def test_table_in_parameterizes_each_value() -> None:
    cursor = FakeCursor([(7,)], ["id"])
    client, _ = client_for(cursor)

    response = client.table("job_postings").select("id").in_("id", [7, 8]).execute()

    assert response.data == [{"id": 7}]
    assert cursor.executed == (
        "SELECT id FROM job_postings WHERE id IN (%s, %s)",
        (7, 8),
    )


def test_match_jobs_preserves_embedding_rpc_contract() -> None:
    cursor = FakeCursor([(7, 0.12)], ["id", "distance"])
    client, _ = client_for(cursor)

    response = client.rpc("match_jobs", {"query_embedding": [1, 0.5], "match_count": 50}).execute()

    assert response.data == [{"id": 7, "distance": 0.12}]
    assert cursor.executed == (
        "SELECT * FROM match_jobs(%s::vector, %s)",
        ("[1.0,0.5]", 50),
    )


@pytest.mark.parametrize("name", ["job_postings;drop", "job-postings"])
def test_identifiers_are_not_interpolated_from_untrusted_input(name: str) -> None:
    client, _ = client_for(FakeCursor())
    with pytest.raises(ValueError):
        client.table(name)


def test_match_jobs_rejects_invalid_embedding() -> None:
    client, _ = client_for(FakeCursor())
    with pytest.raises(ValueError, match="query_embedding"):
        client.rpc("match_jobs", {"query_embedding": [], "match_count": 1}).execute()
