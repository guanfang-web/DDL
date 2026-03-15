from __future__ import annotations

import json
import threading
from typing import Any

import requests


class LLMClient:
    def __init__(self, base_url: str, api_key: str, model: str, timeout: int = 20) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.last_error: str | None = None
        self._prompt_tokens_total = 0
        self._completion_tokens_total = 0
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def chat_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any] | None:
        if not self.enabled:
            self.last_error = "DMX_API_KEY is empty"
            return None
        url = f"{self.base_url}/v1/chat/completions"
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
            resp.raise_for_status()
            body = resp.json()
            content = body["choices"][0]["message"]["content"]
            parsed = json.loads(content)
            usage = body.get("usage") if isinstance(body, dict) else None
            prompt_tokens = 0
            completion_tokens = 0
            if isinstance(usage, dict):
                prompt_tokens = int(
                    usage.get("prompt_tokens")
                    or usage.get("input_tokens")
                    or usage.get("prompt_token_count")
                    or 0
                )
                completion_tokens = int(
                    usage.get("completion_tokens")
                    or usage.get("output_tokens")
                    or usage.get("completion_token_count")
                    or 0
                )
            if prompt_tokens or completion_tokens:
                with self._lock:
                    self._prompt_tokens_total += prompt_tokens
                    self._completion_tokens_total += completion_tokens
            self.last_error = None
            return parsed
        except Exception as exc:
            self.last_error = str(exc)
            return None

    def get_usage_stats(self) -> tuple[int, int]:
        with self._lock:
            return self._prompt_tokens_total, self._completion_tokens_total

    def set_usage_stats(self, prompt_tokens_total: int, completion_tokens_total: int) -> None:
        with self._lock:
            self._prompt_tokens_total = max(0, int(prompt_tokens_total))
            self._completion_tokens_total = max(0, int(completion_tokens_total))
