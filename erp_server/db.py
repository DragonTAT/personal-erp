from contextlib import contextmanager
from typing import Generator
import psycopg
from psycopg.rows import dict_row
from erp_server.config import DATABASE_URL


@contextmanager
def get_conn() -> Generator[psycopg.Connection, None, None]:
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        yield conn
