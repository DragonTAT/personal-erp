from datetime import date
from decimal import Decimal

import pytest

def test_list_accounts_returns_seed_data(svc):
    accounts = svc.list_accounts()
    codes = {a.code for a in accounts}
    assert "1001" in codes
    assert "5001" in codes
    assert len(accounts) == 23


def test_record_expense_creates_balanced_entry(svc):
    entry = svc.record_expense(
        amount=Decimal("100.00"),
        expense_account_code="5001",
        payment_account_code="1002",
        entry_date=date(2026, 3, 1),
        description="Test expense",
    )
    assert entry is not None
    total_debit = sum(l.debit for l in entry.lines)
    total_credit = sum(l.credit for l in entry.lines)
    assert total_debit == total_credit == Decimal("100.00")


def test_record_income_creates_balanced_entry(svc):
    entry = svc.record_income(
        amount=Decimal("5000.00"),
        income_account_code="4001",
        payment_account_code="1002",
        entry_date=date(2026, 3, 1),
        description="March salary",
    )
    total_debit = sum(l.debit for l in entry.lines)
    total_credit = sum(l.credit for l in entry.lines)
    assert total_debit == total_credit == Decimal("5000.00")


def test_record_expense_invalid_account_raises(svc, finance_service_module):
    with pytest.raises(finance_service_module.AccountNotFoundError):
        svc.record_expense(
            amount=Decimal("50"),
            expense_account_code="9999",
            payment_account_code="1002",
            entry_date=date.today(),
            description="Should fail",
        )


def test_get_account_balance_after_expense(svc):
    svc.record_expense(
        amount=Decimal("200.00"),
        expense_account_code="5001",
        payment_account_code="1002",
        entry_date=date(2026, 3, 1),
        description="Lunch",
    )
    result = svc.get_account_balance("5001")
    assert result["balance"] == Decimal("200.00")


def test_get_monthly_summary(svc):
    svc.record_income(
        amount=Decimal("10000"),
        income_account_code="4001",
        payment_account_code="1002",
        entry_date=date(2026, 3, 15),
        description="Salary",
    )
    svc.record_expense(
        amount=Decimal("500"),
        expense_account_code="5001",
        payment_account_code="1002",
        entry_date=date(2026, 3, 15),
        description="Food",
    )
    summary = svc.get_monthly_summary(2026, 3)
    assert summary["total_income"] == Decimal("10000")
    assert summary["total_expense"] == Decimal("500")
    assert summary["net"] == Decimal("9500")


def test_set_and_get_budget(svc):
    svc.set_budget(2026, 3, "5001", Decimal("1000"))
    rows = svc.get_budget_vs_actual(2026, 3)
    assert len(rows) == 1
    assert rows[0]["code"] == "5001"
    assert Decimal(str(rows[0]["budget"])) == Decimal("1000")
    assert rows[0]["status"] == "on_track"


def test_budget_over_status(svc):
    svc.set_budget(2026, 3, "5001", Decimal("50"))
    svc.record_expense(
        amount=Decimal("100"),
        expense_account_code="5001",
        payment_account_code="1002",
        entry_date=date(2026, 3, 1),
        description="Over budget",
    )
    rows = svc.get_budget_vs_actual(2026, 3)
    assert rows[0]["status"] == "over"


def test_budget_actual_is_scoped_to_requested_month(svc):
    svc.record_expense(
        amount=Decimal("300"),
        expense_account_code="5001",
        payment_account_code="1002",
        entry_date=date(2026, 2, 28),
        description="February food",
    )
    svc.record_expense(
        amount=Decimal("100"),
        expense_account_code="5001",
        payment_account_code="1002",
        entry_date=date(2026, 3, 1),
        description="March food",
    )
    svc.set_budget(2026, 3, "5001", Decimal("200"))

    rows = svc.get_budget_vs_actual(2026, 3)

    assert Decimal(str(rows[0]["actual"])) == Decimal("100")
    assert rows[0]["status"] == "on_track"


def test_trial_balance_is_balanced(svc):
    svc.record_expense(
        amount=Decimal("300"),
        expense_account_code="5002",
        payment_account_code="1001",
        entry_date=date(2026, 3, 1),
        description="Transport",
    )
    rows = svc.get_trial_balance()
    total_debit = sum(Decimal(str(r["total_debit"])) for r in rows)
    total_credit = sum(Decimal(str(r["total_credit"])) for r in rows)
    assert total_debit == total_credit


def test_add_and_list_subscription(svc):
    svc.add_subscription(
        name="Netflix",
        amount=Decimal("68"),
        billing_cycle="monthly",
        next_billing_date=date(2026, 4, 1),
        expense_account_code="5007",
        payment_account_code="2001",
    )
    subs = svc.list_subscriptions()
    assert len(subs) == 1
    assert subs[0]["name"] == "Netflix"
