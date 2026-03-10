# 个人 ERP 系统 — 完整项目文档

> **定位**：本地个人财务 ERP，以 AI（Claude）为主要操作者。人通过对话驱动 Claude，Claude 调用 MCP tools 操作 PostgreSQL 数据库。底层采用企业级复式记账法。

---

## 目录

1. [项目概览](#1-项目概览)
2. [技术栈与环境](#2-技术栈与环境)
3. [目录结构](#3-目录结构)
4. [架构设计](#4-架构设计)
5. [数据库 Schema](#5-数据库-schema)
6. [科目表（种子数据）](#6-科目表种子数据)
7. [MCP Tools 完整参考](#7-mcp-tools-完整参考)
8. [各层代码说明](#8-各层代码说明)
9. [MCP Server 注册方式](#9-mcp-server-注册方式)
10. [常用命令](#10-常用命令)
11. [测试](#11-测试)
12. [扩展新模块](#12-扩展新模块)
13. [设计约束与原则](#13-设计约束与原则)

---

## 1. 项目概览

| 项目 | 说明 |
|------|------|
| 名称 | personal-erp |
| 版本 | 0.1.0 |
| 语言 | Python 3.12+ |
| 数据库 | PostgreSQL 16（Homebrew，本地运行） |
| MCP 框架 | FastMCP（`mcp` 包） |
| 包管理 | uv |
| 迁移工具 | Alembic |
| 当前模块 | finance（财务） |

**使用方式**：重启 Claude Code 后，直接用中文对话，Claude 自动调用 MCP tools 操作数据。无需手动运行任何命令。

---

## 2. 技术栈与环境

| 组件 | 版本/路径 | 说明 |
|------|-----------|------|
| Python | 3.12（`.venv/`） | uv 管理的虚拟环境 |
| PostgreSQL | 16，`/opt/homebrew/opt/postgresql@16/` | Homebrew 安装，LaunchAgent 自启动 |
| psql | `/opt/homebrew/opt/postgresql@16/bin/psql` | 命令行客户端 |
| uv | `/opt/homebrew/bin/uv` | 包管理器，比 pip 快，生成 lockfile |
| FastMCP | `mcp>=1.0.0` | MCP server 框架，提供 `@app.tool()` 装饰器 |
| psycopg3 | `psycopg[binary]>=3.1` | PostgreSQL 驱动（注意：不是 psycopg2） |
| Alembic | `>=1.13` | 数据库迁移，URL 须用 `postgresql+psycopg://` scheme |

**依赖（pyproject.toml）：**
```toml
[project]
name = "personal-erp"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "mcp>=1.0.0",
    "psycopg[binary]>=3.1",
    "alembic>=1.13",
    "python-dotenv>=1.0",
]

[dependency-groups]
dev = [
    "pytest>=8.0",
    "pytest-asyncio>=0.23",
]
```

无 SQLAlchemy，所有 SQL 显式写在 Repository 层。

---

## 3. 目录结构

```
/Users/chen/Desktop/erp/
├── pyproject.toml               ← 项目元数据与依赖
├── uv.lock                      ← 依赖锁文件（不要手动修改）
├── .env                         ← 环境变量（gitignored）
├── .env.example                 ← 环境变量模板
├── .gitignore
│
├── alembic.ini                  ← Alembic 配置（DB URL 在此）
├── migrations/
│   ├── env.py                   ← Alembic 运行环境（从 .env 读 DB URL）
│   ├── script.py.mako
│   └── versions/
│       └── 0001_finance_initial.py  ← 所有表 DDL + 23条科目种子数据
│
└── erp_server/                  ← 主包
    ├── __init__.py
    ├── main.py                  ← FastMCP 入口 + 动态模块发现
    ├── config.py                ← 读取 DATABASE_URL
    ├── db.py                    ← psycopg3 连接上下文管理器
    │
    ├── modules/
    │   ├── __init__.py
    │   │
    │   ├── base/                ← 基础抽象层
    │   │   ├── __init__.py      ← 导出 BaseModule
    │   │   ├── module.py        ← BaseModule ABC
    │   │   ├── service.py       ← BaseService ABC
    │   │   └── repository.py   ← BaseRepository（提供 _conn()）
    │   │
    │   └── finance/             ← 财务模块（完全自包含）
    │       ├── __init__.py      ← 导出 FinanceModule
    │       ├── finance_module.py← FinanceModule(BaseModule)
    │       ├── tools.py         ← 12 个 MCP tools（薄层）
    │       │
    │       ├── domain/          ← 领域模型
    │       │   ├── __init__.py
    │       │   ├── account.py       ← Account 实体
    │       │   ├── journal_entry.py ← JournalEntry + JournalLine 实体
    │       │   └── value_objects.py ← Money, AccountCode 值对象
    │       │
    │       ├── repository/      ← 数据访问层（纯 SQL，无业务逻辑）
    │       │   ├── __init__.py
    │       │   ├── account_repo.py  ← AccountRepository
    │       │   └── entry_repo.py    ← EntryRepository
    │       │
    │       └── service/         ← 业务逻辑层
    │           ├── __init__.py
    │           └── finance_service.py ← FinanceService（强制复式平衡）
    │
    └── tests/
        ├── __init__.py
        ├── conftest.py              ← 自动清空财务表 fixture
        └── test_finance_service.py  ← 10 个服务层测试
```

---

## 4. 架构设计

### 4.1 分层架构

```
用户（自然语言对话）
        ↓
   Claude Code
        ↓ 调用
   MCP Tools 层（tools.py）        ← 薄层：参数校验 + 调用 service + 格式化输出
        ↓ 调用
   Service 层（finance_service.py） ← 业务逻辑：复式平衡、错误处理、聚合计算
        ↓ 调用
   Repository 层（*_repo.py）       ← 数据访问：SQL CRUD，返回 domain 实体
        ↓ SQL
   PostgreSQL 16（finance schema）
```

每层职责严格分离，禁止跨层调用（如 tools.py 不直接调用 repository）。

### 4.2 动态模块发现（main.py）

`main.py` 启动时自动扫描 `erp_server/modules/` 下所有子包，发现并注册实现了 `BaseModule` 的类：

```python
def discover_modules() -> list[BaseModule]:
    found = []
    for _, name, is_pkg in pkgutil.iter_modules(modules_pkg.__path__):
        if not is_pkg or name == "base":
            continue  # 跳过 base 包和非包
        mod = importlib.import_module(f"erp_server.modules.{name}")
        for _, cls in inspect.getmembers(mod, inspect.isclass):
            if issubclass(cls, BaseModule) and cls is not BaseModule:
                found.append(cls())
    return found
```

**添加新模块无需修改任何已有文件**，只需：
1. 创建 `erp_server/modules/<name>/` 目录
2. `__init__.py` 导出一个继承 `BaseModule` 的类
3. 重启 MCP server → 自动发现

### 4.3 数据库连接

使用 psycopg3 的直连模式（无连接池，MCP server 为单进程单线程）：

```python
# erp_server/db.py
@contextmanager
def get_conn() -> Generator[psycopg.Connection, None, None]:
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        yield conn
```

所有查询结果以 `dict` 返回，便于处理。

---

## 5. 数据库 Schema

数据库名：`erp`，用户：`chen`，Schema：`finance`

### finance.accounts（科目表）

```sql
CREATE TABLE finance.accounts (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code           TEXT NOT NULL UNIQUE,        -- 科目代码，如 "1001", "5001"
    name           TEXT NOT NULL,               -- 中文名称
    name_en        TEXT,                        -- 英文名称
    type           TEXT NOT NULL CHECK (type IN ('asset','liability','equity','income','expense')),
    normal_balance TEXT NOT NULL CHECK (normal_balance IN ('debit','credit')),
    parent_id      UUID REFERENCES finance.accounts(id),  -- 支持科目层级
    is_active      BOOLEAN NOT NULL DEFAULT TRUE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at     TIMESTAMPTZ                  -- 软删除
);
```

### finance.journal_entries（日记账头）

```sql
CREATE TABLE finance.journal_entries (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    date        DATE NOT NULL,
    description TEXT NOT NULL,
    reference   TEXT,                           -- 外部凭证号（收据、发票等）
    status      TEXT NOT NULL DEFAULT 'posted'
                CHECK (status IN ('draft','posted','void')),
    source      TEXT NOT NULL DEFAULT 'manual'
                CHECK (source IN ('manual','ai','import')),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at  TIMESTAMPTZ
);

CREATE INDEX idx_journal_entries_date ON finance.journal_entries(date);
```

### finance.journal_lines（日记账行，复式记账核心）

```sql
CREATE TABLE finance.journal_lines (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    entry_id    UUID NOT NULL REFERENCES finance.journal_entries(id),
    account_id  UUID NOT NULL REFERENCES finance.accounts(id),
    debit       NUMERIC(15,2) NOT NULL DEFAULT 0 CHECK (debit >= 0),
    credit      NUMERIC(15,2) NOT NULL DEFAULT 0 CHECK (credit >= 0),
    description TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT one_side_only CHECK (NOT (debit > 0 AND credit > 0)),  -- 借贷互斥
    CONSTRAINT non_zero      CHECK (debit > 0 OR credit > 0)          -- 不能全零
);

CREATE INDEX idx_journal_lines_entry   ON finance.journal_lines(entry_id);
CREATE INDEX idx_journal_lines_account ON finance.journal_lines(account_id);
```

> **平衡约束**在 service 层强制：每个 entry 的 `SUM(debit) == SUM(credit)`，不平衡则 raise `ImbalancedEntryError`。

### finance.budgets（预算表）

```sql
CREATE TABLE finance.budgets (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    year        INTEGER NOT NULL,
    month       INTEGER NOT NULL CHECK (month BETWEEN 1 AND 12),
    account_id  UUID NOT NULL REFERENCES finance.accounts(id),
    amount      NUMERIC(15,2) NOT NULL CHECK (amount >= 0),
    currency    TEXT NOT NULL DEFAULT 'CNY',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (year, month, account_id)   -- 支持 upsert
);
```

### finance.subscriptions（订阅表）

```sql
CREATE TABLE finance.subscriptions (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name               TEXT NOT NULL,
    amount             NUMERIC(15,2) NOT NULL CHECK (amount > 0),
    currency           TEXT NOT NULL DEFAULT 'CNY',
    billing_cycle      TEXT NOT NULL CHECK (billing_cycle IN ('weekly','monthly','quarterly','yearly')),
    next_billing_date  DATE NOT NULL,
    expense_account_id UUID NOT NULL REFERENCES finance.accounts(id),
    payment_account_id UUID NOT NULL REFERENCES finance.accounts(id),
    status             TEXT NOT NULL DEFAULT 'active'
                       CHECK (status IN ('active','paused','cancelled')),
    notes              TEXT,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at         TIMESTAMPTZ
);
```

---

## 6. 科目表（种子数据）

迁移时自动写入 23 条默认科目：

| 代码 | 中文名 | 英文名 | 类型 | 正常余额方向 |
|------|--------|--------|------|------------|
| **1xxx 资产** | | | | |
| 1001 | 现金 | Cash | asset | 借（debit） |
| 1002 | 银行存款 | Bank Account | asset | 借 |
| 1003 | 投资账户 | Investment Account | asset | 借 |
| 1004 | 应收款 | Accounts Receivable | asset | 借 |
| **2xxx 负债** | | | | |
| 2001 | 信用卡 | Credit Card | liability | 贷（credit） |
| 2002 | 贷款 | Loan | liability | 贷 |
| 2003 | 应付款 | Accounts Payable | liability | 贷 |
| **3xxx 权益** | | | | |
| 3001 | 期初余额 | Opening Balance | equity | 贷 |
| **4xxx 收入** | | | | |
| 4001 | 工资 | Salary | income | 贷 |
| 4002 | 自由职业 | Freelance | income | 贷 |
| 4003 | 投资收益 | Investment Income | income | 贷 |
| 4099 | 其他收入 | Other Income | income | 贷 |
| **5xxx 支出** | | | | |
| 5001 | 餐饮 | Food & Dining | expense | 借 |
| 5002 | 交通 | Transportation | expense | 借 |
| 5003 | 住房 | Housing | expense | 借 |
| 5004 | 水电 | Utilities | expense | 借 |
| 5005 | 购物 | Shopping | expense | 借 |
| 5006 | 娱乐 | Entertainment | expense | 借 |
| 5007 | 订阅 | Subscriptions | expense | 借 |
| 5008 | 医疗 | Healthcare | expense | 借 |
| 5009 | 教育 | Education | expense | 借 |
| 5010 | 旅行 | Travel | expense | 借 |
| 5099 | 其他支出 | Other Expenses | expense | 借 |

---

## 7. MCP Tools 完整参考

### record_expense — 录入支出

```
参数：
  amount          float    金额（必填）
  expense_account str      支出科目代码，如 "5001"（必填）
  payment_account str      付款科目代码，如 "1002"（必填）
  description     str      描述（必填）
  entry_date      str?     日期 YYYY-MM-DD（默认今天）
  reference       str?     凭证号（可选）

示例：record_expense(85.0, "5001", "1002", "午饭")

底层操作：
  借：expense_account  85.00
  贷：payment_account        85.00
```

### record_income — 录入收入

```
参数：
  amount          float    金额（必填）
  income_account  str      收入科目代码，如 "4001"（必填）
  payment_account str      到账科目代码，如 "1002"（必填）
  description     str      描述（必填）
  entry_date      str?     日期（默认今天）
  reference       str?     凭证号（可选）

底层操作：
  借：payment_account  金额
  贷：income_account         金额
```

### list_transactions — 查询流水

```
参数：
  start_date   str?  开始日期 YYYY-MM-DD（可选）
  end_date     str?  结束日期（可选）
  account_code str?  按科目代码过滤（可选）
  limit        int   最大返回条数（默认 20）
```

### get_monthly_summary — 月度收支汇总

```
参数：
  year   int  年份
  month  int  月份（1-12）

返回：总收入、总支出、净结余 + 各科目明细
```

### get_trial_balance — 试算表

```
参数：
  as_of_date  str?  截止日期（默认：所有数据）

返回：所有有交易的科目的借方合计、贷方合计、净额
```

### get_account_balance — 单科目余额

```
参数：
  account_code  str  科目代码，如 "1002"
```

### list_accounts — 查看科目表

```
参数：（无）
返回：按类型分组的所有科目列表（录入时参考用）
```

### set_budget — 设置预算

```
参数：
  year          int    年份
  month         int    月份
  account_code  str    科目代码
  amount        float  预算金额

支持 upsert（重复设置会覆盖）
```

### get_budget_status — 预算执行情况

```
参数：
  year   int  年份
  month  int  月份

状态标签：
  [正常]  < 80% 已用
  [预警]  80-99% 已用
  [超支]  >= 100% 已用
```

### add_subscription — 添加订阅

```
参数：
  name                str    订阅名称（必填）
  amount              float  金额（必填）
  billing_cycle       str    周期：weekly/monthly/quarterly/yearly（必填）
  next_billing_date   str    下次扣费日 YYYY-MM-DD（必填）
  expense_account     str    支出科目代码（必填）
  payment_account     str    付款科目代码（必填）
  currency            str    货币（默认 CNY）
  notes               str?   备注（可选）
```

### list_subscriptions — 查看订阅

```
参数：
  status  str?  过滤状态：active/paused/cancelled（默认：全部）

距到期 ≤ 7 天时显示 [即将到期] 提醒
```

### update_subscription_status — 更新订阅状态

```
参数：
  subscription_id  str  订阅 UUID
  status           str  新状态：active/paused/cancelled
```

---

## 8. 各层代码说明

### 8.1 config.py

从 `.env` 读取 `DATABASE_URL`，全局唯一配置入口。

### 8.2 db.py

```python
@contextmanager
def get_conn() -> Generator[psycopg.Connection, None, None]:
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        yield conn
```

- 使用 `dict_row`，查询结果为字典
- 无连接池（MCP server 是单进程，够用）
- 连接自动提交：psycopg3 默认开启事务，退出 `with` 时 commit

### 8.3 domain/ — 领域模型

| 文件 | 类 | 说明 |
|------|-----|------|
| `value_objects.py` | `Money` | 不可变值对象，持有 `Decimal` 金额 + 货币 |
| `value_objects.py` | `AccountCode` | 不可变值对象，验证非空科目代码 |
| `account.py` | `Account` | 科目实体，含 type/normal_balance/parent_id |
| `journal_entry.py` | `JournalEntry` | 日记账头，含 lines: list[JournalLine] |
| `journal_entry.py` | `JournalLine` | 日记账行，含 debit/credit（含 join 结果字段） |

### 8.4 repository/ — 数据访问层

**AccountRepository（account_repo.py）**

| 方法 | 返回 | 说明 |
|------|------|------|
| `get_by_code(code)` | `Optional[Account]` | 按科目代码查询 |
| `get_by_id(id)` | `Optional[Account]` | 按 UUID 查询 |
| `list_all(active_only=True)` | `list[Account]` | 列出所有科目 |
| `get_balance(account_id)` | `Decimal` | 计算净余额（debit - credit 之和） |

**EntryRepository（entry_repo.py）**

| 方法 | 返回 | 说明 |
|------|------|------|
| `create_entry_with_lines(...)` | `JournalEntry` | 事务内创建日记账头 + 所有行 |
| `get_by_id(entry_id)` | `Optional[JournalEntry]` | 含 lines 的完整 entry |
| `list_entries(...)` | `list[JournalEntry]` | 按日期/科目过滤，含 lines |
| `upsert_budget(...)` | `None` | INSERT ... ON CONFLICT DO UPDATE |
| `get_budget_vs_actual(year, month)` | `list[dict]` | 预算 vs 实际对比 |
| `get_monthly_summary(year, month)` | `list[dict]` | 月度收支（仅 income/expense） |
| `get_trial_balance(as_of_date)` | `list[dict]` | 所有科目的借贷汇总 |
| `create_subscription(data)` | `dict` | 创建订阅记录 |
| `list_subscriptions(status)` | `list[dict]` | 含科目名称的 JOIN 查询 |
| `update_subscription_status(...)` | `None` | 更新订阅状态 |

### 8.5 service/finance_service.py — 业务逻辑层

**自定义异常：**
- `AccountNotFoundError`：科目代码不存在时抛出
- `ImbalancedEntryError`：借贷不平衡时抛出

**核心验证逻辑：**
```python
def _validate_balance(self, lines: list[dict]) -> None:
    total_debit  = sum(Decimal(str(l["debit"]))  for l in lines)
    total_credit = sum(Decimal(str(l["credit"])) for l in lines)
    if total_debit != total_credit:
        raise ImbalancedEntryError(...)
```

**record_expense 的复式分录：**
```
借：expense_account   amount
贷：payment_account         amount
```

**record_income 的复式分录：**
```
借：payment_account   amount
贷：income_account          amount
```

**预算状态计算：**
```python
pct = actual / budget * 100
status = "over"     if pct >= 100 else
         "warning"  if pct >= 80  else
         "on_track"
```

---

## 9. MCP Server 注册方式

MCP server 已通过 `claude mcp add` 注册，配置存储在 `~/.claude.json`：

```json
{
  "projects": {
    "/Users/chen/Desktop/erp": {
      "mcpServers": {
        "personal-erp": {
          "type": "stdio",
          "command": "/Users/chen/Desktop/erp/.venv/bin/python3",
          "args": ["-m", "erp_server.main"],
          "env": {
            "DATABASE_URL": "postgresql://chen@localhost/erp"
          }
        }
      }
    }
  }
}
```

**重要**：仅在 `/Users/chen/Desktop/erp` 目录下打开的 Claude Code 会话中可用。

**MCP server 传输协议**：stdio（本地进程，非 HTTP）

---

## 10. 常用命令

```bash
# 激活虚拟环境（可选，uv run 会自动处理）
source .venv/bin/activate

# 运行测试
uv run pytest tests/ -v

# 数据库迁移
uv run alembic upgrade head

# 回滚一个版本
uv run alembic downgrade -1

# 查看迁移历史
uv run alembic history

# 手动启动 MCP server（调试用，Claude Code 会自动启动）
uv run python -m erp_server.main

# 连接数据库
/opt/homebrew/opt/postgresql@16/bin/psql -U chen -d erp

# 在数据库中查看科目
psql -U chen -d erp -c "SELECT code, name, type FROM finance.accounts ORDER BY code;"

# 查看日记账
psql -U chen -d erp -c "SELECT date, description FROM finance.journal_entries ORDER BY date DESC LIMIT 10;"

# 重新安装依赖
uv sync

# 添加新依赖
uv add <package_name>
```

---

## 11. 测试

### 测试配置（conftest.py）

每个测试执行前自动清空所有事务性表（保留科目种子数据）：

```python
@pytest.fixture(autouse=True)
def clean_finance_tables():
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute(
            "TRUNCATE finance.subscriptions, finance.budgets, "
            "finance.journal_lines, finance.journal_entries "
            "RESTART IDENTITY CASCADE"
        )
        conn.commit()
    yield
```

### 测试用例（test_finance_service.py）

| 测试 | 验证内容 |
|------|---------|
| `test_list_accounts_returns_seed_data` | 23 条种子科目存在 |
| `test_record_expense_creates_balanced_entry` | 支出录入后借贷相等 |
| `test_record_income_creates_balanced_entry` | 收入录入后借贷相等 |
| `test_record_expense_invalid_account_raises` | 无效科目抛出 AccountNotFoundError |
| `test_get_account_balance_after_expense` | 录入后科目余额正确 |
| `test_get_monthly_summary` | 月度收支汇总计算正确 |
| `test_set_and_get_budget` | 预算设置和查询 |
| `test_budget_over_status` | 超支时 status 为 "over" |
| `test_trial_balance_is_balanced` | 试算表借贷总额相等 |
| `test_add_and_list_subscription` | 订阅 CRUD |

运行：`uv run pytest tests/ -v`（当前全部 10 个测试通过）

---

## 12. 扩展新模块

以添加 `health`（健康管理）模块为例：

### 步骤一：创建模块目录

```
erp_server/modules/health/
├── __init__.py           ← 必须导出 HealthModule
├── health_module.py      ← class HealthModule(BaseModule)
├── tools.py              ← MCP tools
├── domain/
├── repository/
└── service/
```

### 步骤二：__init__.py

```python
from erp_server.modules.health.health_module import HealthModule
__all__ = ["HealthModule"]
```

### 步骤三：health_module.py

```python
from mcp.server.fastmcp import FastMCP
from erp_server.modules.base.module import BaseModule
from erp_server.modules.health.tools import register_health_tools

class HealthModule(BaseModule):
    def register(self, app: FastMCP) -> None:
        register_health_tools(app)
```

### 步骤四：新建 Alembic 迁移

```bash
uv run alembic revision -m "health_initial"
# 编辑生成的文件，添加 health schema 和表
uv run alembic upgrade head
```

### 步骤五：重启 Claude Code

`main.py` 自动发现新模块，tools 自动注册。**无需修改任何已有文件。**

---

## 13. 设计约束与原则

| 约束 | 说明 |
|------|------|
| **复式平衡永不妥协** | service 层每次写入前验证 `SUM(debit) == SUM(credit)`，不平衡则 raise，数据库不存储不平衡数据 |
| **NUMERIC(15,2)** | 所有金额字段使用定点数，不使用 FLOAT（避免浮点精度问题） |
| **软删除** | 所有实体用 `deleted_at` 标记删除，不物理删除任何财务记录，保证审计完整性 |
| **Audit 字段** | 每张表必须有 `created_at` / `updated_at` |
| **模块边界** | finance 目录之外不含财务逻辑；跨模块只通过 service 接口通信，不直接访问其他模块的 repository |
| **无 ORM** | 所有 SQL 显式写在 repository 层，可读性优先 |
| **psycopg3** | 使用 psycopg（v3），不是 psycopg2；Alembic URL 须用 `postgresql+psycopg://` scheme |
| **AI 作为主操作者** | tools 的参数设计面向 Claude，使用高层抽象（如 `record_expense`），而非暴露底层 journal entry 概念 |
