"""Memoria conversacional: `InMemorySaver` (original) o PostgreSQL si hay DATABASE_URL."""
from langgraph.checkpoint.memory import InMemorySaver


def create_checkpointer(database_url: str):
    if not database_url:
        return InMemorySaver()
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    pool = ConnectionPool(
        database_url, min_size=0, max_size=2, max_idle=60, open=True,
        check=ConnectionPool.check_connection,
        kwargs={"autocommit": True, "client_encoding": "utf8", "prepare_threshold": None, "row_factory": dict_row})
    saver = PostgresSaver(pool)
    saver.setup()
    return saver
