from src.config import check_cfg, _repo, _mcp_server_path
from src import PelorusAgent, Memory, ToolCache, MCPBridge
from src import printt, prints
import asyncio

async def main():
    check_cfg()

    cache = ToolCache()
    memory = Memory()
    agent = PelorusAgent(memory=memory)
    bridge = MCPBridge(repo_path=_repo, 
                       server_path=_mcp_server_path, 
                       cache=cache, memory=memory)

    printt("", f"Hi I am Peolorus: A Git Codebase Inverstigator Agent\n\n"
           f"Repository : {_repo}\n"
           f"Model      : {agent.model}\n"
           "Memory     : ChromaDB\n"
           "Cache      : Redis", 
           markdown_agent=False)

    try:
        ...
    finally:
        cache.close()
        prints("")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        prints("Application interrupted.", color="red", prefix="x")
    except Exception as e:
        prints(f"Sratup error - {e}", color="red", prefix="x")
