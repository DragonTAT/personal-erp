from datetime import date
from decimal import Decimal
from typing import Optional
from uuid import UUID, uuid4

from erp_server.modules.base.repository import BaseRepository
from erp_server.modules.finance.domain.journal_entry import JournalEntry, JournalLine


def _row_to_line(row: dict) -> JournalLine:
    return JournalLine(
        id=row["id"],
        entry_id=row["entry_id"],
        account_id=row["account_id"],
        debit=Decimal(str(row["debit"])),
        credit=Decimal(str(row["credit"])),
        description=row.get("description"),
        created_at=row.get("created_at"),
        account_code=row.get("account_code"),
        account_name=row.get("account_name"),
    )


def _row_to_entry(row: dict) -> JournalEntry:
    return JournalEntry(
        id=row["id"],
        date=row["date"],
        description=row["description"],
        status=row["status"],
        source=row["source"],
        reference=row.get("reference"),
        created_at=row.get("created_at"),
        updated_at=row.get("updated_at"),
        deleted_at=row.get("deleted_at"),
    )


class EntryRepository(BaseRepository):

    def create_entry_with_lines(
        self,
        entry_date: date,
        description: str,
        lines: list[dict],  # [{"account_id": UUID, "debit": Decimal, "credit": Decimal, "description": str|None}]
        reference: Optional[str] = None,
        source: str = "ai",
    ) -> JournalEntry:
        entry_id = uuid4()
        with self._conn() as conn:
            with conn.transaction():
                conn.execute(
                    """
                    INSERT INTO finance.journal_entries (id, date, description, reference, status, source)
                    VALUES (%s, %s, %s, %s, 'posted', %s)
                    """,
                    (str(entry_id), entry_date, description, reference, source),
                )
                for line in lines:
                    conn.execute(
                        """
                        INSERT INTO finance.journal_lines
                            (id, entry_id, account_id, debit, credit, description)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        (
                            str(uuid4()),
                            str(entry_id),
                            str(line["account_id"]),
                            line["debit"],
                            line["credit"],
                            line.get("description"),
                        ),
                    )
        return self.get_by_id(entry_id)

    def get_by_id(self, entry_id: UUID) -> Optional[JournalEntry]:
        with self._conn() as conn:
            entry_row = conn.execute(
                "SELECT * FROM finance.journal_entries WHERE id = %s AND deleted_at IS NULL",
                (str(entry_id),),
            ).fetchone()
            if not entry_row:
                return None
            line_rows = conn.execute(
                """
                SELECT jl.*, a.code AS account_code, a.name AS account_name
                FROM finance.journal_lines jl
                JOIN finance.accounts a ON a.id = jl.account_id
                WHERE jl.entry_id = %s
                ORDER BY jl.created_at
                """,
                (str(entry_id),),
            ).fetchall()
        entry = _row_to_entry(entry_row)
        entry.lines = [_row_to_line(r) for r in line_rows]
        return entry

    def list_entries(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        account_code: Optional[str] = None,
        limit: int = 50,
    ) -> list[JournalEntry]:
        with self._conn() as conn:
            conditions = ["je.deleted_at IS NULL", "je.status = 'posted'"]
            params: list = []

            if start_date:
                conditions.append("je.date >= %s")
                params.append(start_date)
            if end_date:
                conditions.append("je.date <= %s")
                params.append(end_date)
            if account_code:
                conditions.append(
                    "EXISTS (SELECT 1 FROM finance.journal_lines jl2 "
                    "JOIN finance.accounts a2 ON a2.id = jl2.account_id "
                    "WHERE jl2.entry_id = je.id AND a2.code = %s)"
                )
                params.append(account_code)

            where = " AND ".join(conditions)
            params.append(limit)
            entry_rows = conn.execute(
                f"SELECT * FROM finance.journal_entries je WHERE {where} ORDER BY je.date DESC, je.created_at DESC LIMIT %s",
                params,
            ).fetchall()

            entries = []
            for er in entry_rows:
                line_rows = conn.execute(
                    """
                    SELECT jl.*, a.code AS account_code, a.name AS account_name
                    FROM finance.journal_lines jl
                    JOIN finance.accounts a ON a.id = jl.account_id
                    WHERE jl.entry_id = %s
                    ORDER BY jl.created_at
                    """,
                    (str(er["id"]),),
                ).fetchall()
                e = _row_to_entry(er)
                e.lines = [_row_to_line(r) for r in line_rows]
                entries.append(e)
        return entries

    def upsert_budget(
        self,
        year: int,
        month: int,
        account_id: UUID,
        amount: Decimal,
        currency: str = "CNY",
    ) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO finance.budgets (id, year, month, account_id, amount, currency)
                VALUES (gen_random_uuid(), %s, %s, %s, %s, %s)
                ON CONFLICT (year, month, account_id)
                DO UPDATE SET amount = EXCLUDED.amount, updated_at = NOW()
                """,
                (year, month, str(account_id), amount, currency),
            )

    def get_budget_vs_actual(self, year: int, month: int) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT
                    a.code,
                    a.name,
                    a.type,
                    b.amount AS budget,
                    COALESCE(
                        SUM(
                            CASE
                                WHEN je.id IS NULL THEN 0
                                WHEN a.normal_balance = 'debit' THEN jl.debit - jl.credit
                                ELSE jl.credit - jl.debit
                            END
                        ),
                        0
                    ) AS actual
                FROM finance.budgets b
                JOIN finance.accounts a ON a.id = b.account_id
                LEFT JOIN finance.journal_lines jl ON jl.account_id = a.id
                LEFT JOIN finance.journal_entries je ON je.id = jl.entry_id
                    AND je.status = 'posted'
                    AND je.deleted_at IS NULL
                    AND EXTRACT(YEAR FROM je.date) = %s
                    AND EXTRACT(MONTH FROM je.date) = %s
                WHERE b.year = %s AND b.month = %s
                GROUP BY a.code, a.name, a.type, b.amount
                ORDER BY a.code
                """,
                (year, month, year, month),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_monthly_summary(self, year: int, month: int) -> dict:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT
                    a.code,
                    a.name,
                    a.type,
                    a.normal_balance,
                    COALESCE(SUM(jl.debit), 0) AS total_debit,
                    COALESCE(SUM(jl.credit), 0) AS total_credit
                FROM finance.accounts a
                JOIN finance.journal_lines jl ON jl.account_id = a.id
                JOIN finance.journal_entries je ON je.id = jl.entry_id
                WHERE je.status = 'posted'
                  AND je.deleted_at IS NULL
                  AND EXTRACT(YEAR FROM je.date) = %s
                  AND EXTRACT(MONTH FROM je.date) = %s
                  AND a.type IN ('income', 'expense')
                GROUP BY a.code, a.name, a.type, a.normal_balance
                ORDER BY a.type, a.code
                """,
                (year, month),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_trial_balance(self, as_of_date=None) -> list[dict]:
        with self._conn() as conn:
            date_filter = "AND je.date <= %s" if as_of_date else ""
            params = [as_of_date] if as_of_date else []
            rows = conn.execute(
                f"""
                SELECT
                    a.code,
                    a.name,
                    a.type,
                    a.normal_balance,
                    COALESCE(SUM(jl.debit), 0)  AS total_debit,
                    COALESCE(SUM(jl.credit), 0) AS total_credit,
                    COALESCE(SUM(jl.debit), 0) - COALESCE(SUM(jl.credit), 0) AS net
                FROM finance.accounts a
                JOIN finance.journal_lines jl ON jl.account_id = a.id
                JOIN finance.journal_entries je ON je.id = jl.entry_id
                WHERE je.status = 'posted'
                  AND je.deleted_at IS NULL
                  {date_filter}
                GROUP BY a.code, a.name, a.type, a.normal_balance
                ORDER BY a.code
                """,
                params,
            ).fetchall()
        return [dict(r) for r in rows]

    def create_subscription(self, data: dict) -> dict:
        sub_id = uuid4()
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO finance.subscriptions
                    (id, name, amount, currency, billing_cycle, next_billing_date,
                     expense_account_id, payment_account_id, status, notes)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(sub_id),
                    data["name"],
                    data["amount"],
                    data.get("currency", "CNY"),
                    data["billing_cycle"],
                    data["next_billing_date"],
                    str(data["expense_account_id"]),
                    str(data["payment_account_id"]),
                    data.get("status", "active"),
                    data.get("notes"),
                ),
            )
        return {"id": str(sub_id), **data}

    def list_subscriptions(self, status: Optional[str] = None) -> list[dict]:
        with self._conn() as conn:
            sql = """
                SELECT s.*, ea.code AS expense_code, ea.name AS expense_name,
                       pa.code AS payment_code, pa.name AS payment_name
                FROM finance.subscriptions s
                JOIN finance.accounts ea ON ea.id = s.expense_account_id
                JOIN finance.accounts pa ON pa.id = s.payment_account_id
                WHERE s.deleted_at IS NULL
            """
            params = []
            if status:
                sql += " AND s.status = %s"
                params.append(status)
            sql += " ORDER BY s.next_billing_date"
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def update_subscription_status(self, sub_id: UUID, status: str) -> bool:
        with self._conn() as conn:
            cursor = conn.execute(
                "UPDATE finance.subscriptions SET status = %s, updated_at = NOW() WHERE id = %s",
                (status, str(sub_id)),
            )
        return cursor.rowcount > 0
