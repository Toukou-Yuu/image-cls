from __future__ import annotations

import threading

import numpy as np

from image_index.application.dto import SearchHit
from image_index.application.features import decode_float32, normalize_vector
from image_index.application.ports import FeatureRepository


class ExactImageSearchService:
    def __init__(self, repository: FeatureRepository, *, kind: str = "content_embedding") -> None:
        self._repository = repository
        self._kind = kind
        self._lock = threading.Lock()
        self._space_key = ""
        self._ids: tuple[str, ...] = ()
        self._matrix = np.empty((0, 0), dtype=np.float32)
        self._dirty = True

    def invalidate(self) -> None:
        with self._lock:
            self._dirty = True

    def _rebuild(self, space_key: str) -> None:
        records = self._repository.list_vectors(self._kind, space_key)
        if not records:
            ids: tuple[str, ...] = ()
            matrix = np.empty((0, 0), dtype=np.float32)
        else:
            dimension = records[0].dimension
            if dimension <= 0 or any(record.dimension != dimension for record in records):
                raise ValueError("feature space contains mixed embedding dimensions")
            ids = tuple(record.image_id for record in records)
            matrix = np.asarray(
                [decode_float32(record.vector_blob, dimension) for record in records],
                dtype=np.float32,
            )
            norms = np.linalg.norm(matrix, axis=1, keepdims=True)
            if np.any(~np.isfinite(norms)) or np.any(norms <= 0):
                raise ValueError("feature space contains invalid vectors")
            matrix = np.ascontiguousarray(matrix / norms, dtype=np.float32)
            matrix.setflags(write=False)
        with self._lock:
            self._space_key = space_key
            self._ids = ids
            self._matrix = matrix
            self._dirty = False

    def search(
        self,
        vector: tuple[float, ...],
        space_key: str,
        *,
        top_k: int = 50,
        exclude_image_id: str | None = None,
    ) -> list[SearchHit]:
        with self._lock:
            rebuild = self._dirty or self._space_key != space_key
        if rebuild:
            self._rebuild(space_key)
        normalized, _ = normalize_vector(vector)
        query = np.asarray(normalized, dtype=np.float32)
        with self._lock:
            ids = self._ids
            matrix = self._matrix
        if matrix.size == 0:
            return []
        if query.shape != (matrix.shape[1],):
            raise ValueError("query dimension does not match feature space")
        scores = matrix @ query
        ranked = sorted(
            (
                (float(scores[index]), image_id)
                for index, image_id in enumerate(ids)
                if image_id != exclude_image_id
            ),
            key=lambda item: (-item[0], item[1]),
        )[: max(0, top_k)]
        return [SearchHit(image_id=image_id, similarity=score) for score, image_id in ranked]

    def search_image(self, image_id: str, space_key: str, *, top_k: int = 50) -> list[SearchHit]:
        feature = self._repository.get(image_id, self._kind, space_key)
        if feature is None or feature.vector_blob is None or feature.dimension is None:
            raise KeyError(image_id)
        vector = decode_float32(feature.vector_blob, feature.dimension)
        return self.search(
            vector,
            space_key,
            top_k=top_k,
            exclude_image_id=image_id,
        )
