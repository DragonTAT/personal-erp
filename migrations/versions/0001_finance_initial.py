"""finance initial schema + seed accounts

Revision ID: 0001
Revises:
Create Date: 2026-03-09

"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create schema
    op.execute("CREATE SCHEMA IF NOT EXISTS finance")

    # accounts
    op.execute("""
        CREATE TABLE finance.accounts (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            code        TEXT NOT NULL UNIQUE,
            name        TEXT NOT NULL,
            name_en     TEXT,
            type        TEXT NOT NULL CHECK (type IN ('asset','liability','equity','income','expense')),
            normal_balance TEXT NOT NULL CHECK (normal_balance IN ('debit','credit')),
            parent_id   UUID REFERENCES finance.accounts(id),
            is_active   BOOLEAN NOT NULL DEFAULT TRUE,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            deleted_at  TIMESTAMPTZ
        )
    """)

    # journal_entries
    op.execute("""
        CREATE TABLE finance.journal_entries (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            date        DATE NOT NULL,
            description TEXT NOT NULL,
            reference   TEXT,
            status      TEXT NOT NULL DEFAULT 'posted'
                        CHECK (status IN ('draft','posted','void')),
            source      TEXT NOT NULL DEFAULT 'manual'
                        CHECK (source IN ('manual','ai','import')),
            created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            deleted_at  TIMESTAMPTZ
        )
    """)

    # journal_lines
    op.execute("""
        CREATE TABLE finance.journal_lines (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            entry_id    UUID NOT NULL REFERENCES finance.journal_entries(id),
            account_id  UUID NOT NULL REFERENCES finance.accounts(id),
            debit       NUMERIC(15,2) NOT NULL DEFAULT 0 CHECK (debit >= 0),
            credit      NUMERIC(15,2) NOT NULL DEFAULT 0 CHECK (credit >= 0),
            description TEXT,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT one_side_only CHECK (NOT (debit > 0 AND credit > 0)),
            CONSTRAINT non_zero CHECK (debit > 0 OR credit > 0)
        )
    """)
    op.execute("CREATE INDEX idx_journal_lines_entry   ON finance.journal_lines(entry_id)")
    op.execute("CREATE INDEX idx_journal_lines_account ON finance.journal_lines(account_id)")
    op.execute("CREATE INDEX idx_journal_entries_date  ON finance.journal_entries(date)")

    # budgets
    op.execute("""
        CREATE TABLE finance.budgets (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            year        INTEGER NOT NULL,
            month       INTEGER NOT NULL CHECK (month BETWEEN 1 AND 12),
            account_id  UUID NOT NULL REFERENCES finance.accounts(id),
            amount      NUMERIC(15,2) NOT NULL CHECK (amount >= 0),
            currency    TEXT NOT NULL DEFAULT 'CNY',
            created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE (year, month, account_id)
        )
    """)

    # subscriptions
    op.execute("""
        CREATE TABLE finance.subscriptions (
            id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            name              TEXT NOT NULL,
            amount            NUMERIC(15,2) NOT NULL CHECK (amount > 0),
            currency          TEXT NOT NULL DEFAULT 'CNY',
            billing_cycle     TEXT NOT NULL CHECK (billing_cycle IN ('weekly','monthly','quarterly','yearly')),
            next_billing_date DATE NOT NULL,
            expense_account_id UUID NOT NULL REFERENCES finance.accounts(id),
            payment_account_id UUID NOT NULL REFERENCES finance.accounts(id),
            status            TEXT NOT NULL DEFAULT 'active'
                              CHECK (status IN ('active','paused','cancelled')),
            notes             TEXT,
            created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            deleted_at        TIMESTAMPTZ
        )
    """)

    # ── Seed: default chart of accounts ──────────────────────────────────
    op.execute("""
        INSERT INTO finance.accounts (code, name, name_en, type, normal_balance) VALUES
        -- Assets
        ('1001', '现金',       'Cash',                  'asset',     'debit'),
        ('1002', '银行存款',   'Bank Account',          'asset',     'debit'),
        ('1003', '投资账户',   'Investment Account',    'asset',     'debit'),
        ('1004', '应收款',     'Accounts Receivable',   'asset',     'debit'),
        -- Liabilities
        ('2001', '信用卡',     'Credit Card',           'liability', 'credit'),
        ('2002', '贷款',       'Loan',                  'liability', 'credit'),
        ('2003', '应付款',     'Accounts Payable',      'liability', 'credit'),
        -- Equity
        ('3001', '期初余额',   'Opening Balance',       'equity',    'credit'),
        -- Income
        ('4001', '工资',       'Salary',                'income',    'credit'),
        ('4002', '自由职业',   'Freelance',             'income',    'credit'),
        ('4003', '投资收益',   'Investment Income',     'income',    'credit'),
        ('4099', '其他收入',   'Other Income',          'income',    'credit'),
        -- Expense
        ('5001', '餐饮',       'Food & Dining',         'expense',   'debit'),
        ('5002', '交通',       'Transportation',        'expense',   'debit'),
        ('5003', '住房',       'Housing',               'expense',   'debit'),
        ('5004', '水电',       'Utilities',             'expense',   'debit'),
        ('5005', '购物',       'Shopping',              'expense',   'debit'),
        ('5006', '娱乐',       'Entertainment',         'expense',   'debit'),
        ('5007', '订阅',       'Subscriptions',         'expense',   'debit'),
        ('5008', '医疗',       'Healthcare',            'expense',   'debit'),
        ('5009', '教育',       'Education',             'expense',   'debit'),
        ('5010', '旅行',       'Travel',                'expense',   'debit'),
        ('5099', '其他支出',   'Other Expenses',        'expense',   'debit')
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS finance.subscriptions CASCADE")
    op.execute("DROP TABLE IF EXISTS finance.budgets CASCADE")
    op.execute("DROP TABLE IF EXISTS finance.journal_lines CASCADE")
    op.execute("DROP TABLE IF EXISTS finance.journal_entries CASCADE")
    op.execute("DROP TABLE IF EXISTS finance.accounts CASCADE")
    op.execute("DROP SCHEMA IF EXISTS finance CASCADE")
