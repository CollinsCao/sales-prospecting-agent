"""
Shared base class for all agents: wraps the Claude Messages API and
implements the tool-use ("function calling") loop that every agent needs --
call the model, check stop_reason, execute any requested tools, feed
tool_result blocks back in, and repeat until the model returns a final text
answer or a safety iteration cap is hit.
"""

from __future__ import annotations

import json

import anthropic

from config import config

# Registry mapping tool name -> (schema, python callable)
# Populated by each concrete agent via `register_tool`.


class BaseAgent:
    """
    Subclasses set `self.system_prompt` and register whichever tools they
    need via `self.register_tool(schema, fn)`, then call `self.run(messages)`.
    """

    def __init__(self, model: str | None = None):
        self.client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        self.model = model or config.CLAUDE_MODEL
        self.system_prompt = "You are a helpful assistant."
        self._tool_schemas = []
        self._tool_fns = {}

    def register_tool(self, schema: dict, fn):
        self._tool_schemas.append(schema)
        self._tool_fns[schema["name"]] = fn

    def _execute_tool(self, name: str, tool_input: dict) -> str:
        fn = self._tool_fns.get(name)
        if fn is None:
            return json.dumps({"error": f"Unknown tool '{name}'"})
        try:
            result = fn(**tool_input)
        except Exception as e:  # tool failures shouldn't crash the agent loop
            result = {"error": f"Tool '{name}' raised an exception: {e}"}
        return json.dumps(result, default=str)

    def run(self, user_content: str, max_iterations: int | None = None) -> dict:
        """
        Runs the tool-use loop to completion.

        Returns:
            {
              "final_text": str,          # the model's last text response
              "tool_calls": [ {name, input, result}, ... ],  # trace of tool use
            }
        """
        max_iterations = max_iterations or config.MAX_AGENT_ITERATIONS
        messages = [{"role": "user", "content": user_content}]
        tool_call_trace = []

        for _ in range(max_iterations):
            response = self.client.messages.create(
                model=self.model,
                max_tokens=2048,
                system=self.system_prompt,
                tools=self._tool_schemas or anthropic.NOT_GIVEN,
                messages=messages,
            )

            if response.stop_reason != "tool_use":
                final_text = "".join(
                    block.text for block in response.content if block.type == "text"
                )
                return {"final_text": final_text, "tool_calls": tool_call_trace}

            # Model wants to use one or more tools: execute each, collect results
            messages.append({"role": "assistant", "content": response.content})

            tool_results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                result_str = self._execute_tool(block.name, block.input)
                tool_call_trace.append(
                    {"name": block.name, "input": block.input, "result": result_str}
                )
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result_str,
                    }
                )
            messages.append({"role": "user", "content": tool_results})

        # Hit the iteration cap without a final answer -- return what we have
        return {
            "final_text": "",
            "tool_calls": tool_call_trace,
            "error": f"Max iterations ({max_iterations}) reached without a final response.",
        }
