from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from erp_server.modules.base.service import BaseService
from erp_server.modules.finance.domain.account import Account
from erp_server.modules.finance.domain.journal_entry import JournalEntry
from erp_server.modules.finance.repository.account_repo import AccountRepository
from erp_server.modules.finance.repository.entry_repo import EntryRepository


class ImbalancedEntryError(Exception):
    pass


class AccountNotFoundError(Exception):
    pass


class SubscriptionNotFoundError(Exception):
    pass


class FinanceService(BaseService):
    def __init__(self):
        self._accounts = AccountRepository()
        self._entries = EntryRepository()

    # ── Account helpers ───────────────────────────────────────────────────

    def _require_account(self, code: str) -> Account:
        account = self._accounts.get_by_code(code)
        if not account:
            raise AccountNotFoundError(f"Account '{code}' not found")
        return account

    def list_accounts(self) -> list[Account]:
        return self._accounts.list_all()

    def get_account_balance(self, account_code: str) -> dict:
        account = self._require_account(account_code)
        net = self._accounts.get_balance(account.id)
        # Normal balance direction determines sign meaning
        if account.normal_balance == "debit":
            balance = net  # positive = debit side
        else:
            balance = -net  # positive = credit side
        return {
            "code": account.code,
            "name": account.name,
            "type": account.type,
            "normal_balance": account.normal_balance,
            "balance": balance,
        }

    # ── Journal entry writing ─────────────────────────────────────────────

    def _validate_balance(self, lines: list[dict]) -> None:
        total_debit = sum(Decimal(str(l["debit"])) for l in lines)
        total_credit = sum(Decimal(str(l["credit"])) for l in lines)
        if total_debit != total_credit:
            raise ImbalancedEntryError(
                f"Entry imbalanced: debit={total_debit}, credit={total_credit}"
            )

    def record_expense(
        self,
        amount: Decimal,
        expense_account_code: str,
        payment_account_code: str,
        entry_date: date,
        description: str,
        reference: Optional[str] = None,
    ) -> JournalEntry:
        expense_acct = self._require_account(expense_account_code)
        payment_acct = self._require_account(payment_account_code)
        amount = Decimal(str(amount))
        lines = [
            {"account_id": expense_acct.id, "debit": amount, "credit": Decimal("0")},
            {"account_id": payment_acct.id, "debit": Decimal("0"), "credit": amount},
        ]
        self._validate_balance(lines)
        return self._entries.create_entry_with_lines(
            entry_date=entry_date,
            description=description,
            lines=lines,
            reference=reference,
            source="ai",
        )

    def record_income(
        self,
        amount: Decimal,
        income_account_code: str,
        payment_account_code: str,
        entry_date: date,
        description: str,
        reference: Optional[str] = None,
    ) -> JournalEntry:
        income_acct = self._require_account(income_account_code)
        payment_acct = self._require_account(payment_account_code)
        amount = Decimal(str(amount))
        lines = [
            {"account_id": payment_acct.id, "debit": amount, "credit": Decimal("0")},
            {"account_id": income_acct.id, "debit": Decimal("0"), "credit": amount},
        ]
        self._validate_balance(lines)
        return self._entries.create_entry_with_lines(
            entry_date=entry_date,
            description=description,
            lines=lines,
            reference=reference,
            source="ai",
        )

    # ── Queries ───────────────────────────────────────────────────────────

    def list_transactions(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        account_code: Optional[str] = None,
        limit: int = 50,
    ) -> list[JournalEntry]:
        return self._entries.list_entries(start_date, end_date, account_code, limit)

    def get_trial_balance(self, as_of_date: Optional[date] = None) -> list[dict]:
        return self._entries.get_trial_balance(as_of_date)

    def get_monthly_summary(self, year: int, month: int) -> dict:
        rows = self._entries.get_monthly_summary(year, month)
        income_rows = [r for r in rows if r["type"] == "income"]
        expense_rows = [r for r in rows if r["type"] == "expense"]

        total_income = sum(
            Decimal(str(r["total_credit"])) - Decimal(str(r["total_debit"]))
            for r in income_rows
        )
        total_expense = sum(
            Decimal(str(r["total_debit"])) - Decimal(str(r["total_credit"]))
            for r in expense_rows
        )
        return {
            "year": year,
            "month": month,
            "total_income": total_income,
            "total_expense": total_expense,
            "net": total_income - total_expense,
            "income": income_rows,
            "expense": expense_rows,
        }

    # ── Budget ────────────────────────────────────────────────────────────

    def set_budget(
        self,
        year: int,
        month: int,
        account_code: str,
        amount: Decimal,
        currency: str = "CNY",
    ) -> None:
        account = self._require_account(account_code)
        self._entries.upsert_budget(year, month, account.id, Decimal(str(amount)), currency)

    def get_budget_vs_actual(self, year: int, month: int) -> list[dict]:
        rows = self._entries.get_budget_vs_actual(year, month)
        result = []
        for r in rows:
            budget = Decimal(str(r["budget"]))
            actual = Decimal(str(r["actual"]))
            pct = (actual / budget * 100) if budget else Decimal("0")
            if pct >= 100:
                status = "over"
            elif pct >= 80:
                status = "warning"
            else:
                status = "on_track"
            result.append({**r, "pct_used": float(pct), "status": status})
        return result

    # ── Subscriptions ─────────────────────────────────────────────────────

    def add_subscription(
        self,
        name: str,
        amount: Decimal,
        billing_cycle: str,
        next_billing_date: date,
        expense_account_code: str,
        payment_account_code: str,
        currency: str = "CNY",
        notes: Optional[str] = None,
    ) -> dict:
        expense_acct = self._require_account(expense_account_code)
        payment_acct = self._require_account(payment_account_code)
        return self._entries.create_subscription(
            {
                "name": name,
                "amount": Decimal(str(amount)),
                "currency": currency,
                "billing_cycle": billing_cycle,
                "next_billing_date": next_billing_date,
                "expense_account_id": expense_acct.id,
                "payment_account_id": payment_acct.id,
                "notes": notes,
            }
        )

    def list_subscriptions(self, status: Optional[str] = None) -> list[dict]:
        return self._entries.list_subscriptions(status)

    def update_subscription_status(self, subscription_id: str, status: str) -> None:
        was_updated = self._entries.update_subscription_status(
            UUID(subscription_id),
            status,
        )
        if not was_updated:
            raise SubscriptionNotFoundError(
                f"Subscription '{subscription_id}' not found"
            )
