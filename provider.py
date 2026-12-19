"""
Secure backend-only AI provider client.

Supports:
- `gemini`: Google Gemini REST API (`generativelanguage.googleapis.com`)
- `openai`: OpenAI-compatible Chat Completions REST API (OpenAI, Groq, Ollama, etc.)
- `none`: Disabled / not configured (honestly reports unavailable)

API keys are read solely from environment variables on the backend and are
never returned in API responses, logs, or client code.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, Optional

from agent.privacy_guardian import sanitize_error_message
from config.settings import AppSettings


@dataclass
class ProviderResponse:
    ok: bool
    provider: str
    model: str
    raw_text: str = ""
    error: str = ""


class AIProviderClient:
    """Thin stdlib HTTP adapter for AI diagnostic providers."""

    def __init__(self, settings: AppSettings) -> None:
        self.provider = settings.ai_provider.lower().strip()
        self.api_key = settings.ai_api_key
        self.model = settings.ai_model
        self.base_url = settings.ai_base_url.rstrip("/")
        self.timeout = max(5, int(settings.ai_timeout_seconds))

    @property
    def is_configured(self) -> bool:
        return self.provider in {"openai", "gemini"} and bool(self.api_key)

    def get_status(self) -> Dict[str, Any]:
        """Safe non-secret status summary for UI and health endpoints."""
        if not self.is_configured:
            if self.provider in {"openai", "gemini"} and not self.api_key:
                state = "missing_api_key"
                message = (
                    f"AI provider '{self.provider}' is selected, but WINGSPAN_AI_API_KEY is not set "
                    "on the backend. Basic monitoring and rule-based advisory checks remain active."
                )
            else:
                state = "not_configured"
                message = (
                    "No external AI provider is configured (WINGSPAN_AI_PROVIDER=none). "
                    "Configure WINGSPAN_AI_PROVIDER and WINGSPAN_AI_API_KEY in backend `.env` to enable live AI diagnosis."
                )
            return {
                "configured": False,
                "provider": self.provider or "none",
                "model": self.model or "",
                "status": state,
                "message": message,
            }

        return {
            "configured": True,
            "provider": self.provider,
            "model": self.model,
            "status": "configured",
            "message": f"Backend AI provider '{self.provider}' ({self.model}) is configured. Connectivity is verified on diagnosis request.",
        }

    def generate_json(self, system_prompt: str, user_prompt: str) -> ProviderResponse:
        if not self.is_configured:
            return ProviderResponse(
                ok=False,
                provider=self.provider or "none",
                model=self.model or "",
                error="AI provider API is not configured on the backend.",
            )

        if self.provider == "openai":
            return self._call_openai_compatible(system_prompt, user_prompt)
        if self.provider == "gemini":
            return self._call_gemini(system_prompt, user_prompt)

        return ProviderResponse(
            ok=False,
            provider=self.provider,
            model=self.model,
            error=f"Unsupported AI provider '{self.provider}'.",
        )

    def _call_openai_compatible(self, system_prompt: str, user_prompt: str) -> ProviderResponse:
        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model or "gpt-4o-mini",
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_object"},
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            content = data["choices"][0]["message"]["content"]
            return ProviderResponse(
                ok=True,
                provider="openai",
                model=self.model or "gpt-4o-mini",
                raw_text=str(content),
            )
        except urllib.error.HTTPError as exc:
            return ProviderResponse(
                ok=False,
                provider="openai",
                model=self.model,
                error=f"AI provider returned HTTP {exc.code}. Check backend AI configuration and quota.",
            )
        except Exception as exc:
            return ProviderResponse(
                ok=False,
                provider="openai",
                model=self.model,
                error=sanitize_error_message(f"AI provider request failed: {exc}"),
            )

    def _call_gemini(self, system_prompt: str, user_prompt: str) -> ProviderResponse:
        model = self.model or "gemini-2.0-flash"
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent"
        )
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
            },
        }
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key,
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            parts = data["candidates"][0]["content"]["parts"]
            text = parts[0].get("text", "")
            return ProviderResponse(
                ok=True,
                provider="gemini",
                model=model,
                raw_text=str(text),
            )
        except urllib.error.HTTPError as exc:
            return ProviderResponse(
                ok=False,
                provider="gemini",
                model=model,
                error=f"Gemini API returned HTTP {exc.code}. Check backend AI configuration and quota.",
            )
        except Exception as exc:
            return ProviderResponse(
                ok=False,
                provider="gemini",
                model=model,
                error=sanitize_error_message(f"Gemini API request failed: {exc}"),
            )
