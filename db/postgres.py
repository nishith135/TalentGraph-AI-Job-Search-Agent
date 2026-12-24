"""Small PostgreSQL adapter with the fluent surface used by TalentGraph.

The adapter intentionally mirrors the subset of the Supabase Python client's
table/RPC API used by ingestion and retrieval. Connections are opened lazily,
so importing the application does not require a running database.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Callable, Mapping, Sequence


ConnectionFactory = Callable[[str], Any]
_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@dataclass(frozen=True)
class PostgresResponse:
    """Response compatible with the callers' use of ``response.data``."""

    data: list[dict[str, Any]]


def _validate_identifier(value: str, label: str) -> str:
    if not _IDENTIFIER.fullmatch(value):
        raise ValueError(f"Invalid {label} identifier")
    return value


def _row_dicts(cursor: Any) -> list[dict[str, Any]]:
    rows = cursor.fetchall()
    columns = [column[0] for column in cursor.description or []]
    return [dict(zip(columns, row)) for row in rows]


def _vector_literal(values: Sequence[float | int]) -> str:
    """Encode a numeric embedding as a pgvector literal without SQL text."""

    if not values:
        raise ValueError("query_embedding must not be empty")
    try:
        numbers = [float(value) for value in values]
    except (TypeError, ValueError) as exc:
        raise ValueError("query_embedding must contain only numbers") from exc
    return "[" + ",".join(str(number) for number in numbers) + "]"


class PostgresClient:
    """Lazy PostgreSQL client exposing the project's existing database surface."""

    def __init__(
        self,
        database_url: str,
        connection_factory: ConnectionFactory | None = None,
    ) -> None:
        self.database_url = database_url
        self._connection_factory = connection_factory
        self._connection: Any | None = None

    def _connect(self) -> Any:
        if self._connection is None:
            if not self.database_url or not self.database_url.strip():
                raise RuntimeError("DATABASE_URL is required for database access")
            factory = self._connection_factory or _default_connection_factory
            self._connection = factory(self.database_url)
        return self._connection

    def table(self, name: str) -> "TableQuery":
        return TableQuery(self, _validate_identifier(name, "table"))

    def rpc(self, name: str, params: Mapping[str, Any]) -> "RpcQuery":
        return RpcQuery(self, _validate_identifier(name, "function"), dict(params))


class _Query:
    def __init__(self, client: PostgresClient) -> None:
        self.client = client

    def _execute(self, sql: str, params: Sequence[Any] = ()) -> PostgresResponse:
        connection = self.client._connect()
        cursor = connection.cursor()
        try:
            cursor.execute(sql, tuple(params))
            data = _row_dicts(cursor) if cursor.description else []
            connection.commit()
            return PostgresResponse(data)
        except Exception:
            connection.rollback()
            raise
        finally:
            cursor.close()


class TableQuery(_Query):
    def __init__(self, client: PostgresClient, table: str) -> None:
        super().__init__(client)
        self.table_name = table
        self._operation = "select"
        self._columns = "*"
        self._values: dict[str, Any] = {}
        self._filters: list[tuple[str, str, Any]] = []
        self._limit: int | None = None

    def select(self, columns: str = "*") -> "TableQuery":
        if columns != "*":
            selected = [_validate_identifier(column.strip(), "column") for column in columns.split(",")]
            self._columns = ", ".join(selected)
        return self

    def update(self, values: Mapping[str, Any]) -> "TableQuery":
        self._operation = "update"
        self._values = dict(values)
        return self

    def insert(self, values: Mapping[str, Any]) -> "TableQuery":
        self._operation = "insert"
        self._values = dict(values)
        return self

    def eq(self, column: str, value: Any) -> "TableQuery":
        self._filters.append((_validate_identifier(column, "column"), "=", value))
        return self

    def in_(self, column: str, values: Sequence[Any]) -> "TableQuery":
        values = tuple(values)
        if not values:
            self._filters.append(("1", "=", 0))
            return self
        self._filters.append((_validate_identifier(column, "column"), "IN", values))
        return self

    def is_(self, column: str, value: str) -> "TableQuery":
        if value != "null":
            raise ValueError("Only IS NULL is supported by this adapter")
        self._filters.append((_validate_identifier(column, "column"), "IS", None))
        return self

    def limit(self, count: int) -> "TableQuery":
        if count < 0:
            raise ValueError("limit must be non-negative")
        self._limit = count
        return self

    def execute(self) -> PostgresResponse:
        if self._operation == "select":
            sql = f"SELECT {self._columns} FROM {self.table_name}"
            params: list[Any] = []
            sql, params = _where_clause(sql, params, self._filters)
            if self._limit is not None:
                sql += " LIMIT %s"
                params.append(self._limit)
            return self._execute(sql, params)

        columns = [_validate_identifier(column, "column") for column in self._values]
        if not columns:
            raise ValueError(f"{self._operation} requires values")
        params = [self._values[column] for column in columns]
        if self._operation == "insert":
            placeholders = ", ".join(["%s"] * len(columns))
            sql = (
                f"INSERT INTO {self.table_name} ({', '.join(columns)}) "
                f"VALUES ({placeholders}) RETURNING *"
            )
        else:
            assignments = ", ".join(f"{column} = %s" for column in columns)
            sql = f"UPDATE {self.table_name} SET {assignments}"
            sql, params = _where_clause(sql, params, self._filters)
            sql += " RETURNING *"
        return self._execute(sql, params)


class RpcQuery(_Query):
    def __init__(self, client: PostgresClient, name: str, params: dict[str, Any]) -> None:
        super().__init__(client)
        self.name = name
        self.params = params

    def execute(self) -> PostgresResponse:
        if self.name != "match_jobs":
            raise ValueError(f"Unsupported PostgreSQL function: {self.name}")
        try:
            embedding = _vector_literal(self.params["query_embedding"])
            match_count = int(self.params["match_count"])
        except KeyError as exc:
            raise ValueError(f"match_jobs missing parameter: {exc.args[0]}") from exc
        if match_count < 0:
            raise ValueError("match_count must be non-negative")
        return self._execute(
            "SELECT * FROM match_jobs(%s::vector, %s)",
            (embedding, match_count),
        )


def _where_clause(
    sql: str,
    params: list[Any],
    filters: Sequence[tuple[str, str, Any]],
) -> tuple[str, list[Any]]:
    if not filters:
        return sql, params
    clauses = []
    for column, operator, value in filters:
        if operator == "IS":
            clauses.append(f"{column} IS NULL")
        elif operator == "IN":
            clauses.append(f"{column} IN ({', '.join(['%s'] * len(value))})")
            params.extend(value)
        else:
            clauses.append(f"{column} {operator} %s")
            params.append(value)
    return f"{sql} WHERE {' AND '.join(clauses)}", params


def _default_connection_factory(database_url: str) -> Any:
    try:
        import psycopg
    except ImportError as exc:
        raise RuntimeError(
            "The PostgreSQL adapter requires psycopg; install requirements.txt"
        ) from exc
    return psycopg.connect(database_url)
