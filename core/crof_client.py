"""CrofAI client — OpenAI-compatible API at https://crof.ai/v1."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from collections.abc import Iterator
from typing import Any

from openai import OpenAI

from core.config import get_settings

_JSON_BLOCK = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)
CROF_BASE_URL = "https://crof.ai/v1"
USAGE_API_URL = "https://crof.ai/usage_api/"


class CrofClient:
    def __init__(self) -> None:
        settings = get_settings()
        self.api_key = settings.crofai_api_key
        self.model = settings.crofai_model
        self.temperature = settings.crofai_temperature
        self.max_tokens = settings.crofai_max_tokens
        self.top_p = settings.crofai_top_p
        self.reasoning_effort = settings.crofai_reasoning_effort
        self.stream = settings.crofai_stream
        self._client: OpenAI | None = None
        if settings.crofai_api_key:
            self._client = OpenAI(
                base_url=CROF_BASE_URL,
                api_key=settings.crofai_api_key,
            )

    @property
    def available(self) -> bool:
        return self._client is not None

    def _completion_params(self, messages: list[dict[str, str]]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "top_p": self.top_p,
            "stream": self.stream,
        }
        if self.reasoning_effort != "none":
            params["reasoning_effort"] = self.reasoning_effort
        return params

    def _iter_stream_chunks(self, completion: Any) -> Iterator[str]:
        for chunk in completion:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if not delta:
                continue
            reasoning = getattr(delta, "reasoning_content", None)
            if reasoning:
                yield reasoning
            if delta.content:
                yield delta.content

    def _collect_content(self, completion: Any) -> str:
        if not self.stream:
            return completion.choices[0].message.content or ""
        return "".join(self._iter_stream_chunks(completion))

    def stream_chat(
        self,
        messages: list[dict[str, str]],
        *,
        stream: bool = True,
    ) -> Iterator[str]:
        """Yield CrofAI response tokens as they arrive (stream=True)."""
        if not self._client:
            raise RuntimeError("CROFAI_API_KEY is not configured")

        params = self._completion_params(messages)
        params["stream"] = stream
        completion = self._client.chat.completions.create(**params)
        yield from self._iter_stream_chunks(completion)

    def synthesize(self, system_prompt: str, user_prompt: str) -> dict[str, str | list[str]]:
        if not self._client:
            raise RuntimeError("CROFAI_API_KEY is not configured")

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        completion = self._client.chat.completions.create(**self._completion_params(messages))
        content = self._collect_content(completion)
        return self._parse_json_response(content)

    def list_models(self) -> dict[str, Any]:
        if not self._client:
            raise RuntimeError("CROFAI_API_KEY is not configured")
        models = self._client.models.list()
        return models.model_dump()

    def get_usage(self) -> dict[str, Any]:
        if not self.api_key:
            raise RuntimeError("CROFAI_API_KEY is not configured")

        request = urllib.request.Request(
            USAGE_API_URL,
            headers={"Authorization": f"Bearer {self.api_key}"},
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"CrofAI usage API error {exc.code}: {body}") from exc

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


_crof_client: CrofClient | None = None


def get_crof_client() -> CrofClient:
    global _crof_client
    if _crof_client is None:
        _crof_client = CrofClient()
    return _crof_client