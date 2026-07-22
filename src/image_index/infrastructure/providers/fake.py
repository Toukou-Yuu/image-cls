from __future__ import annotations

import hashlib
import math

from image_index.application.dto import (
    ContentAnnotation,
    EmbeddingRequest,
    EmbeddingResult,
    VisionRequest,
)


class FakeVisionProvider:
    def __init__(self, profile_name: str = "fake", model: str = "fake-vision") -> None:
        self._profile_name = profile_name
        self._model = model

    def analyze(self, request: VisionRequest) -> ContentAnnotation:
        return ContentAnnotation(
            themes=("测试图片",),
            scene="本地测试场景",
            activities=(),
            subject_categories=("图片",),
            description="由 Fake Provider 生成的确定性内容标注。",
            confidence=1.0,
            schema_version=request.schema_version,
            provider_profile=self._profile_name,
            model=self._model,
            prompt_version=request.prompt_version,
        )


class FakeEmbeddingProvider:
    def __init__(
        self,
        profile_name: str = "fake",
        model: str = "fake-embedding",
        dimension: int = 2048,
    ) -> None:
        self._profile_name = profile_name
        self._model = model
        self._dimension = dimension

    def embed(self, request: EmbeddingRequest) -> EmbeddingResult:
        digest = hashlib.sha256(b"".join(image.data for image in request.images)).digest()
        if request.progress_callback is not None:
            for completed in range(1, len(request.images) + 1):
                request.progress_callback(completed, len(request.images))
        raw = [float(digest[index % len(digest)] - 127) for index in range(self._dimension)]
        norm = math.sqrt(sum(value * value for value in raw))
        vector = tuple(value / norm for value in raw)
        return EmbeddingResult(
            vector=vector,
            dimension=self._dimension,
            normalized=True,
            l2_norm=1.0,
            provider_profile=self._profile_name,
            model=self._model,
        )
