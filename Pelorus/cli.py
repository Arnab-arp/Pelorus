from investigator.config import check_cfg, _repo, _mcp_server_path
from investigator import PelorusAgent, Memory, ToolCache, MCPBridge
from investigator import printt, prints, inputt
import asyncio

async def main():
    check_cfg()

    cache = ToolCache()
    memory = Memory()
    agent = PelorusAgent(memory=memory)
    bridge = MCPBridge(repo_path=_repo, 
                       server_path=_mcp_server_path, 
                       cache=cache, memory=memory)

    printt("info", f"Hi I am Peolorus: A Git Codebase Inverstigator Agent\n\n"
           f"Repository : {_repo}\n"
           f"Model      : {agent.model}\n"
           "Memory     : ChromaDB\n"
           "Cache      : Redis", 
           markdown_agent=False)

    try:
        async with bridge:
            printt("info",
                    "MCP Server connected successfully."
                    f"Tools      : {", ".join(bridge.allowed_tools)}\n"
                    "Type 'exit' to quit.",
                    markdown_agent=False)
            while True:
                try:
                    query = inputt().strip()
                except (EOFError, KeyboardInterrupt):
                    break

                if query.lower() in {"exit","quit"}:
                    break

                if not query:
                    continue

                try:
                    result = await agent.investigate(query=query, bridge=bridge)
                    printt("agent", result)
                except Exception as exc:
                    prints(f"Investigation Failed - {exc}", prefix="x", color="red")

    except Exception as exc:
        prints(f"Exception - {exc}", color="red", prefix="x")
    finally:
        cache.close()
        prints("Pelorus Stopped", color="green")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        prints("Application interrupted.", color="green")
    except Exception as e:
        prints(f"Sratup error - {e}", color="red", prefix="x")
