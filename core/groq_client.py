"""Shared Groq client – same model used by all agents."""

import json
import re
from typing import Any

from groq import Groq

from core.config import get_settings

_JSON_BLOCK = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


class GroqClient:
    def __init__(self) -> None:
        settings = get_settings()
        self.model = settings.groq_model
        self.temperature = settings.groq_temperature
        self.max_completion_tokens = settings.groq_max_completion_tokens
        self.top_p = settings.groq_top_p
        self.reasoning_effort = settings.groq_reasoning_effort
        self.stream = settings.groq_stream
        self._client: Groq | None = None
        if settings.groq_api_key:
            self._client = Groq(api_key=settings.groq_api_key)

    @property
    def available(self) -> bool:
        return self._client is not None

    def _estimate_input_tokens(self, messages: list[dict[str, str]]) -> int:
        chars = sum(len(message.get("content", "")) for message in messages)
        return chars // 4 + 200

    def _effective_max_tokens(self, messages: list[dict[str, str]]) -> int:
        # Groq free tier bills TPM as input + reserved completion tokens per request.
        estimated_input = self._estimate_input_tokens(messages)
        tpm_budget = max(512, 7800 - estimated_input)
        return min(self.max_completion_tokens, tpm_budget)

    def _completion_params(self, messages: list[dict[str, str]]) -> dict[str, Any]:
        return {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_completion_tokens": self._effective_max_tokens(messages),
            "top_p": self.top_p,
            "reasoning_effort": self.reasoning_effort,
            "stream": self.stream,
            "stop": None,
        }

    def _collect_content(self, completion: Any) -> str:
        if not self.stream:
            return completion.choices[0].message.content or ""

        chunks: list[str] = []
        for chunk in completion:
            delta = chunk.choices[0].delta.content or ""
            chunks.append(delta)
        return "".join(chunks)

    def synthesize(self, system_prompt: str, user_prompt: str) -> dict[str, str | list[str]]:
        if not self._client:
            raise RuntimeError("GROQ_API_KEY is not configured")

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        completion = self._client.chat.completions.create(**self._completion_params(messages))
        content = self._collect_content(completion)
        return self._parse_json_response(content)

    @staticmethod
    def _parse_json_response(content: str) -> dict[str, str | list[str]]:
        raw = content.strip()
        match = _JSON_BLOCK.search(raw)
        if match:
            raw = match.group(1)

        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return {
                "insights": content.strip(),
                "recommendations": [],
                "tips": [],
            }

        return {
            "insights": str(parsed.get("insights", "")),
            "recommendations": [str(item) for item in parsed.get("recommendations", [])],
            "tips": [str(item) for item in parsed.get("tips", [])],
        }


_groq_client: GroqClient | None = None


def get_groq_client() -> GroqClient:
    global _groq_client
    if _groq_client is None:
        _groq_client = GroqClient()
    return _groq_client