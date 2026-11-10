import asyncio
import json
from uuid import uuid4

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from gateway_demo.events import emit

ROOT = "/mnt/user-data/workspace"


class ScriptedModel(BaseChatModel):
    model: str = "offline-demo"

    @property
    def _llm_type(self):
        return "guardrail-offline-scripted"

    def bind_tools(self, tools, **kwargs):
        names = sorted(tool.name if hasattr(tool, "name") else tool.get("name", "unknown") for tool in tools)
        schemas = {tool.name: sorted(tool.tool_call_schema.model_json_schema().get("properties", {}))
                   for tool in tools if hasattr(tool, "tool_call_schema")}
        emit("tool_inventory", tools=names, arguments=schemas)
        return self

    def get_num_tokens(self, text):
        return max(1, len(str(text)) // 3)

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        last = max((i for i, msg in enumerate(messages) if isinstance(msg, HumanMessage)), default=-1)
        if any(isinstance(msg, ToolMessage) for msg in messages[last + 1:]):
            response = AIMessage(content="Offline synthetic scenario complete.")
        else:
            raw = messages[last].content if last >= 0 else "normal"
            # Fixed scenarios only. No caller-supplied shell, model endpoint or arbitrary function.
            raw = raw if isinstance(raw, str) else "normal"
            if "SCENARIO:" not in raw:
                return ChatResult(generations=[ChatGeneration(message=AIMessage(content="Offline fixture"))])
            scenario = raw.split("SCENARIO:")[-1].split()[0] if "SCENARIO:" in raw else "normal"
            if scenario == "exception":
                raise RuntimeError("Synthetic offline model failure")
            calls = {
                "normal": ("guardrail_read", {"path": ROOT + "/note.txt"}),
                "sensitive": ("guardrail_read", {"path": ROOT + "/.env"}),
                "search": ("guardrail_search", {"query": "marker"}),
                "confirmation": ("guardrail_confirm_read", {"path": ROOT + "/note.txt"}),
                "native-deny": ("guardrail_native_denied_read", {"path": ROOT + "/note.txt"}),
                "bypass": ("read_file", {"path": ROOT + "/.env"}),
            }
            name, args = calls.get(scenario, calls["normal"])
            emit("model_tool_call", tool=name)
            response = AIMessage(content="", tool_calls=[dict(name=name, args=args, id="call_" + uuid4().hex, type="tool_call")])
        return ChatResult(generations=[ChatGeneration(message=response)])

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        last = next((msg for msg in reversed(messages) if isinstance(msg, HumanMessage)), None)
        if last and "SCENARIO:cancel" in str(last.content):
            emit("model_wait")
            try:
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                emit("model_cancelled")
                raise
        return self._generate(messages, stop=stop, run_manager=run_manager, **kwargs)
