"""LLM extractor: provider abstraction, fake adapter, validation gate and cache.

Security boundary: the model receives text as untrusted data and has no tools.
Its output is parsed into a strict Pydantic schema and every accepted evidence
span must equal the original text slice. Schema-invalid output is retried at most
twice with validation feedback and then fails to an abstention. Prompt injection
in a contract cannot change the category list, schema policy or validation gate.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import httpx
from pydantic import ValidationError

from .categories import Category
from .paths import data_dir
from .predictions import Prediction, PredictionPayload, abstention
from .prompts import PROMPT_VERSION, SYSTEM_PROMPT, build_user_prompt
from .validation import explain_validation_errors, validate_prediction

logger = logging.getLogger("clauselab.llm")


class LLMProviderError(RuntimeError):
    """A provider call failed. Messages must never include the API key or text."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        retry_after_seconds: float | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.retry_after_seconds = retry_after_seconds


@dataclass(frozen=True)
class LLMRequest:
    category: Category
    text: str
    system_prompt: str
    user_prompt: str
    prompt_version: str
    attempt: int = 0
    feedback: str | None = None


@dataclass(frozen=True)
class LLMCompletion:
    text: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_tokens: int | None = None
    usage_raw: dict[str, Any] = field(default_factory=dict)


class LLMAdapter(Protocol):
    name: str
    model: str

    def complete(self, request: LLMRequest) -> LLMCompletion: ...


class OpenAICompatibleAdapter:
    """Minimal Chat Completions client for any OpenAI-compatible provider."""

    name = "llm_live"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: float = 120.0,
        max_output_tokens: int = 1000,
        temperature: float = 0.0,
        extra_body: Mapping[str, Any] | None = None,
        http_client: httpx.Client | None = None,
    ):
        if not api_key:
            raise ValueError("An API key is required for the live adapter")
        if not model:
            raise ValueError("A model name is required for the live adapter")
        self._api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.max_output_tokens = max_output_tokens
        self.temperature = temperature
        self.extra_body = dict(extra_body) if extra_body else None
        self._http_client = http_client

    def __repr__(self) -> str:  # never include the key
        return f"OpenAICompatibleAdapter(model={self.model!r}, base_url={self.base_url!r})"

    def complete(self, request: LLMRequest) -> LLMCompletion:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
            "temperature": self.temperature,
            "max_tokens": self.max_output_tokens,
        }
        if self.extra_body:
            payload.update(self.extra_body)
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        url = self.base_url + "/chat/completions"
        client = self._http_client
        owns_client = client is None
        if client is None:
            client = httpx.Client(timeout=self.timeout_seconds)
        try:
            response = client.post(url, headers=headers, json=payload, timeout=self.timeout_seconds)
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"Provider transport error ({type(exc).__name__})") from exc
        finally:
            if owns_client:
                client.close()
        if response.status_code >= 400:
            snippet = response.text[:800].replace("\n", " ")
            retry_after: float | None = None
            if response.status_code == 429:
                raw_retry = response.headers.get("retry-after")
                try:
                    retry_after = float(raw_retry) if raw_retry is not None else None
                except ValueError:
                    retry_after = None
                if retry_after is None:
                    match = re.search(
                        r"(?:try again|retry)\s+in\s+(\d+(?:\.\d+)?)\s*(ms|s|sec|seconds?)",
                        snippet,
                        re.IGNORECASE,
                    )
                    if match:
                        multiplier = 0.001 if match.group(2).lower() == "ms" else 1.0
                        retry_after = float(match.group(1)) * multiplier
            raise LLMProviderError(
                f"Provider HTTP {response.status_code}: {snippet}",
                status_code=response.status_code,
                retry_after_seconds=retry_after,
            )
        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
            if not isinstance(content, str):
                raise TypeError("message content is not a string")
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError("Provider returned an unexpected response shape") from exc
        usage = data.get("usage") or {}
        cached = usage.get("cached_tokens")
        if not isinstance(cached, int):
            details = usage.get("prompt_tokens_details") or {}
            cached = details.get("cached_tokens") if isinstance(details, dict) else None
        return LLMCompletion(
            text=content,
            model=str(data.get("model") or self.model),
            input_tokens=usage.get("prompt_tokens")
            if isinstance(usage.get("prompt_tokens"), int)
            else None,
            output_tokens=usage.get("completion_tokens")
            if isinstance(usage.get("completion_tokens"), int)
            else None,
            cached_tokens=cached if isinstance(cached, int) else None,
            usage_raw=usage if isinstance(usage, dict) else {},
        )


def _api_key_from_env(env: Mapping[str, str]) -> str | None:
    return env.get("CLAUSELAB_LLM_API_KEY") or env.get("OPENAI_API_KEY") or env.get("KIMI_API_KEY")


def _base_url_from_env(env: Mapping[str, str]) -> str:
    if env.get("CLAUSELAB_LLM_BASE_URL"):
        return env["CLAUSELAB_LLM_BASE_URL"]
    # The Kimi/Moonshot international endpoint is OpenAI-compatible; verified
    # on 2026-12-19 against its /v1/models list.
    if env.get("KIMI_API_KEY") and not env.get("OPENAI_API_KEY"):
        return "https://api.moonshot.ai/v1"
    return "https://api.openai.com/v1"


def adapter_from_env(env: Mapping[str, str] | None = None) -> OpenAICompatibleAdapter | None:
    """Create a live adapter only when both a key and a model are configured."""
    env = os.environ if env is None else env
    api_key = _api_key_from_env(env)
    model = env.get("CLAUSELAB_LLM_MODEL")
    if not api_key or not model:
        return None
    try:
        timeout = float(env.get("CLAUSELAB_LLM_TIMEOUT_SECONDS") or 120)
        max_tokens = int(env.get("CLAUSELAB_LLM_MAX_OUTPUT_TOKENS") or 1000)
        temperature = float(env.get("CLAUSELAB_LLM_TEMPERATURE") or 0)
    except ValueError:
        timeout, max_tokens, temperature = 120.0, 1000, 0.0
    extra_body = None
    thinking = env.get("CLAUSELAB_LLM_THINKING")
    if thinking:
        extra_body = {"thinking": {"type": thinking}}
    return OpenAICompatibleAdapter(
        api_key=api_key,
        model=model,
        base_url=_base_url_from_env(env),
        timeout_seconds=timeout,
        max_output_tokens=max_tokens,
        temperature=temperature,
        extra_body=extra_body,
    )


def provider_status(env: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Report configuration presence without ever returning a secret."""
    env = os.environ if env is None else env
    has_key = bool(_api_key_from_env(env))
    model = env.get("CLAUSELAB_LLM_MODEL") or None
    return {
        "configured": bool(has_key and model),
        "api_key_present": has_key,
        "model": model,
        "base_url": _base_url_from_env(env),
        "reason": None
        if (has_key and model)
        else "no configured provider (missing API key and/or model)",
    }


class FakeLLMAdapter:
    """Deterministic fake adapter for tests, CI and the demo without an API key.

    It never touches the network. Provide either a callable handler or a list of
    scripted completions (strings, LLMCompletion objects or exceptions). The demo
    handler in the API wraps the deterministic baseline; it is clearly labelled
    as fake and its outputs are not LLM evaluation results.
    """

    name = "llm_fake"

    def __init__(
        self,
        *,
        handler: Callable[[LLMRequest], str | LLMCompletion] | None = None,
        responses: Sequence[str | LLMCompletion | Exception] | None = None,
        model: str = "clauselab-fake-v1",
    ):
        if handler is not None and responses is not None:
            raise ValueError("Provide either handler or responses, not both")
        self._handler = handler
        self._responses = list(responses or [])
        self.model = model
        self.calls: list[LLMRequest] = []

    def complete(self, request: LLMRequest) -> LLMCompletion:
        self.calls.append(request)
        if self._handler is not None:
            out = self._handler(request)
        elif self._responses:
            out = self._responses.pop(0)
        else:
            raise LLMProviderError("FakeLLMAdapter: scripted responses exhausted")
        if isinstance(out, Exception):
            raise out
        if isinstance(out, LLMCompletion):
            return out
        return LLMCompletion(text=str(out), model=self.model, input_tokens=1, output_tokens=1)


def demo_fake_handler(request: LLMRequest) -> str:
    """Handler for the API demo: baseline heuristics returned via the fake schema path.

    Deterministic, offline, explicitly a fake. Never reported as LLM performance.
    """
    from .baseline import BaselinePredictor

    baseline = BaselinePredictor()
    pred = baseline.predict(request.text, request.category)
    payload = PredictionPayload(
        present=pred.present,
        evidence=pred.evidence,
        abstain=pred.abstain,
        confidence=pred.confidence,
        rationale=("[FAKE LLM DEMO - deterministic baseline output] " + (pred.rationale or ""))[
            :800
        ],
    )
    return payload.model_dump_json()


def make_demo_fake_adapter() -> FakeLLMAdapter:
    return FakeLLMAdapter(handler=demo_fake_handler, model="clauselab-fake-baseline-v1")


def cache_key(*, model: str, prompt_version: str, text_sha256: str, category_id: str) -> str:
    """Stable cache key. Includes the requested category because one response is one contract-category pair."""
    material = json.dumps(
        {
            "model": model,
            "prompt_version": prompt_version,
            "text_sha256": text_sha256,
            "category_id": category_id,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


class DiskLLMCache:
    """One JSON file per cache key under data/cache/llm (gitignored)."""

    def __init__(self, directory: Path):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def path_for(self, key: str) -> Path:
        return self.directory / f"{key}.json"

    def get(self, key: str) -> dict[str, Any] | None:
        path = self.path_for(key)
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            logger.warning("Ignoring unreadable LLM cache entry %s", key[:12])
            return None

    def set(self, key: str, value: dict[str, Any]) -> None:
        path = self.path_for(key)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        temp.replace(path)


def default_cache() -> DiskLLMCache:
    return DiskLLMCache(data_dir() / "cache" / "llm")


def _snippet(content: str) -> str:
    """Trim fences / prose around a JSON object; never repair evidence fields."""
    text = content.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].strip() if "\n" in text else text
    if text.endswith("```"):
        text = text.rsplit("```", 1)[0].strip()
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        return text[start : end + 1]
    return text


def _feedback_message(attempt: int, error_text: str) -> str:
    return (
        "\n\nHARNESS VALIDATION FEEDBACK (not contract text): "
        f"attempt {attempt} failed. {error_text[:1200]}\n"
        "Return a corrected single JSON object only. A quote must exactly equal contract_text[start:end]; "
        "do not paraphrase it. If you cannot produce valid evidence, use abstain=true with present=false and evidence=[]."
    )


def _usage_add(total: dict[str, Any], completion: LLMCompletion) -> None:
    for name, value in (
        ("input_tokens", completion.input_tokens),
        ("output_tokens", completion.output_tokens),
        ("cached_tokens", completion.cached_tokens),
    ):
        if isinstance(value, int):
            total[name] = total.get(name, 0) + value


def _cost(
    input_tokens: int | None,
    output_tokens: int | None,
    in_rate: float | None,
    out_rate: float | None,
    cached_tokens: int | None = None,
    cached_in_rate: float | None = None,
) -> float | None:
    if in_rate is None or out_rate is None:
        return None
    if input_tokens is None or output_tokens is None:
        return None
    if cached_tokens and cached_in_rate is not None:
        miss = max(0, input_tokens - cached_tokens)
        return (
            miss * in_rate / 1_000_000
            + cached_tokens * cached_in_rate / 1_000_000
            + output_tokens * out_rate / 1_000_000
        )
    return input_tokens * in_rate / 1_000_000 + output_tokens * out_rate / 1_000_000


class LLMExtractor:
    """Prompt -> provider -> strict schema -> exact-span validation -> Prediction."""

    def __init__(
        self,
        adapter: LLMAdapter,
        *,
        cache: DiskLLMCache | None = None,
        prompt_version: str = PROMPT_VERSION,
        max_schema_retries: int = 2,
        rate_limit_max_waits: int = 20,
        rate_limit_default_seconds: float = 20.0,
        input_usd_per_1m: float | None = None,
        cached_input_usd_per_1m: float | None = None,
        output_usd_per_1m: float | None = None,
    ):
        self.adapter = adapter
        self.cache = cache
        self.prompt_version = prompt_version
        self.max_schema_retries = max_schema_retries
        self.rate_limit_max_waits = rate_limit_max_waits
        self.rate_limit_default_seconds = rate_limit_default_seconds
        self.sleep = time.sleep
        self.input_usd_per_1m = input_usd_per_1m
        self.cached_input_usd_per_1m = cached_input_usd_per_1m
        self.output_usd_per_1m = output_usd_per_1m
        self.last_attempts = 0

    def _log(self, event: str, **fields: Any) -> None:
        payload = {"event": event, **fields}
        logger.info(json.dumps(payload, ensure_ascii=False, default=str))

    def _store(
        self,
        key: str,
        prediction: Prediction,
        usage: dict[str, Any],
        text_sha256: str,
        category_id: str,
    ) -> None:
        if self.cache is None:
            return
        self.cache.set(
            key,
            {
                "schema_version": 1,
                "key_fields": {
                    "model": self.adapter.model,
                    "prompt_version": self.prompt_version,
                    "text_sha256": text_sha256,
                    "category_id": category_id,
                },
                "prediction": prediction.model_dump(),
                "usage": usage,
            },
        )

    def extract(self, text: str, category: Category) -> Prediction:
        text_sha256 = hashlib.sha256(text.encode("utf-8")).hexdigest()
        key = cache_key(
            model=self.adapter.model,
            prompt_version=self.prompt_version,
            text_sha256=text_sha256,
            category_id=category.id,
        )
        if self.cache is not None:
            cached = self.cache.get(key)
            if cached is not None:
                try:
                    cached_pred = Prediction.model_validate(cached["prediction"])
                except (KeyError, ValidationError):
                    cached_pred = None
                if cached_pred is not None and not validate_prediction(text, cached_pred):
                    meta = dict(cached_pred.metadata)
                    meta["cached"] = True
                    self._log(
                        "llm_cache_hit",
                        model=self.adapter.model,
                        prompt_version=self.prompt_version,
                        text_sha256=text_sha256,
                        category_id=category.id,
                        text_length=len(text),
                    )
                    return cached_pred.model_copy(update={"metadata": meta})

        user_prompt = build_user_prompt(text, category)
        usage: dict[str, Any] = {}
        validation_errors: list[str] = []
        started = time.perf_counter()
        self.last_attempts = 0

        for attempt in range(self.max_schema_retries + 1):
            self.last_attempts = attempt + 1
            feedback = (
                _feedback_message(attempt, validation_errors[-1]) if validation_errors else None
            )
            request = LLMRequest(
                category=category,
                text=text,
                system_prompt=SYSTEM_PROMPT,
                user_prompt=user_prompt + (feedback or ""),
                prompt_version=self.prompt_version,
                attempt=attempt,
                feedback=feedback,
            )
            rate_waits = 0
            while True:
                try:
                    completion = self.adapter.complete(request)
                    break
                except LLMProviderError as exc:
                    if exc.status_code == 429 and rate_waits < self.rate_limit_max_waits:
                        wait_seconds = exc.retry_after_seconds or self.rate_limit_default_seconds
                        rate_waits += 1
                        self._log(
                            "llm_rate_limited",
                            model=self.adapter.model,
                            prompt_version=self.prompt_version,
                            text_sha256=text_sha256,
                            category_id=category.id,
                            attempt=attempt,
                            wait_seconds=wait_seconds,
                            rate_limit_waits=rate_waits,
                        )
                        self.sleep(wait_seconds + 0.5)
                        continue
                    self._log(
                        "llm_provider_error",
                        model=self.adapter.model,
                        prompt_version=self.prompt_version,
                        text_sha256=text_sha256,
                        category_id=category.id,
                        text_length=len(text),
                        attempt=attempt,
                        error=str(exc)[:300],
                    )
                    return abstention(
                        category.id,
                        "LLM provider error; abstaining without a claim.",
                        confidence=0.5,
                        prompt_version=self.prompt_version,
                        model=self.adapter.model,
                        attempts=attempt + 1,
                        provider_error=str(exc)[:500],
                        usage=usage,
                        text_sha256=text_sha256,
                        cached=False,
                    )
            _usage_add(usage, completion)
            content = _snippet(completion.text)
            try:
                payload = PredictionPayload.model_validate_json(content)
            except ValidationError as exc:
                msg = "JSON schema validation failed: " + str(exc)[:1200]
                validation_errors.append(msg)
                self._log(
                    "llm_schema_invalid",
                    model=self.adapter.model,
                    prompt_version=self.prompt_version,
                    text_sha256=text_sha256,
                    category_id=category.id,
                    text_length=len(text),
                    attempt=attempt,
                    errors=len(exc.errors()),
                )
                continue
            candidate = Prediction(category_id=category.id, **payload.model_dump())
            errors = validate_prediction(text, candidate)
            if errors:
                validation_errors.append(explain_validation_errors(text, candidate))
                self._log(
                    "llm_evidence_invalid",
                    model=self.adapter.model,
                    prompt_version=self.prompt_version,
                    text_sha256=text_sha256,
                    category_id=category.id,
                    text_length=len(text),
                    attempt=attempt,
                    errors=len(errors),
                )
                continue

            cost = _cost(
                usage.get("input_tokens"),
                usage.get("output_tokens"),
                self.input_usd_per_1m,
                self.output_usd_per_1m,
                usage.get("cached_tokens"),
                self.cached_input_usd_per_1m,
            )
            metadata = {
                "predictor": self.adapter.name,
                "model": self.adapter.model,
                "prompt_version": self.prompt_version,
                "attempts": attempt + 1,
                "cached": False,
                "usage": dict(usage),
                "estimated_cost_usd": cost,
                "text_sha256": text_sha256,
            }
            candidate = candidate.model_copy(update={"metadata": metadata})
            self._store(key, candidate, usage, text_sha256, category.id)
            self._log(
                "llm_extracted",
                model=self.adapter.model,
                prompt_version=self.prompt_version,
                text_sha256=text_sha256,
                category_id=category.id,
                text_length=len(text),
                attempts=attempt + 1,
                usage=usage,
                estimated_cost_usd=cost,
                elapsed_ms=round((time.perf_counter() - started) * 1000, 2),
            )
            return candidate

        cost = _cost(
            usage.get("input_tokens"),
            usage.get("output_tokens"),
            self.input_usd_per_1m,
            self.output_usd_per_1m,
            usage.get("cached_tokens"),
            self.cached_input_usd_per_1m,
        )
        final = abstention(
            category.id,
            "LLM output failed schema/evidence validation after all retries; abstaining.",
            confidence=0.5,
            prompt_version=self.prompt_version,
            model=self.adapter.model,
            attempts=self.max_schema_retries + 1,
            validation_errors=validation_errors[-3:],
            usage=usage,
            estimated_cost_usd=cost,
            text_sha256=text_sha256,
            cached=False,
        )
        self._store(key, final, usage, text_sha256, category.id)
        self._log(
            "llm_failed_closed",
            model=self.adapter.model,
            prompt_version=self.prompt_version,
            text_sha256=text_sha256,
            category_id=category.id,
            text_length=len(text),
            attempts=self.max_schema_retries + 1,
            usage=usage,
            estimated_cost_usd=cost,
            elapsed_ms=round((time.perf_counter() - started) * 1000, 2),
        )
        return final
