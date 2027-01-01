import os
import sys
import logging
import json
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from google.genai import types
from contextlib import AsyncExitStack
from config.agent_config import MAX_TOOL_OUTPUT_CHARS, MCP_SERVER_PATH
# from investigator.p_utility import prints
from pathlib import Path

logger = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parent.parent 

def clean_schema(value):
    if isinstance(value, dict):
        ignored = {
            "$schema",
            "title",
            "default",
            "additionalProperties"}
        return {key: clean_schema(item) for key, item in value.items() if key not in ignored}
    
    if isinstance(value, list):
        return [clean_schema(item)for item in value]

    return value

class MCPBridge:
    def __init__(self, repo_path, server_path=None, cache=None, memory=None):
        self.repo_path = Path(repo_path).expanduser().resolve()
        self.server_path = Path(server_path or MCP_SERVER_PATH).resolve()
        self.cache = cache
        self.memory = memory

        self.tools = []
        self.allowed_tools = set()
        self.stack = None
        self.session = None

    async def __aenter__(self):
        if not self.repo_path.is_dir():
            raise FileNotFoundError(f"Repository does not exist: {self.repo_path}")
        
        if not self.server_path.is_file():
            raise FileNotFoundError(f"MCP server not found: {self.server_path}")
        
        self.stack = AsyncExitStack()
        await self.stack.__aenter__()

        try:
            server_env = os.environ.copy()
            server_env["PELORUS_REPO_PATH"] = str(self.repo_path) #each MCP process receives only its active repository path.
            existing_python_path = server_env.get("PYTHONPATH", "")
            server_env["PYTHONPATH"] = str(PROJECT_ROOT) + os.pathsep + existing_python_path
            
            # params = StdioServerParameters(command=sys.executable, 
            #                             args=[str(self.server_path),], 
            #                             env=_env)

             # mcp client was running as a script, so it could not find the investigator folder
             # thus causing the MCP Client to crash silently
             # launching with -m investigator.mcp_server.server and cwd=PROJECT_ROOT runs the server as part 
             # of the src package, with the project root on sys.path, so its src.* imports resolve.
            params = StdioServerParameters(command=sys.executable, 
                                           args=["-m", "investigator.mcp_server.server"],
                                           cwd=str(PROJECT_ROOT), env=server_env)
            r_stream, wr_stream = await self.stack.enter_async_context(stdio_client(params, errlog=sys.stderr))

            self.session = await self.stack.enter_async_context(ClientSession(read_stream=r_stream, 
                                                                            write_stream=wr_stream))
            await self.session.initialize()
            out = await self.session.list_tools()
            self.tools = out.tools

            self.allowed_tools = {tool.name for tool in self.tools}
            
            logger.info("MCP connected: repository=%s tools=%s", self.repo_path, len(self.allowed_tools))            
            return self
        
        except BaseException:
            logger.exception("MCP initialization failed.")
            await self.stack.aclose()
            self.stack = None
            self.session = None
            raise

    async def __aexit__(self, exc_type, exc_value, tb):
        if self.stack:
            await self.stack.__aexit__(exc_type, exc_value, tb)
            self.stack = None
            self.session = None
            logger.info("MCP connection closed for %s", self.repo_path)

    def get_agent_tools(self):
        declarations = []
        for tool in self.tools:
            schema = clean_schema(tool.input_schema)
            declarations.append(types.FunctionDeclaration(name=tool.name,
                                                          description=tool.description or "",
                                                          parameters_json_schema=schema))
        return [types.Tool(function_declarations=declarations)]

    async def call_tool(self, tool_name, args):
        if tool_name not in self.allowed_tools:
            return "Error: Unauthorized MCP tool."

        args = args or {}

        if self.cache:
            cache_key = self.cache.create_key(repo_path=self.repo_path, tool_name=tool_name, arguments=args)
            cached = self.cache.get(cache_key)

            if cached is not None:
                logger.info("MCP cache hit: %s",tool_name)
                # prints(f"{tool_name}", color="green", prefix="Cache Hit")
                return cached
        logger.info("MCP tool call: %s | repository=%s | args=%s", 
                    tool_name, 
                    self.repo_path, 
                    json.dumps(args, default=str)[:1000])
        try:
            res = await self.session.call_tool(tool_name, args)
        except Exception:
            logger.exception("MCP tool call failed: %s", tool_name)
            raise
        
        is_err = getattr(res, "isError", False) or getattr(res, "is_error", False)

        contents = []
        for item in res.content or []:
            if hasattr(item, "text"):
                contents.append(item.text)

        out = "\n".join(contents)

        if is_err:
            out = "Error: "+out

        if not out and getattr(res, "structuredContent", None):
            out = str(res.structuredContent)

        if not out:
            out = "Tool returned no textual result."

        out = out[:MAX_TOOL_OUTPUT_CHARS]

        if self.cache and not is_err:
            self.cache.set(key=cache_key, value=out, tool_name=tool_name)

        if self.memory:
            file_path = args.get("path") or args.get("file_path") or ""
            source_key = json.dumps(args, sort_keys=True, separators=(",", ":"), default=str)
            self.memory.add_observation(repo_path=self.repo_path, 
                                        tool_name=tool_name, 
                                        text=out, 
                                        file_path=file_path,
                                        source_key=source_key)

        logger.info("MCP tool completed: %s | output_chars=%s", tool_name, len(out))
        
        return out

    