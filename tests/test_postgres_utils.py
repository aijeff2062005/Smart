from unittest.mock import MagicMock, patch

from src.utils.postgres_utils import PostgresUtils


def _mock_cursor_context(cursor: MagicMock) -> MagicMock:
    context_manager = MagicMock()
    context_manager.__enter__.return_value = cursor
    context_manager.__exit__.return_value = None
    return context_manager


@patch("src.utils.postgres_utils.get_postgres_client")
def test_check_connection_success(mock_get_postgres):
    mock_client = MagicMock()
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = {"?column?": 1}
    mock_client.cursor.return_value = _mock_cursor_context(mock_cursor)
    mock_get_postgres.return_value = mock_client

    postgres = PostgresUtils()

    assert postgres.check_connection() is True
    mock_cursor.execute.assert_called_once_with("SELECT 1")


@patch("src.utils.postgres_utils.get_postgres_client")
def test_execute_runs_query(mock_get_postgres):
    mock_client = MagicMock()
    mock_cursor = MagicMock()
    mock_client.cursor.return_value = _mock_cursor_context(mock_cursor)
    mock_get_postgres.return_value = mock_client

    postgres = PostgresUtils()
    postgres.execute("CREATE TABLE demo (id INT)")

    mock_cursor.execute.assert_called_once_with("CREATE TABLE demo (id INT)", None)


@patch("src.utils.postgres_utils.get_postgres_client")
def test_fetch_one_returns_row(mock_get_postgres):
    mock_client = MagicMock()
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = {"id": 1, "name": "demo"}
    mock_client.cursor.return_value = _mock_cursor_context(mock_cursor)
    mock_get_postgres.return_value = mock_client

    postgres = PostgresUtils()
    result = postgres.fetch_one("SELECT id, name FROM demo WHERE id = %s", (1,))

    assert result == {"id": 1, "name": "demo"}
    mock_cursor.execute.assert_called_once_with("SELECT id, name FROM demo WHERE id = %s", (1,))


@patch("src.utils.postgres_utils.get_postgres_client")
def test_fetch_all_returns_rows(mock_get_postgres):
    mock_client = MagicMock()
    mock_cursor = MagicMock()
    mock_cursor.fetchall.return_value = [{"id": 1}, {"id": 2}]
    mock_client.cursor.return_value = _mock_cursor_context(mock_cursor)
    mock_get_postgres.return_value = mock_client

    postgres = PostgresUtils()
    result = postgres.fetch_all("SELECT id FROM demo")

    assert result == [{"id": 1}, {"id": 2}]
    mock_cursor.execute.assert_called_once_with("SELECT id FROM demo", None)


@patch("src.utils.postgres_utils.get_postgres_client")
def test_table_exists_true(mock_get_postgres):
    mock_client = MagicMock()
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = {"?column?": 1}
    mock_client.cursor.return_value = _mock_cursor_context(mock_cursor)
    mock_get_postgres.return_value = mock_client

    postgres = PostgresUtils()

    assert postgres.table_exists("demo") is True
