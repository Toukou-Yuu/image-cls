from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import ClassVar

import pytest

from image_index.application.config import ProviderProfile
from image_index.application.dto import EmbeddingRequest, ImagePayload, VisionRequest
from image_index.application.provider_errors import ProviderError, ProviderErrorType
from image_index.infrastructure.providers import (
    OpenAICompatibleEmbeddingProvider,
    OpenAICompatibleVisionProvider,
)


class ProviderHandler(BaseHTTPRequestHandler):
    response_body: ClassVar[dict[str, object]] = {}
    response_status = 200
    request_body: ClassVar[dict[str, object]] = {}

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        type(self).request_body = json.loads(self.rfile.read(length))
        body = json.dumps(type(self).response_body).encode()
        self.send_response(type(self).response_status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format: str, *args: object) -> None:
        return


@pytest.fixture
def provider_server() -> tuple[ThreadingHTTPServer, str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), ProviderHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, f"http://127.0.0.1:{server.server_port}/v1"
    finally:
        server.shutdown()
        thread.join(timeout=2)


def test_vision_adapter_sends_image_and_validates_json_schema(
    provider_server: tuple[ThreadingHTTPServer, str],
) -> None:
    _server, base_url = provider_server
    annotation = {
        "themes": ["动物"],
        "scene": "雪地",
        "activities": ["行走"],
        "subject_categories": ["猫"],
        "description": "一只猫在雪地中行走。",
        "confidence": 0.93,
    }
    ProviderHandler.response_body = {"choices": [{"message": {"content": json.dumps(annotation)}}]}
    profile = ProviderProfile(
        base_url=base_url,
        model="vision-model",
        retry_attempts=1,
        endpoint_overrides={"chat_completions": "/chat/completions"},
    )
    result = OpenAICompatibleVisionProvider("local", profile).analyze(
        VisionRequest(
            images=(ImagePayload(b"jpeg", "image/jpeg"),),
            prompt="analyze",
            prompt_version="content-prompt-v1",
            schema_version="content-schema-v1",
        )
    )
    assert result.themes == ("动物",)
    request = ProviderHandler.request_body
    assert request["response_format"]["type"] == "json_schema"  # type: ignore[index]
    content = request["messages"][0]["content"]  # type: ignore[index]
    assert content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_vision_adapter_removes_style_only_themes(
    provider_server: tuple[ThreadingHTTPServer, str],
) -> None:
    _server, base_url = provider_server
    annotation = {
        "themes": ["动漫风格插画", "室内生活"],
        "scene": "洗衣房",
        "activities": ["整理衣物"],
        "subject_categories": ["人物"],
        "description": "人物位于洗衣房。",
        "confidence": 0.9,
    }
    ProviderHandler.response_body = {"choices": [{"message": {"content": json.dumps(annotation)}}]}
    profile = ProviderProfile(base_url=base_url, model="vision-model", retry_attempts=1)
    result = OpenAICompatibleVisionProvider("local", profile).analyze(
        VisionRequest(
            (ImagePayload(b"jpeg", "image/jpeg"),),
            "analyze",
            "content-prompt-v1",
            "content-schema-v1",
        )
    )
    assert result.themes == ("室内生活",)


def test_vision_adapter_accepts_model_name_when_provider_returns_absolute_path(
    provider_server: tuple[ThreadingHTTPServer, str],
) -> None:
    _server, base_url = provider_server
    annotation = {
        "themes": ["室内"],
        "scene": "房间",
        "activities": [],
        "subject_categories": ["家具"],
        "description": "室内场景。",
        "confidence": 0.9,
    }
    returned_model = r"A:\project\llm\models\vision.gguf"
    ProviderHandler.response_body = {
        "model": returned_model,
        "choices": [{"message": {"content": json.dumps(annotation)}}],
    }
    profile = ProviderProfile(
        base_url=base_url,
        model="vision.gguf",
        retry_attempts=1,
    )

    result = OpenAICompatibleVisionProvider("local", profile).analyze(
        VisionRequest(
            (ImagePayload(b"jpeg", "image/jpeg"),),
            "analyze",
            "content-prompt-v1",
            "content-schema-v1",
        )
    )

    assert result.scene == "房间"
    assert ProviderHandler.request_body["model"] == "vision.gguf"


def test_vision_model_mismatch_redacts_provider_path(
    provider_server: tuple[ThreadingHTTPServer, str],
) -> None:
    _server, base_url = provider_server
    annotation = {
        "themes": ["室内"],
        "scene": "房间",
        "activities": [],
        "subject_categories": ["家具"],
        "description": "室内场景。",
        "confidence": 0.9,
    }
    ProviderHandler.response_body = {
        "model": r"A:\private\models\other.gguf",
        "choices": [{"message": {"content": json.dumps(annotation)}}],
    }
    profile = ProviderProfile(base_url=base_url, model="vision.gguf", retry_attempts=1)

    with pytest.raises(ProviderError) as caught:
        OpenAICompatibleVisionProvider("local", profile).analyze(
            VisionRequest(
                (ImagePayload(b"jpeg", "image/jpeg"),),
                "analyze",
                "content-prompt-v1",
                "content-schema-v1",
            )
        )

    assert caught.value.error_type is ProviderErrorType.MODEL_MISMATCH
    assert "other.gguf" in str(caught.value)
    assert r"A:\private" not in str(caught.value)


def test_embedding_adapter_aggregates_and_normalizes_multiple_images(
    provider_server: tuple[ThreadingHTTPServer, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _server, base_url = provider_server
    responses = iter(
        [
            {"model": "embed-model", "data": [{"embedding": [2.0, 0.0]}]},
            {"model": "embed-model", "data": [{"embedding": [0.0, 3.0]}]},
        ]
    )

    def next_response(*_args: object, **_kwargs: object) -> object:
        class Response:
            status_code = 200

            def json(self) -> dict[str, object]:
                return next(responses)

        return Response()

    monkeypatch.setattr("httpx.post", next_response)
    profile = ProviderProfile(
        base_url=base_url,
        model="embed-model",
        expected_dimension=2,
        retry_attempts=1,
    )
    result = OpenAICompatibleEmbeddingProvider("local", profile).embed(
        EmbeddingRequest((ImagePayload(b"one", "image/png"), ImagePayload(b"two", "image/png")))
    )
    assert result.vector == pytest.approx((2**-0.5, 2**-0.5))
    assert result.normalized


def test_embedding_adapter_reports_each_completed_remote_request(
    provider_server: tuple[ThreadingHTTPServer, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _server, base_url = provider_server
    progress: list[tuple[int, int]] = []

    def response(*_args: object, **_kwargs: object) -> object:
        class Response:
            status_code = 200

            def json(self) -> dict[str, object]:
                return {"model": "embed-model", "data": [{"embedding": [1.0, 0.0]}]}

        return Response()

    monkeypatch.setattr("httpx.post", response)
    profile = ProviderProfile(
        base_url=base_url,
        model="embed-model",
        expected_dimension=2,
        retry_attempts=1,
    )
    OpenAICompatibleEmbeddingProvider("local", profile).embed(
        EmbeddingRequest(
            (ImagePayload(b"one", "image/png"), ImagePayload(b"two", "image/png")),
            progress_callback=lambda completed, total: progress.append((completed, total)),
        )
    )

    assert progress == [(1, 2), (2, 2)]


def test_embedding_adapter_rejects_wrong_dimension(
    provider_server: tuple[ThreadingHTTPServer, str],
) -> None:
    _server, base_url = provider_server
    ProviderHandler.response_body = {
        "model": "embed-model",
        "data": [{"embedding": [1.0, 0.0, 0.0]}],
    }
    profile = ProviderProfile(
        base_url=base_url,
        model="embed-model",
        expected_dimension=2,
        retry_attempts=1,
    )
    with pytest.raises(ProviderError) as caught:
        OpenAICompatibleEmbeddingProvider("local", profile).embed(
            EmbeddingRequest((ImagePayload(b"image", "image/png"),))
        )
    assert caught.value.error_type is ProviderErrorType.INVALID_VECTOR


def test_provider_classifies_rate_limit_as_retryable(
    provider_server: tuple[ThreadingHTTPServer, str],
) -> None:
    _server, base_url = provider_server
    ProviderHandler.response_status = 429
    ProviderHandler.response_body = {"error": "busy"}
    profile = ProviderProfile(
        base_url=base_url,
        model="embed-model",
        expected_dimension=2,
        retry_attempts=1,
    )
    try:
        with pytest.raises(ProviderError) as caught:
            OpenAICompatibleEmbeddingProvider("local", profile).embed(
                EmbeddingRequest((ImagePayload(b"image", "image/png"),))
            )
        assert caught.value.error_type is ProviderErrorType.RATE_LIMIT
        assert caught.value.retryable
    finally:
        ProviderHandler.response_status = 200


def test_vision_adapter_rejects_schema_invalid_json(
    provider_server: tuple[ThreadingHTTPServer, str],
) -> None:
    _server, base_url = provider_server
    ProviderHandler.response_body = {"choices": [{"message": {"content": '{"themes": []}'}}]}
    profile = ProviderProfile(base_url=base_url, model="vision-model", retry_attempts=1)
    with pytest.raises(ProviderError) as caught:
        OpenAICompatibleVisionProvider("local", profile).analyze(
            VisionRequest(
                (ImagePayload(b"jpeg", "image/jpeg"),),
                "analyze",
                "content-prompt-v1",
                "content-schema-v1",
            )
        )
    assert caught.value.error_type is ProviderErrorType.INVALID_JSON
    assert not caught.value.retryable
