import os
from pathlib import Path

import pytest

from tests.conftest import _assert_safe_test_database_url

os.environ.setdefault("DATABASE_URL", "postgresql://user@localhost/erp_test")

from erp_server.http_config import get_http_server_kwargs
from erp_server.modules.finance.service.finance_service import (
    FinanceService,
    SubscriptionNotFoundError,
)


pytestmark = pytest.mark.no_db


def test_safe_test_database_guard_rejects_non_test_database():
    with pytest.raises(RuntimeError):
        _assert_safe_test_database_url("postgresql://user@localhost/erp")


def test_safe_test_database_guard_allows_test_database():
    _assert_safe_test_database_url("postgresql://user@localhost/erp_test")


def test_http_server_kwargs_omit_ssl_when_certs_are_missing(tmp_path: Path):
    kwargs = get_http_server_kwargs(base_dir=tmp_path)

    assert kwargs == {"host": "127.0.0.1", "port": 8765}


def test_http_server_kwargs_include_ssl_when_certs_exist(tmp_path: Path):
    certs_dir = tmp_path / "certs"
    certs_dir.mkdir()
    key_file = certs_dir / "127.0.0.1+1-key.pem"
    cert_file = certs_dir / "127.0.0.1+1.pem"
    key_file.write_text("key")
    cert_file.write_text("cert")

    kwargs = get_http_server_kwargs(base_dir=tmp_path)

    assert kwargs == {
        "host": "127.0.0.1",
        "port": 8765,
        "ssl_keyfile": str(key_file),
        "ssl_certfile": str(cert_file),
    }


def test_update_subscription_status_raises_for_missing_subscription():
    class MissingSubscriptionRepo:
        def update_subscription_status(self, sub_id, status) -> bool:
            return False

    svc = FinanceService()
    svc._entries = MissingSubscriptionRepo()

    with pytest.raises(SubscriptionNotFoundError):
        svc.update_subscription_status(
            "00000000-0000-0000-0000-000000000001",
            "paused",
        )
