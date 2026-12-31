import argparse
import asyncio
import logging
from pathlib import Path
from config.agent_config import MCP_SERVER_PATH, validate_config
from config.logging_config import configure_logging
from investigator import PelorusAgent, Memory, ToolCache, MCPBridge, inputt, printt, prints

logger = logging.getLogger(__name__)

def parse_args():
    parser = argparse.ArgumentParser(description="Pelorus Git Codebase Investigator")
    parser.add_argument("--repo", type=str, help="Path to the local Git repository.")
    return parser.parse_args()


async def main():

    configure_logging()
    validate_config()

    args = parse_args()
    repo_input = args.repo

    if not repo_input:
        repo_input = input( "Enter local Git repository path: ").strip()

    repo_path = Path(repo_input).expanduser().resolve()

    if not repo_path.is_dir():
        raise FileNotFoundError(f"Repository directory does not exist: {repo_path}")

    cache = ToolCache()

    try:
        memory = Memory()
        agent = PelorusAgent(memory=memory)

        bridge = MCPBridge(repo_path=repo_path,
                           server_path=MCP_SERVER_PATH,
                           cache=cache,
                           memory=memory)

        printt(
            "info",(
                "Pelorus: Git Codebase Investigator\n\n"
                f"Repository : {repo_path}\n"
                f"Model      : {agent.model}\n"
                "Memory     : ChromaDB\n"
                "Cache      : Redis"
                ),
            markdown_agent=False,
        )

        async with bridge:
            tool_names = ", ".join(sorted(bridge.allowed_tools))

            printt(
                "info",
                (
                    "MCP Server connected successfully.\n\n"
                    f"Tools: {tool_names}\n\n"
                    "Type 'exit' to quit."
                ),
                markdown_agent=False,
            )

            while True:
                try:
                    query = inputt().strip()
                except (EOFError, KeyboardInterrupt):
                    break

                if query.lower() in {"exit", "quit"}:
                    break

                if not query:
                    continue

                try:
                    result = await agent.investigate(query=query,
                                                     bridge=bridge,
                                                     conversation_hist=[])

                    printt("agent", result)

                except Exception:
                    logger.exception("CLI investigation failed.")

                    prints("Investigation failed. Check the Pelorus log.", prefix="x", color="red")

    finally:
        cache.close()
        prints("Pelorus Stopped", color="green")


if __name__ == "__main__":

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        prints("Application interrupted.", color="green")
    except Exception:
        logger.exception("CLI startup failed.")
        prints("Startup failed. Check the Pelorus log.", prefix="x", color="red")


