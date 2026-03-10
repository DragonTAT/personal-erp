from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from mcp.server.fastmcp import FastMCP

from erp_server.modules.finance.service.finance_service import (
    FinanceService,
    AccountNotFoundError,
    ImbalancedEntryError,
    SubscriptionNotFoundError,
)

_svc = FinanceService()


def _today() -> date:
    return datetime.now().date()


def _fmt_entry(entry) -> str:
    lines_str = "\n".join(
        f"  {'借' if l.debit > 0 else '贷'} {l.account_code} {l.account_name}: "
        f"{'¥' + str(l.debit) if l.debit > 0 else '¥' + str(l.credit)}"
        + (f"  ({l.description})" if l.description else "")
        for l in entry.lines
    )
    return f"[{entry.date}] {entry.description}\n{lines_str}"


def register_finance_tools(app: FastMCP) -> None:

    @app.tool()
    def record_expense(
        amount: float,
        expense_account: str,
        payment_account: str,
        description: str,
        entry_date: Optional[str] = None,
        reference: Optional[str] = None,
    ) -> str:
        """录入一笔支出。expense_account 为支出科目代码（如 5001），payment_account 为付款科目代码（如 1002）。"""
        try:
            d = date.fromisoformat(entry_date) if entry_date else _today()
            entry = _svc.record_expense(
                amount=Decimal(str(amount)),
                expense_account_code=expense_account,
                payment_account_code=payment_account,
                entry_date=d,
                description=description,
                reference=reference,
            )
            return f"支出已记录:\n{_fmt_entry(entry)}"
        except AccountNotFoundError as e:
            return f"错误: {e}"
        except ImbalancedEntryError as e:
            return f"错误（不平衡）: {e}"

    @app.tool()
    def record_income(
        amount: float,
        income_account: str,
        payment_account: str,
        description: str,
        entry_date: Optional[str] = None,
        reference: Optional[str] = None,
    ) -> str:
        """录入一笔收入。income_account 为收入科目代码（如 4001），payment_account 为到账科目代码（如 1002）。"""
        try:
            d = date.fromisoformat(entry_date) if entry_date else _today()
            entry = _svc.record_income(
                amount=Decimal(str(amount)),
                income_account_code=income_account,
                payment_account_code=payment_account,
                entry_date=d,
                description=description,
                reference=reference,
            )
            return f"收入已记录:\n{_fmt_entry(entry)}"
        except AccountNotFoundError as e:
            return f"错误: {e}"

    @app.tool()
    def list_transactions(
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        account_code: Optional[str] = None,
        limit: int = 20,
    ) -> str:
        """查询日记账流水。支持按日期范围和科目过滤。"""
        entries = _svc.list_transactions(
            start_date=date.fromisoformat(start_date) if start_date else None,
            end_date=date.fromisoformat(end_date) if end_date else None,
            account_code=account_code,
            limit=limit,
        )
        if not entries:
            return "无记录"
        return "\n\n".join(_fmt_entry(e) for e in entries)

    @app.tool()
    def get_monthly_summary(year: int, month: int) -> str:
        """获取指定月份的收支汇总（分类明细 + 净利润）。"""
        s = _svc.get_monthly_summary(year, month)
        lines = [f"=== {year}年{month}月 收支汇总 ==="]
        lines.append(f"总收入: ¥{s['total_income']:.2f}")
        lines.append(f"总支出: ¥{s['total_expense']:.2f}")
        lines.append(f"净结余: ¥{s['net']:.2f}")
        if s["income"]:
            lines.append("\n【收入明细】")
            for r in s["income"]:
                net = Decimal(str(r["total_credit"])) - Decimal(str(r["total_debit"]))
                lines.append(f"  {r['code']} {r['name']}: ¥{net:.2f}")
        if s["expense"]:
            lines.append("\n【支出明细】")
            for r in s["expense"]:
                net = Decimal(str(r["total_debit"])) - Decimal(str(r["total_credit"]))
                lines.append(f"  {r['code']} {r['name']}: ¥{net:.2f}")
        return "\n".join(lines)

    @app.tool()
    def get_trial_balance(as_of_date: Optional[str] = None) -> str:
        """获取试算表（所有科目的借贷余额）。"""
        rows = _svc.get_trial_balance(
            date.fromisoformat(as_of_date) if as_of_date else None
        )
        if not rows:
            return "无数据"
        header = f"{'科目代码':<8} {'科目名称':<16} {'借方合计':>12} {'贷方合计':>12} {'净额':>12}"
        lines = ["=== 试算表 ===", header, "-" * 64]
        total_dr = Decimal("0")
        total_cr = Decimal("0")
        for r in rows:
            dr = Decimal(str(r["total_debit"]))
            cr = Decimal(str(r["total_credit"]))
            net = Decimal(str(r["net"]))
            total_dr += dr
            total_cr += cr
            lines.append(
                f"{r['code']:<8} {r['name']:<16} {dr:>12.2f} {cr:>12.2f} {net:>12.2f}"
            )
        lines.append("-" * 64)
        lines.append(
            f"{'合计':<24} {total_dr:>12.2f} {total_cr:>12.2f} {total_dr - total_cr:>12.2f}"
        )
        return "\n".join(lines)

    @app.tool()
    def get_account_balance(account_code: str) -> str:
        """查询单个科目的余额。"""
        try:
            r = _svc.get_account_balance(account_code)
            return (
                f"{r['code']} {r['name']} ({r['type']})\n"
                f"余额: ¥{r['balance']:.2f} ({r['normal_balance']}方)"
            )
        except AccountNotFoundError as e:
            return f"错误: {e}"

    @app.tool()
    def list_accounts() -> str:
        """列出所有可用科目（录入前参考）。"""
        accounts = _svc.list_accounts()
        if not accounts:
            return "无科目"
        type_order = {"asset": 0, "liability": 1, "equity": 2, "income": 3, "expense": 4}
        type_names = {"asset": "资产", "liability": "负债", "equity": "权益", "income": "收入", "expense": "支出"}
        accounts.sort(key=lambda a: (type_order.get(a.type, 9), a.code))
        lines = ["=== 科目表 ==="]
        cur_type = None
        for a in accounts:
            if a.type != cur_type:
                cur_type = a.type
                lines.append(f"\n【{type_names.get(a.type, a.type)}】")
            lines.append(f"  {a.code}  {a.name}" + (f" / {a.name_en}" if a.name_en else ""))
        return "\n".join(lines)

    @app.tool()
    def set_budget(year: int, month: int, account_code: str, amount: float) -> str:
        """设置或更新某科目的月度预算（upsert）。"""
        try:
            _svc.set_budget(year, month, account_code, Decimal(str(amount)))
            return f"预算已设置: {year}年{month}月 {account_code} = ¥{amount:.2f}"
        except AccountNotFoundError as e:
            return f"错误: {e}"

    @app.tool()
    def get_budget_status(year: int, month: int) -> str:
        """查看预算执行情况（over/warning/on_track）。"""
        rows = _svc.get_budget_vs_actual(year, month)
        if not rows:
            return f"{year}年{month}月 无预算数据"
        lines = [f"=== {year}年{month}月 预算执行 ==="]
        for r in rows:
            status_tag = {"over": "[超支]", "warning": "[预警]", "on_track": "[正常]"}
            tag = status_tag.get(r["status"], r["status"])
            lines.append(
                f"{r['code']} {r['name']}: "
                f"预算¥{Decimal(str(r['budget'])):.2f} / 实际¥{Decimal(str(r['actual'])):.2f} "
                f"({r['pct_used']:.1f}%) {tag}"
            )
        return "\n".join(lines)

    @app.tool()
    def add_subscription(
        name: str,
        amount: float,
        billing_cycle: str,
        next_billing_date: str,
        expense_account: str,
        payment_account: str,
        currency: str = "CNY",
        notes: Optional[str] = None,
    ) -> str:
        """添加订阅服务。billing_cycle: weekly/monthly/quarterly/yearly。"""
        try:
            sub = _svc.add_subscription(
                name=name,
                amount=Decimal(str(amount)),
                billing_cycle=billing_cycle,
                next_billing_date=date.fromisoformat(next_billing_date),
                expense_account_code=expense_account,
                payment_account_code=payment_account,
                currency=currency,
                notes=notes,
            )
            return f"订阅已添加: {name} ({billing_cycle}) ¥{amount} id={sub['id']}"
        except AccountNotFoundError as e:
            return f"错误: {e}"

    @app.tool()
    def list_subscriptions(status: Optional[str] = None) -> str:
        """列出订阅服务（status: active/paused/cancelled，不填则全部）。"""
        subs = _svc.list_subscriptions(status)
        if not subs:
            return "无订阅"
        today = _today()
        lines = ["=== 订阅列表 ==="]
        for s in subs:
            next_date = s["next_billing_date"]
            days_left = (next_date - today).days if isinstance(next_date, date) else "?"
            alert = " [即将到期]" if isinstance(days_left, int) and days_left <= 7 else ""
            lines.append(
                f"{s['name']} | ¥{s['amount']} {s['currency']} {s['billing_cycle']} | "
                f"下次: {next_date}{alert} | {s['status']}"
            )
        return "\n".join(lines)

    @app.tool()
    def update_subscription_status(subscription_id: str, status: str) -> str:
        """更新订阅状态（active/paused/cancelled）。"""
        try:
            _svc.update_subscription_status(subscription_id, status)
            return f"订阅 {subscription_id} 状态已更新为: {status}"
        except SubscriptionNotFoundError as e:
            return f"错误: {e}"
