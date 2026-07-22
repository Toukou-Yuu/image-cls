from __future__ import annotations

import base64
import json
import math
import ntpath
import threading
import time
from importlib.resources import files
from time import perf_counter
from typing import Any, cast

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pyrate_limiter import Duration, Limiter, Rate
from tenacity import Retrying, retry_if_exception, stop_after_attempt, wait_exponential

from image_index.application.config import ProviderProfile
from image_index.application.dto import (
    ContentAnnotation,
    EmbeddingRequest,
    EmbeddingResult,
    ImagePayload,
    ProviderHealth,
    VisionRequest,
)
from image_index.application.features import aggregate_vectors, normalize_vector
from image_index.application.provider_errors import ProviderError, ProviderErrorType


class _AnnotationPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    themes: list[str] = Field(min_length=1, max_length=12)
    scene: str = Field(min_length=1, max_length=240)
    activities: list[str] = Field(default_factory=list, max_length=12)
    subject_categories: list[str] = Field(default_factory=list, max_length=12)
    description: str = Field(min_length=1, max_length=1000)
    confidence: float = Field(ge=0.0, le=1.0)


CONTENT_JSON_SCHEMA = cast(
    dict[str, Any],
    json.loads(
        files("image_index.prompts").joinpath("content-schema-v1.json").read_text(encoding="utf-8")
    ),
)
STYLE_THEME_MARKERS = ("风格", "画风", "笔触", "渲染方式", "摄影器材", "审美")


def _headers(profile: ProviderProfile) -> dict[str, str]:
    headers = dict(profile.extra_headers)
    if profile.api_key:
        headers["Authorization"] = f"Bearer {profile.api_key}"
    return headers


def _model_identity_matches(configured: str, returned: object) -> bool:
    if not isinstance(returned, str):
        return False
    if returned == configured:
        return True
    path_markers = ("\\", "/", ":")
    if not any(marker in configured or marker in returned for marker in path_markers):
        return False
    configured_path = ntpath.normcase(ntpath.normpath(configured.replace("/", "\\")))
    returned_path = ntpath.normcase(ntpath.normpath(returned.replace("/", "\\")))
    if configured_path == returned_path:
        return True
    configured_has_path = any(marker in configured for marker in path_markers)
    returned_is_absolute = ntpath.isabs(returned_path) or returned.startswith("/")
    return (
        not configured_has_path
        and returned_is_absolute
        and ntpath.normcase(ntpath.basename(configured_path))
        == ntpath.normcase(ntpath.basename(returned_path))
    )


def _model_name(value: object) -> str:
    if not isinstance(value, str):
        return "<invalid>"
    return ntpath.basename(value.replace("/", "\\")) or value


def _data_url(image: ImagePayload) -> str:
    encoded = base64.b64encode(image.data).decode("ascii")
    return f"data:{image.media_type};base64,{encoded}"


class _RequestGate:
    def __init__(self, profile: ProviderProfile) -> None:
        self._profile = profile
        self._semaphore = threading.BoundedSemaphore(profile.max_concurrency)
        self._lock = threading.Lock()
        self._limiter = (
            Limiter(Rate(profile.requests_per_minute, Duration.MINUTE))
            if profile.requests_per_minute
            else None
        )
        self._failures = 0
        self._opened_at: float | None = None

    def enter(self) -> None:
        now = time.monotonic()
        with self._lock:
            if self._opened_at is not None:
                if now - self._opened_at < self._profile.circuit_breaker_cooldown_seconds:
                    raise ProviderError(
                        ProviderErrorType.CIRCUIT_OPEN,
                        "Provider circuit breaker is open",
                        retryable=True,
                    )
                self._opened_at = None
                self._failures = 0
        if self._limiter is not None:
            acquired = self._limiter.try_acquire("provider", blocking=False)
            if acquired is not True:
                raise ProviderError(
                    ProviderErrorType.RATE_LIMIT,
                    "Provider client rate limit reached",
                    retryable=True,
                )
        self._semaphore.acquire()

    def leave(self, error: ProviderError | None) -> None:
        with self._lock:
            if error is None:
                self._failures = 0
            elif error.retryable:
                self._failures += 1
                if self._failures >= self._profile.circuit_breaker_threshold:
                    self._opened_at = time.monotonic()
        self._semaphore.release()


class _OpenAIClient:
    def __init__(self, profile: ProviderProfile) -> None:
        self.profile = profile
        self._gate = _RequestGate(profile)

    def _url(self, endpoint: str, default: str) -> str:
        return self.profile.base_url.rstrip("/") + self.profile.endpoint_overrides.get(
            endpoint, default
        )

    def post(self, endpoint: str, default: str, payload: dict[str, Any]) -> dict[str, Any]:
        def request_once() -> dict[str, Any]:
            entered = False
            try:
                self._gate.enter()
                entered = True
                response = httpx.post(
                    self._url(endpoint, default),
                    headers=_headers(self.profile),
                    json=payload,
                    timeout=self.profile.timeout_seconds,
                )
                if response.status_code == 429:
                    raise ProviderError(
                        ProviderErrorType.RATE_LIMIT, "Provider rate limited", retryable=True
                    )
                if response.status_code >= 500:
                    raise ProviderError(
                        ProviderErrorType.SERVER_ERROR,
                        f"Provider returned HTTP {response.status_code}",
                        retryable=True,
                    )
                if response.status_code >= 400:
                    lowered = response.text.casefold()
                    if response.status_code in {400, 422} and any(
                        marker in lowered
                        for marker in ("image", "vision", "multimodal", "modality", "unsupported")
                    ):
                        raise ProviderError(
                            ProviderErrorType.CAPABILITY_ERROR,
                            "Provider does not accept the configured image request",
                            retryable=False,
                        )
                    raise ProviderError(
                        ProviderErrorType.AUTH_OR_CONFIG,
                        f"Provider returned HTTP {response.status_code}",
                        retryable=False,
                    )
                try:
                    body = response.json()
                except (ValueError, json.JSONDecodeError) as error:
                    raise ProviderError(
                        ProviderErrorType.INVALID_JSON,
                        "Provider returned invalid JSON",
                        retryable=False,
                    ) from error
                if not isinstance(body, dict):
                    raise ProviderError(
                        ProviderErrorType.INVALID_JSON,
                        "Provider response must be an object",
                        retryable=False,
                    )
                self._gate.leave(None)
                return cast(dict[str, Any], body)
            except httpx.TimeoutException as error:
                mapped = ProviderError(
                    ProviderErrorType.TIMEOUT, "Provider request timed out", retryable=True
                )
                if entered:
                    self._gate.leave(mapped)
                raise mapped from error
            except httpx.HTTPError as error:
                mapped = ProviderError(
                    ProviderErrorType.UNREACHABLE, "Unable to connect to Provider", retryable=True
                )
                if entered:
                    self._gate.leave(mapped)
                raise mapped from error
            except ProviderError as error:
                if entered:
                    self._gate.leave(error)
                raise

        retrying = Retrying(
            stop=stop_after_attempt(self.profile.retry_attempts),
            wait=wait_exponential(multiplier=0.25, min=0.25, max=4.0),
            retry=retry_if_exception(
                lambda error: isinstance(error, ProviderError) and error.retryable
            ),
            reraise=True,
        )
        return retrying(request_once)


class OpenAICompatibleProbe:
    """Transport probe shared by all OpenAI-compatible profiles."""

    def __init__(self, profile: ProviderProfile) -> None:
        self.profile = profile

    def check(self) -> ProviderHealth:
        url = self.profile.base_url.rstrip("/") + self.profile.endpoint_overrides.get(
            "models", "/models"
        )
        started = perf_counter()
        try:
            response = httpx.get(
                url, headers=_headers(self.profile), timeout=self.profile.timeout_seconds
            )
            response.raise_for_status()
        except httpx.TimeoutException:
            return ProviderHealth(ok=False, message="请求超时")
        except httpx.HTTPStatusError as error:
            return ProviderHealth(ok=False, message=f"HTTP {error.response.status_code}")
        except httpx.HTTPError:
            return ProviderHealth(ok=False, message="无法连接 Provider")
        return ProviderHealth(
            ok=True, message="连接成功", latency_ms=(perf_counter() - started) * 1000
        )


class OpenAICompatibleVisionProvider:
    def __init__(self, profile_name: str, profile: ProviderProfile) -> None:
        self._profile_name = profile_name
        self._client = _OpenAIClient(profile)
        self.profile = profile

    def analyze(self, request: VisionRequest) -> ContentAnnotation:
        content: list[dict[str, Any]] = [{"type": "text", "text": request.prompt}]
        content.extend(
            {"type": "image_url", "image_url": {"url": _data_url(image)}}
            for image in request.images
        )
        body = self._client.post(
            "chat_completions",
            "/chat/completions",
            {
                "model": self.profile.model,
                "messages": [{"role": "user", "content": content}],
                "temperature": 0,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": request.schema_version,
                        "strict": True,
                        "schema": CONTENT_JSON_SCHEMA,
                    },
                },
            },
        )
        try:
            choice = body["choices"][0]
            message = choice["message"]
            if message.get("refusal") or choice.get("finish_reason") == "content_filter":
                raise ProviderError(
                    ProviderErrorType.CONTENT_REFUSAL,
                    "Vision Provider refused the image",
                    retryable=False,
                )
            raw = message["content"]
            parsed = _AnnotationPayload.model_validate_json(raw)
        except ProviderError:
            raise
        except (KeyError, IndexError, TypeError, ValidationError, ValueError) as error:
            raise ProviderError(
                ProviderErrorType.INVALID_JSON,
                "Vision Provider response did not match the content schema",
                retryable=False,
            ) from error
        response_model = body.get("model")
        if response_model and not _model_identity_matches(self.profile.model, response_model):
            raise ProviderError(
                ProviderErrorType.MODEL_MISMATCH,
                f"Vision response model {_model_name(response_model)!r} does not match "
                f"configured model {_model_name(self.profile.model)!r}",
                retryable=False,
            )
        themes = tuple(
            theme
            for theme in parsed.themes
            if not any(marker in theme.casefold() for marker in STYLE_THEME_MARKERS)
        )
        if not themes:
            themes = tuple(parsed.subject_categories[:3]) or (parsed.scene,)
        return ContentAnnotation(
            themes=themes,
            scene=parsed.scene,
            activities=tuple(parsed.activities),
            subject_categories=tuple(parsed.subject_categories),
            description=parsed.description,
            confidence=parsed.confidence,
            schema_version=request.schema_version,
            provider_profile=self._profile_name,
            model=self.profile.model,
            prompt_version=request.prompt_version,
        )


class OpenAICompatibleEmbeddingProvider:
    def __init__(self, profile_name: str, profile: ProviderProfile) -> None:
        self._profile_name = profile_name
        self._client = _OpenAIClient(profile)
        self.profile = profile

    def _embed_one(self, image: ImagePayload) -> tuple[float, ...]:
        body = self._client.post(
            "embeddings",
            "/embeddings",
            {
                "model": self.profile.model,
                "messages": [
                    {
                        "role": "user",
                        "content": [{"type": "image_url", "image_url": {"url": _data_url(image)}}],
                    }
                ],
                "encoding_format": "float",
            },
        )
        try:
            raw_vector: object = body["data"][0]["embedding"]
            response_model = body.get("model")
        except (KeyError, IndexError, TypeError) as error:
            raise ProviderError(
                ProviderErrorType.INVALID_VECTOR,
                "Embedding response has no vector",
                retryable=False,
            ) from error
        if response_model and not _model_identity_matches(self.profile.model, response_model):
            raise ProviderError(
                ProviderErrorType.MODEL_MISMATCH,
                f"Embedding response model {_model_name(response_model)!r} does not match "
                f"configured model {_model_name(self.profile.model)!r}",
                retryable=False,
            )
        if not isinstance(raw_vector, list):
            raise ProviderError(
                ProviderErrorType.INVALID_VECTOR, "Embedding is not an array", retryable=False
            )
        object_values = cast(list[object], raw_vector)
        if any(not isinstance(value, (int, float)) for value in object_values):
            raise ProviderError(
                ProviderErrorType.INVALID_VECTOR,
                "Embedding contains non-numeric values",
                retryable=False,
            )
        try:
            vector = [float(value) for value in cast(list[int | float], object_values)]
        except (TypeError, ValueError) as error:
            raise ProviderError(
                ProviderErrorType.INVALID_VECTOR,
                "Embedding contains non-numeric values",
                retryable=False,
            ) from error
        expected = self.profile.expected_dimension
        if expected is not None and len(vector) != expected:
            raise ProviderError(
                ProviderErrorType.INVALID_VECTOR,
                f"Embedding dimension {len(vector)} does not match {expected}",
                retryable=False,
            )
        try:
            normalized, _norm = normalize_vector(vector)
        except (TypeError, ValueError) as error:
            raise ProviderError(
                ProviderErrorType.INVALID_VECTOR,
                "Embedding contains invalid values",
                retryable=False,
            ) from error
        return normalized

    def embed(self, request: EmbeddingRequest) -> EmbeddingResult:
        try:
            vectors: list[tuple[float, ...]] = []
            total = len(request.images)
            for completed, image in enumerate(request.images, start=1):
                vectors.append(self._embed_one(image))
                if request.progress_callback is not None:
                    request.progress_callback(completed, total)
            vector = aggregate_vectors(vectors)
        except ValueError as error:
            raise ProviderError(
                ProviderErrorType.INVALID_VECTOR, str(error), retryable=False
            ) from error
        norm = math.sqrt(sum(value * value for value in vector))
        return EmbeddingResult(
            vector=vector,
            dimension=len(vector),
            normalized=abs(norm - 1.0) <= self.profile.normalization_tolerance,
            l2_norm=norm,
            provider_profile=self._profile_name,
            model=self.profile.model,
        )
