import logging
from mcp.server.mcpserver import MCPServer
from config.logging_config import configure_logging
from investigator.mcp_server.tools._common import verify_repo
from investigator.mcp_server.tools.core_git import register_tools as reg_core_git
from investigator.mcp_server.tools.git_history import register_tools as reg_git_history
from investigator.mcp_server.tools.git_inventory import register_tools as reg_git_inventory
from investigator.mcp_server.tools.web_research import register_tools as reg_web_research


logger = logging.getLogger(__name__)
configure_logging()
mcp = MCPServer("Pelorus MCP")

REGISTER_TOOLS = [reg_core_git, reg_git_history, reg_git_inventory, reg_web_research]

for reg in REGISTER_TOOLS:
    reg(mcp)

if __name__ == "__main__":
    print(1)
    try:
        repo_root = verify_repo()
        print(2)
        logger.info("Pelorus MCP server started for %s", repo_root)
        print(3)
        mcp.run(transport="stdio")
        print(4)

    except Exception:
        logger.exception("MCP server startup failed.")
        print(5)
        raise