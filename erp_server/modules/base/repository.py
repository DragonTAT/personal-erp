from abc import ABC
from erp_server.db import get_conn


class BaseRepository(ABC):
    """Base class providing database access to all repositories."""

    def _conn(self):
        return get_conn()
