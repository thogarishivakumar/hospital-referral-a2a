"""A replay model: a scripted stand-in for an LLM, for offline runs.

ADK's LlmAgent takes any BaseLlm, so the same agent, the same A2A server and the
same Runner run with a model that replays a fixed plan instead of calling
Gemini. That is what lets this repo run end to end with no API key.

It is not a language model. It picks a plan by matching a word in the opening
request and walks through it one step per tool call. It shows the wiring; it
does not show judgement.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, AsyncGenerator, Callable, Union

from google.adk.models import BaseLlm, LlmResponse
from google.genai import types


@dataclass
class Say:
    """Speak. The text may be a function of the tool results seen so far."""

    text: Union[str, Callable[[list[dict[str, Any]]], str]]


@dataclass
class Call:
    """Call a tool in the same turn as optional text.

    `say` exists because an agent that only speaks ends its turn.
    """

    name: str
    args: Union[dict[str, Any], Callable[[list[dict[str, Any]]], dict[str, Any]]] = field(
        default_factory=dict
    )
    say: Union[str, Callable[[list[dict[str, Any]]], str], None] = None


def unwrap(payload: Any) -> dict[str, Any]:
    """Flatten an ADK tool result into the dict the tool meant to return."""
    if not isinstance(payload, dict):
        return {"result": payload}
    if isinstance(payload.get("result"), str):
        try:
            return json.loads(payload["result"])
        except json.JSONDecodeError:
            return payload
    return payload


def _tool_results(contents: list[types.Content]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for content in contents:
        for part in content.parts or []:
            if part.function_response is not None:
                results.append(unwrap(part.function_response.response))
    return results


def _opening_message(contents: list[types.Content]) -> str:
    for content in contents:
        if content.role == "user":
            for part in content.parts or []:
                if part.text:
                    return part.text
    return ""


def _function_call_count(contents: list[types.Content]) -> int:
    return sum(
        1
        for content in contents
        for part in (content.parts or [])
        if part.function_call is not None
    )


def latest(results: list[dict[str, Any]], key: str) -> Any:
    for payload in reversed(results):
        if isinstance(payload, dict) and key in payload:
            return payload[key]
    raise RuntimeError(f"no tool result carried {key!r}")


class ReplayLlm(BaseLlm):
    """Replays a plan chosen by a substring of the conversation's first message."""

    model: str = "replay"
    routes: list[Any] = []
    default_plan: list[Any] = []
    seen_tools: list[list[str]] = []

    def _plan_for(self, contents: list[types.Content]) -> list[Any]:
        opening = _opening_message(contents).lower()
        for needle, plan in self.routes:
            if needle.lower() in opening:
                return plan
        return self.default_plan

    async def generate_content_async(
        self, llm_request, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        self.seen_tools.append(sorted(llm_request.tools_dict))
        plan = self._plan_for(llm_request.contents)
        results = _tool_results(llm_request.contents)
        index = min(_function_call_count(llm_request.contents), len(plan) - 1)
        step = plan[index]

        parts: list[types.Part] = []
        if isinstance(step, Call):
            if step.say is not None:
                parts.append(
                    types.Part(text=step.say(results) if callable(step.say) else step.say)
                )
            args = step.args(results) if callable(step.args) else dict(step.args)
            parts.append(
                types.Part(function_call=types.FunctionCall(name=step.name, args=args))
            )
        else:
            parts.append(
                types.Part(text=step.text(results) if callable(step.text) else step.text)
            )
        yield LlmResponse(content=types.Content(role="model", parts=parts))
