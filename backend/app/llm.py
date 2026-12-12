"""Batch classification through an OpenAI-compatible Chat Completions endpoint."""
from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx

from .classification_prompt import SYSTEM_PROMPT
from .config import CATEGORIES, SEVERITIES, Settings


@dataclass(frozen=True)
class Classification:
    category: str
    severity: str


@dataclass(frozen=True)
class BatchResult:
    predictions: dict[str, Classification]
    errors: dict[str, str]
    stop_reason: str | None = None


@dataclass
class Usage:
    requests: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    responses_with_usage: int = 0
    predictions_expected: int = 0
    predictions_rejected: int = 0
    unexpected_predictions: int = 0

    def record_tokens(self, response: dict) -> None:
        usage = response.get("usage")
        if not isinstance(usage, dict):
            return
        prompt = usage.get("prompt_tokens")
        completion = usage.get("completion_tokens")
        if type(prompt) is int and type(completion) is int and prompt >= 0 and completion >= 0:
            self.prompt_tokens += prompt
            self.completion_tokens += completion
            self.responses_with_usage += 1


class InvalidCompletion(ValueError):
    """The provider did not return a usable, complete text response."""


def _decode_predictions(
    response: httpx.Response, ids: set[str], usage: Usage,
) -> BatchResult:
    usage.predictions_expected += len(ids)
    try:
        envelope = response.json()
        if not isinstance(envelope, dict):
            raise TypeError("expected an object")
        usage.record_tokens(envelope)
        data = json.loads(envelope["choices"][0]["message"]["content"])
        if not isinstance(data, dict) or set(data) != {"predictions"}:
            raise ValueError("invalid predictions object")
        items = data["predictions"]
        if not isinstance(items, list):
            raise TypeError("predictions must be a list")
    except (ValueError, KeyError, TypeError, IndexError):
        usage.predictions_rejected += len(ids)
        return BatchResult({}, dict.fromkeys(ids, "invalid_model_output"))

    predictions: dict[str, Classification] = {}
    errors = dict.fromkeys(ids, "missing_prediction")
    seen = set()
    for item in items:
        prediction_id = item.get("id") if isinstance(item, dict) else None
        if not isinstance(prediction_id, str) or prediction_id not in ids:
            usage.unexpected_predictions += 1
            continue
        if prediction_id in seen:
            errors[prediction_id] = "duplicate_prediction"
            predictions.pop(prediction_id, None)
            continue
        seen.add(prediction_id)
        category = item.get("category")
        severity = item.get("severity")
        if set(item) != {"id", "category", "severity"} or category not in CATEGORIES or severity not in SEVERITIES:
            errors[prediction_id] = "invalid_prediction"
            continue
        predictions[prediction_id] = Classification(category, severity)
        errors.pop(prediction_id)
    usage.predictions_rejected += len(errors)
    return BatchResult(predictions, errors)


def _retry_delay(response: httpx.Response) -> float | None:
    """Wait only when Retry-After fits the interactive request budget."""
    header = response.headers.get("Retry-After")
    if header is None:
        return 0.25
    try:
        delay = float(header)
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(header)
            delay = (retry_at - datetime.now(timezone.utc)).total_seconds()
        except (ValueError, TypeError, OverflowError):
            return None
    delay = max(0.0, delay)
    return delay if delay <= 2 else None


class LLMClient:
    def __init__(self, settings: Settings) -> None:
        if not settings.llm_base_url:
            raise ValueError("LLM_BASE_URL is not configured")
        self._url = settings.llm_base_url.rstrip("/") + "/chat/completions"
        self._model = settings.llm_model
        self._headers = {"Content-Type": "application/json"}
        if settings.llm_api_key:
            self._headers["Authorization"] = f"Bearer {settings.llm_api_key}"
        self._request_budget = settings.llm_request_budget

    def classify_batch(
        self, client: httpx.Client, messages: list[dict[str, str]], usage: Usage,
    ) -> BatchResult:
        ids = {message["id"] for message in messages}
        payload = {
            "model": self._model,
            "temperature": 0,
            "max_tokens": max(128, 48 * len(messages)),
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": json.dumps({"messages": messages}, ensure_ascii=False)},
            ],
        }
        for attempt in range(2):
            if self._request_budget is not None and usage.requests >= self._request_budget:
                reason = "request_budget_exhausted"
                break
            usage.requests += 1
            try:
                response = client.post(self._url, json=payload, headers=self._headers)
            except httpx.InvalidURL:
                reason, delay = "model_unavailable", None
            except httpx.TimeoutException:
                reason, delay = "model_timeout", 0.25
            except httpx.RequestError:
                reason, delay = "network_failure", 0.25
            else:
                if response.is_success:
                    return _decode_predictions(response, ids, usage)
                status = response.status_code
                if status == 429:
                    reason, delay = "rate_limited", _retry_delay(response)
                elif status == 408 or 500 <= status <= 599:
                    reason, delay = "model_unavailable", _retry_delay(response)
                elif status in (401, 403, 404):
                    reason, delay = "model_unavailable", None
                else:
                    reason, delay = "request_rejected", None
            if attempt == 1 or delay is None:
                break
            if self._request_budget is not None and usage.requests >= self._request_budget:
                break
            time.sleep(delay)
        return BatchResult({}, dict.fromkeys(ids, reason), stop_reason=reason)

    async def complete_text(self, system_prompt: str, user_data: str, *, timeout: float) -> str:
        payload = {
            "model": self._model,
            "temperature": 0,
            "max_tokens": 128,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_data},
            ],
        }
        async with asyncio.timeout(timeout), httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(self._url, json=payload, headers=self._headers)
            response.raise_for_status()
            try:
                choice = response.json()["choices"][0]
                message = choice["message"]
                content = message["content"]
                if (
                    not isinstance(content, str)
                    or message.get("refusal")
                    or choice.get("finish_reason") not in (None, "stop")
                ):
                    raise InvalidCompletion()
                return content
            except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
                raise InvalidCompletion() from exc
