from __future__ import annotations

import math

import pytest

from image_index.application.config import ProviderProfile
from image_index.application.dto import StoredFeature, VectorRecord
from image_index.application.features import (
    aggregate_vectors,
    encode_float32,
    feature_space_key,
)
from image_index.application.services.search import ExactImageSearchService


class MemoryFeatures:
    def __init__(self, records: list[VectorRecord]) -> None:
        self.records = records

    def list_vectors(self, kind: str, space_key: str) -> list[VectorRecord]:
        return self.records

    def get(self, image_id: str, kind: str, space_key: str) -> StoredFeature | None:
        record = next((item for item in self.records if item.image_id == image_id), None)
        if record is None:
            return None
        return StoredFeature(
            image_id=image_id,
            kind=kind,
            space_key=space_key,
            vector_blob=record.vector_blob,
            dimension=record.dimension,
        )


def test_vector_aggregation_normalizes_each_input_and_mean() -> None:
    vector = aggregate_vectors(((2.0, 0.0), (0.0, 4.0)))
    assert vector == pytest.approx((math.sqrt(0.5), math.sqrt(0.5)))


def test_feature_space_ignores_operational_settings_but_tracks_model() -> None:
    first = ProviderProfile(model="model-a", timeout_seconds=10, api_key="one")
    second = ProviderProfile(model="model-a", timeout_seconds=200, api_key="two")
    changed = ProviderProfile(model="model-b")
    kwargs = {
        "prompt_version": "none",
        "schema_version": "embedding-v1",
        "preprocess_version": "thumb-v1",
        "dimension": 2,
    }
    assert feature_space_key(first, **kwargs) == feature_space_key(second, **kwargs)
    assert feature_space_key(first, **kwargs) != feature_space_key(changed, **kwargs)


def test_exact_search_is_stable_and_excludes_query_image() -> None:
    repository = MemoryFeatures(
        [
            VectorRecord("b", encode_float32((1.0, 0.0)), 2),
            VectorRecord("a", encode_float32((1.0, 0.0)), 2),
            VectorRecord("c", encode_float32((0.0, 1.0)), 2),
        ]
    )
    search = ExactImageSearchService(repository)  # type: ignore[arg-type]
    hits = search.search((1.0, 0.0), "space", top_k=3)
    assert [hit.image_id for hit in hits] == ["a", "b", "c"]
    assert [hit.similarity for hit in hits] == pytest.approx([1.0, 1.0, 0.0])
    by_image = search.search_image("a", "space", top_k=3)
    assert [hit.image_id for hit in by_image] == ["b", "c"]


def test_exact_search_rejects_mixed_dimensions() -> None:
    repository = MemoryFeatures(
        [
            VectorRecord("a", encode_float32((1.0, 0.0)), 2),
            VectorRecord("b", encode_float32((1.0, 0.0, 0.0)), 3),
        ]
    )
    with pytest.raises(ValueError, match="mixed"):
        ExactImageSearchService(repository).search((1.0, 0.0), "space")  # type: ignore[arg-type]
