import json
import asyncio
import logging
from google import genai
from google.genai import types
from config.agent_config import (API_KEY, MODEL, THINKING_LEVEL,
                                 MAX_TOKEN_OUTPUT, MAX_TOOL_ROUNDS,
                                 MAX_TOOL_CALLS, MAX_TOOL_OUTPUT_CHARS,
                                 SYSTEM_PROMPT, HTTP_TIMEOUT_MS, MAX_INSIGHTS) 

logger = logging.getLogger(__name__)


class PelorusAgent:
    def __init__(self, memory):
        self.client = genai.Client(api_key=API_KEY, http_options=types.HttpOptions(timeout=HTTP_TIMEOUT_MS))
        self.model = MODEL
        self.memory = memory
        self.max_token = MAX_TOKEN_OUTPUT
        self.effort = THINKING_LEVEL

    @staticmethod
    def format_conversation_hist(history):
        """
        Converts SQLite messages to a compact text conversation
        """
        if not history:
            return "No previous chat messages."

        formatted = []
        for message in history[-20:]:
            role = str(message.get("role", "user")).upper()
            content = str(message.get("content", ""))
            formatted.append(f"{role}:\n{content[:4000]}")

        return "\n\n".join(formatted)
    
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

    @staticmethod
    def _memory_tool():
        return {
            "type": "function",
            "name": "save_insight",
            "description": (
                "Save a verified, durable finding about the current "
                "repository into long-term project memory. "
                "Only use this after inspecting relevant source code "
                "or Git evidence. Do not save guesses, generic programming "
                "knowledge, temporary task information, secrets, or "
                "credentials. Save concise architectural findings, "
                "important dependencies, data flows, and confirmed "
                "implementation details."),
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {
                        "type": "string",
                        "description": "A short, stable finding title."
                    },
                    "text": {
                        "type": "string",
                        "description": (
                            "The verified finding, preferably 1-3 sentences.")
                    },
                    "file_path": {
                        "type": "string",
                        "description": (
                            "Relevant repository-relative source file path.")
                    },
                },

                "required": ["title", "text"],
            }
        }
    
    def get_memory_context(self, repo_path, query):
        if not self.memory:
            return "Repository memory is unavailable."
        insights = self.memory.search_insights(repo_path=repo_path, 
                                                 query=query, limit=3)
        observations = self.memory.search_observations(repo_path=repo_path, 
                                                       query=query, limit=3)

        context = []
        if insights:
            context.append("PREVIOUS PROJECT INSIGHTS:")
            for item in insights:
                context.append(
                    f"Finding: {item['title']}\n"
                    f"File: {item['file']}\n"
                    f"Details: {item['content']}"
                )
        if observations:
            context.append("\nPREVIOUS TOOL OBSERVATIONS:")
            for item in observations:
                context.append(
                    f"Tool: {item['tool']}\n"
                    f"File: {item['file']}\n"
                    f"Evidence: {item['content']}"
                )

        if not context:
            return "No relevant project memory found."

        return "\n\n".join(context)[:4000]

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

        try:
            return await asyncio.to_thread(self.client.interactions.create, **request_args)
        except Exception:
            logger.exception("Gemini interaction failed.")
            raise

        
    async def investigate(self, query, bridge, conversation_hist=None, init_investigation=None):
        repo_path = bridge.repo_path
        mem_context = self.get_memory_context(repo_path, query)
        conversation_hist = conversation_hist or []
        history_text = self.format_conversation_hist(conversation_hist)

        if init_investigation:
            task_instruction = """
- This is the first investigation of the selected repository.
- Inspect the repository using the tools that are genuinely necessary.
- Understand its structure, technologies, main entry points, architecture, and important implementation details.
- Then provide an initial repository report.
"""
        else:
            task_instruction = """
- Answer the user's current message in the context of the conversation.
- Decide whether repository inspection, Git history, or web research is necessary. If it is not necessary, answer directly.
- If the user asks for a code fix, inspect the relevant source files before proposing a repository-specific solution.
"""

        user_message = f"""
# **ACTIVE REPOSITORY:**
{repo_path}

# **MEMORY INSTRUCTIONS:**
- You have access to a local function called save_insight.
- Use it to preserve useful, verified knowledge about this repository.
- Prefer important architecture, dependencies, data flow, and
  implementation details that may be useful in future conversations.
- Only save findings supported by repository tools used during
  the current investigation.
- Use a meaningful and stable title so an existing insight can
  be updated instead of duplicated.
- Include the repository-relative file path when applicable.
- Do not save temporary information, speculation, generic programming
  explanations, credentials, or secrets.
- Do not save every tool result. Save only meaningful findings.
- Normally save a small number of important findings before
  producing the final response.

# **PREVIOUS CONVERSATION:**
{history_text}

# **RELEVANT PREVIOUS REPOSITORY OBSERVATIONS:**
{mem_context}

# **CURRENT USER MESSAGE:**
{query}

# **TASK:**
{task_instruction}

# **Remember:**
- Previous observations are not proof.
- Verify important repository claims against current evidence.
- Do not inspect unrelated files.
- Do not invent file paths or line numbers.
"""
        agent_tools = bridge.get_agent_tools()
        interact_tools = self._convert_tools(agent_tools)

        if self.memory:
            interact_tools.append(self._memory_tool())
        
        total_tool_calls = 0
        saved_insights = 0
        enabled_tools = bool(interact_tools)

        interaction = await self._create_interaction(in_data=user_message,
                                                     tools=interact_tools if enabled_tools else [])
        
        for rnd_num in range(MAX_TOOL_ROUNDS + 1):
            steps = getattr(interaction, "steps", []) or []
            func_calls = [step for step in steps if getattr(step, "type", None) == "function_call"]

            # The modelel has provided answers without furthur tool calls
            if not func_calls:
                final_text = getattr(interaction, "output_text", None) 
                return final_text or "Pelorus did not return a final text response."

            if rnd_num >= MAX_TOOL_ROUNDS:
                return "Pelorus reached the maximum tool-round limit. Please narrow the request or ask a more specific follow-up question."
        
            func_results = []
            for call in func_calls:
                tool_name = call.name
                args = dict(call.arguments or {})
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {}
                if not isinstance(args, dict):
                    args = {}

                if total_tool_calls >= MAX_TOOL_CALLS:
                    tool_res = "Tool-call limit reached. Summarize the evidence already collected without requesting additional tools."
                
                else:
                    logger.info("Agent requested tool: %s", tool_name)

                    try:
                        if tool_name == "save_insight":
                            if not self.memory:
                                tool_res = "Memory is unavailable."

                            elif saved_insights >= MAX_INSIGHTS:
                                tool_res = "Maximum insight limit reached."

                            else:
                                title = str(args.get("title", "")).strip()
                                text = str(args.get("text", "")).strip()
                                file_path = str(args.get("file_path", "")).strip()
                                
                                if not title or not text:
                                    tool_res = "Both title and text are required."
                        
                                else:
                                    mem_id = self.memory.add_insight(repo_path=repo_path, 
                                                                    text=text, title=title, 
                                                                    file_path=file_path)

                                    if mem_id:
                                        saved_insights += 1
                                        tool_res = f"Insight saved successfully: {title}"
                                    else:
                                        tool_res = "No insight was stored."
                        else:
                            tool_res = await bridge.call_tool(tool_name, args)
                    
                    except Exception as e:
                        logger.exception("Agent tool execution failed: %s",tool_name)
                        tool_res = f"Tool execution error: {str(e)[:500]}"

                    total_tool_calls += 1

                # we limit the text supplied back to the model
                tool_res = str(tool_res)[:MAX_TOOL_OUTPUT_CHARS]

                func_results.append({
                    "type": "function_result",
                    "name": tool_name,
                    "call_id": call.id,
                    "result": [{
                                "type": "text",
                                "text": json.dumps({"result": tool_res}, ensure_ascii=False)
                            }
                    ]
                })

            #after the final allowed tool calls, we disable tools, then the model can produce its final response
            can_call = ((rnd_num + 1) < MAX_TOOL_ROUNDS) and (total_tool_calls < MAX_TOOL_CALLS) 

            interaction = await self._create_interaction(in_data=func_results,
                                                         tools= interact_tools if can_call else [],
                                                         previous_interaction_id=interaction.id)
            
        return "Pelorus reached the maximum tool-round limit without producing a final answer."




