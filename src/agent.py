from google import genai
from google.genai import types
import asyncio
import json
from .prompts import SYSTEM_PROMPT
from .rs_utility import prints
from .config import _key, _model, _max_tool_round, _max_tool_calls


class PelorusAgent:
    def __init__(self, memory):
        self.client = genai.Client(api_key=_key)
        self.model = _model
        self.memory = memory

    def get_memory_context(self, repo_path, query):
        observs = self.memory.search(repo_path=repo_path, 
                                     query=query, 
                                     limit=3)
        if not observs:
            return "No previous observations available."

        context = []
        for item in observs:
            context.append(f"Tool: {item['tool']}\nFile: {item['file']}\nObservations: {item['content']}")

        return "\n\n".join(context[:2500])

    async def investigate(self, query, bridge):
        repo_path = bridge.repo_path
        mem_context = self.get_memory_context(repo_path, query)

        user_message = f"""
Repository:
{repo_path}

Investigation request:
{query}

Relevant previous observations:
{mem_context}

Investigate the repository using available MCP tools.

Remember:
- Previous observations are not proof.
- Verify relevant claims using current repository evidence.
- Do not inspect unrelated files.
"""
        history = [
            types.Content(role="user",
                          parts=[
                              types.Part.from_text(text=user_message)
                          ])
        ]
        agent_tools = bridge.get_agent_tools()
        total_tool_calls = 0

        for rnd_num in range(_max_tool_round + 1):
            tools_enabled = (rnd_num<_max_tool_round and total_tool_calls < _max_tool_calls)

            config_args = {
                "system_instruction": SYSTEM_PROMPT,
                "max_output_tokens": 1800,
            }

            if tools_enabled:
                config_args["tools"] = agent_tools
            
            config = types.GenerateContentConfig(**config_args)

            response = await asyncio.to_thread(self.client.models.generate_content,
                                               model=self.model,
                                               contents=history,
                                               config=config)

            if not response.candidates:
                return "Pelorus returned no usable response."

            candidate_content = response.candidates[0].content

            func_calls = (response.function_calls or [])

            if not func_calls:
                return response.text or ("No final text was returned by Pelorus.")

            history.append(candidate_content)
            func_response_parts = []

            for func_call in func_calls:
                tool_name = func_call.name
                args = dict(func_call.args or {})

                if total_tool_calls >= _max_tool_calls:
                    tool_res = "Tool-call budget reached.\nSummarize the available evidence."

                else:
                    prints(f"{tool_name}", prefix="MCP Tool", color='yellow')
                    prints(json.dumps(args, ensure_ascii=True), prefix="Tool-Res", color="yellow")

                    try:
                        tool_res = await bridge.call_tool(tool_name, args)
                    except Exception as exc:
                        tool_res = f"Tool execution error: {str(exc)[:500]}"

                    total_tool_calls += 1
                    prints(f"{len(tool_res)} characters", color="yellow", prefix="Result")

                func_response_parts.append(types.Part.from_function_response(name=tool_name,
                                                                             response={"result": tool_res}))

                history.append(types.Content(role="tool", parts=func_response_parts))

                return "Investigation stopped because the execution limit was reached. Available evidence has been preserved."

 
                
