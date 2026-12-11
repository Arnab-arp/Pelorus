from google import genai
from google.genai import types
import asyncio
import json
from .prompts import SYSTEM_PROMPT
from .p_utility import prints
from .config import _key, _model, _max_tool_round, _max_tool_calls, _effort, _max_token_output


class PelorusAgent:
    def __init__(self, memory):
        self.client = genai.Client(api_key=_key)
        self.model = _model
        self.memory = memory
        self.max_token = _max_token_output
        self.effort = _effort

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

    @staticmethod
    def _convert_tools(agent_tools):
        """
        Convert GenerateContent tool declarations
        into Interactions API function declarations.
        """
        interactions_tools = []
        for tool in agent_tools:
            declarations = getattr(tool, "function_declarations", None) or []

            for d in declarations:
                parameters = getattr(d, "parameters_json_schema", None)
                if parameters is None:
                    parameters = getattr(d, "parameters", None)
                if parameters is None:
                    parameters = {
                        "type": "object",
                        "properties": {}
                    }
                interactions_tools.append({
                    "type": "function",
                    "name": d.name,
                    "description": d.description or "",
                    "parameters": parameters
                })
        return interactions_tools

    async def _create_interaction(self, in_data, tools, previous_interaction_id=None):
        request_args = {
            "model": self.model,
            "input": in_data,
            "system_instruction": SYSTEM_PROMPT,
            "generation_config": {
                "thinking_level": self.effort,
                "max_output_tokens": self.max_token
            },
            "tools": tools
        }
        if previous_interaction_id:
            request_args["previous_interaction_id"] = previous_interaction_id

        return await asyncio.to_thread(self.client.interactions.create, **request_args)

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
        agent_tools = bridge.get_agent_tools()
        interact_tools = self._convert_tools(agent_tools)
        
        total_tool_calls = 0
        enabled_tools = _max_tool_round>0 and _max_tool_calls>0 and bool(interact_tools)

        interaction = await self._create_interaction(in_data=user_message,
                                                     tools=interact_tools if enabled_tools else [])
        
        for rnd_num in range(_max_tool_round + 1):
            func_calls = [step for step in (interaction.steps or []) 
                          if step.type == "function_call"]
            if not func_calls:
                return interaction.output_text or "No final text was returned by Pelorus."

            if rnd_num >= _max_tool_round:
                return "Investigation stopped because the execution limit was reached. Available evidence has been preserved."
        
            func_results = []
            for call in func_calls:
                tool_name = call.name
                args = dict(call.arguments or {})
                if total_tool_calls >= _max_tool_calls:
                    tool_res = "Tool-call budget reached. Summarize the evidence already collected without calling more tools."
                else:
                    prints(f"{tool_name}", prefix="MCP Tool", color='yellow')
                    prints(json.dumps(args, ensure_ascii=True), prefix="Tool-Res", color="yellow")
 
                    try:
                        tool_res = await bridge.call_tool(tool_name, args)
                    except Exception as exc:
                        tool_res = f"Tool execution error: {str(exc)[:500]}"

                    total_tool_calls += 1
                    prints(f"{len(tool_res)} characters: {tool_res[:200]}", color="yellow", prefix="Result")

                func_results.append({
                    "type": "function_result",
                    "name": tool_name,
                    "call_id": call.id,
                    "result": [
                        {
                            "type": "text",
                            "text": json.dumps(
                                {"result": tool_res},
                                ensure_ascii=False
                            )
                        }
                    ]
                })

            enabled_tools = (rnd_num + 1 < _max_tool_round
                             and total_tool_calls < _max_tool_calls
                             and bool(interact_tools))

            interaction = await self._create_interaction(in_data=func_results,
                                                         tools= interact_tools if enabled_tools else [],
                                                         previous_interaction_id=interaction.id)
            
        return "Investigation stopped because the execution limit was reached. Available evidence has been preserved."




