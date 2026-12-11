import os
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from google.genai import types
from contextlib import AsyncExitStack
from .p_utility import prints
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parent.parent 

def clean_schema(value):
    if isinstance(value, dict):
        ignored = {
            "$schema",
            "title",
            "default",
            "additionalProperties",
        }
        return {key: clean_schema(item) for key, item in value.items() if key not in ignored}
    
    if isinstance(value, list):
        return [clean_schema(item)for item in value]

    return value

class MCPBridge:
    def __init__(self, repo_path, server_path, cache, memory):
        self.repo_path = repo_path
        self.server_path = server_path
        self.cache = cache
        self.memory = memory

        self.tools = []
        self.allowed_tools = set()
        self.stack = None
        self.session = None

    async def __aenter__(self):
        self.stack = AsyncExitStack()
        await self.stack.__aenter__()

        try:
            _env = {**os.environ, "REPO_PATH": str(self.repo_path)}
            
            # params = StdioServerParameters(command=sys.executable, 
            #                             args=[str(self.server_path),], 
            #                             env=_env)

             # mcp client was running as a script, so it could not find the investigator folder
             # thus causing the MCP Client to crash silently
             # launching with -m investigator.mcp_server.server and cwd=PROJECT_ROOT runs the server as part 
             # of the src package, with the project root on sys.path, so its src.* imports resolve.
            params = StdioServerParameters(command=sys.executable, 
                                           args=["-m", "investigator.mcp_server.server"],
                                           cwd=str(PROJECT_ROOT), env=_env)
            r_stream, wr_stream = await self.stack.enter_async_context(stdio_client(params))

            self.session = await self.stack.enter_async_context(ClientSession(read_stream=r_stream, 
                                                                            write_stream=wr_stream))
            await self.session.initialize()
            out = await self.session.list_tools()
            self.tools = out.tools

            self.allowed_tools = {tool.name for tool in self.tools}
            return self
        
        except BaseException:
            await self.stack.aclose()
            self.stack = None
            self.session = None
            raise

    async def __aexit__(self, exc_type, exc_vale, tb):
        if self.stack:
            await self.stack.__aexit__(exc_type, exc_vale, tb)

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

        cache_key = self.cache.create_key(repo_path=self.repo_path, tool_name=tool_name, arguments=args)

        cached = self.cache.get(cache_key)

        if cached is not None:
            prints(f"{tool_name}", color="green", prefix="Cache Hit")
            return cached

        res = await self.session.call_tool(tool_name, args)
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

        if len(out) > 7000:
            out = out[:7000]

        self.cache.set(key=cache_key, value=out, tool_name=tool_name)

        self.memory.add_observation(repo_path=self.repo_path, 
                                    tool_name=tool_name, 
                                    text=out, 
                                    file_path=args.get("path", ""))
        return out

    