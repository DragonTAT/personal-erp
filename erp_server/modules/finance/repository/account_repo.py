from decimal import Decimal
from typing import Optional
from uuid import UUID

from erp_server.modules.base.repository import BaseRepository
from erp_server.modules.finance.domain.account import Account


def _row_to_account(row: dict) -> Account:
    return Account(
        id=row["id"],
        code=row["code"],
        name=row["name"],
        name_en=row.get("name_en"),
        type=row["type"],
        normal_balance=row["normal_balance"],
        parent_id=row.get("parent_id"),
        is_active=row["is_active"],
        created_at=row.get("created_at"),
        updated_at=row.get("updated_at"),
        deleted_at=row.get("deleted_at"),
    )


class AccountRepository(BaseRepository):

    def get_by_code(self, code: str) -> Optional[Account]:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM finance.accounts WHERE code = %s AND deleted_at IS NULL",
                (code,),
            ).fetchone()
        return _row_to_account(row) if row else None

    def get_by_id(self, account_id: UUID) -> Optional[Account]:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM finance.accounts WHERE id = %s AND deleted_at IS NULL",
                (str(account_id),),
            ).fetchone()
        return _row_to_account(row) if row else None

    def list_all(self, active_only: bool = True) -> list[Account]:
        with self._conn() as conn:
            sql = "SELECT * FROM finance.accounts WHERE deleted_at IS NULL"
            if active_only:
                sql += " AND is_active = TRUE"
            sql += " ORDER BY code"
            rows = conn.execute(sql).fetchall()
        return [_row_to_account(r) for r in rows]

    def get_balance(self, account_id: UUID) -> Decimal:
        """Returns net balance: SUM(debit) - SUM(credit) across all posted lines."""
        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT
                    COALESCE(SUM(jl.debit), 0) - COALESCE(SUM(jl.credit), 0) AS net
                FROM finance.journal_lines jl
                JOIN finance.journal_entries je ON je.id = jl.entry_id
                WHERE jl.account_id = %s
                  AND je.status = 'posted'
                  AND je.deleted_at IS NULL
                """,
                (str(account_id),),
            ).fetchone()
        return Decimal(str(row["net"])) if row else Decimal("0")
