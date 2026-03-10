import os
from urllib.parse import urlparse

import psycopg
import pytest


def _get_test_database_url() -> str | None:
    return os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")


def _database_name_from_url(database_url: str) -> str:
    parsed = urlparse(database_url)
    return parsed.path.rsplit("/", 1)[-1].split("?", 1)[0]


def _assert_safe_test_database_url(database_url: str) -> None:
    database_name = _database_name_from_url(database_url)
    if database_name.endswith("_test"):
        return
    raise RuntimeError(
        "Refusing to run tests against a non-test database. "
        "Set TEST_DATABASE_URL or DATABASE_URL to a database ending with '_test'."
    )


def _require_test_database_url() -> str:
    database_url = _get_test_database_url()
    if not database_url:
        pytest.skip(
            "Set TEST_DATABASE_URL or DATABASE_URL to a disposable *_test database "
            "to run integration tests."
        )
    _assert_safe_test_database_url(database_url)
    os.environ.setdefault("DATABASE_URL", database_url)
    return database_url


@pytest.fixture(scope="session")
def database_url() -> str:
    return _require_test_database_url()


@pytest.fixture(scope="session")
def finance_service_module(database_url):
    from erp_server.modules.finance.service import finance_service

    return finance_service


@pytest.fixture
def svc(finance_service_module):
    return finance_service_module.FinanceService()


@pytest.fixture(autouse=True)
def clean_finance_tables(request):
    """Truncate finance tables only when the test is using a disposable test database."""
    if request.node.get_closest_marker("no_db"):
        yield
        return

    database_url = _require_test_database_url()
    with psycopg.connect(database_url) as conn:
        conn.execute(
            "TRUNCATE finance.subscriptions, finance.budgets, finance.journal_lines, "
            "finance.journal_entries RESTART IDENTITY CASCADE"
        )
        conn.commit()
    yield
