import pytest
import psycopg
from psycopg.rows import dict_row
from erp_server.config import DATABASE_URL


@pytest.fixture(autouse=True)
def clean_finance_tables():
    """Truncate all finance tables before each test to ensure isolation."""
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute(
            "TRUNCATE finance.subscriptions, finance.budgets, finance.journal_lines, "
            "finance.journal_entries RESTART IDENTITY CASCADE"
        )
        conn.commit()
    yield
