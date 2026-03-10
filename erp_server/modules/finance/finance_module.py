from mcp.server.fastmcp import FastMCP
from erp_server.modules.base.module import BaseModule
from erp_server.modules.finance.tools import register_finance_tools


class FinanceModule(BaseModule):
    def register(self, app: FastMCP) -> None:
        register_finance_tools(app)
