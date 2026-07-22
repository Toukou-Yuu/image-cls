from __future__ import annotations

import hashlib
import json
import math
import struct
from collections.abc import Iterable, Mapping
from typing import Any

from image_index.application.config import ProviderProfile


def feature_space_key(
    profile: ProviderProfile,
    *,
    prompt_version: str,
    schema_version: str,
    preprocess_version: str,
    dimension: int,
    normalization: str = "l2",
    provider_name: str = "",
) -> str:
    semantic: Mapping[str, Any] = {
        "adapter": "openai_compatible",
        "provider": provider_name,
        "model": profile.model,
        "prompt_version": prompt_version,
        "schema_version": schema_version,
        "input_policy": profile.input_policy,
        "preprocess_version": preprocess_version,
        "dimension": dimension,
        "normalization": normalization,
    }
    digest = hashlib.sha256(
        json.dumps(semantic, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return f"content-{digest[:24]}"


def normalize_vector(values: Iterable[float]) -> tuple[tuple[float, ...], float]:
    vector = tuple(float(value) for value in values)
    if not vector or any(not math.isfinite(value) for value in vector):
        raise ValueError("embedding contains no usable finite values")
    norm = math.sqrt(sum(value * value for value in vector))
    if not math.isfinite(norm) or norm <= 0.0:
        raise ValueError("embedding has zero or invalid norm")
    return tuple(value / norm for value in vector), norm


def aggregate_vectors(vectors: Iterable[Iterable[float]]) -> tuple[float, ...]:
    normalized = [normalize_vector(vector)[0] for vector in vectors]
    if not normalized:
        raise ValueError("at least one embedding is required")
    dimension = len(normalized[0])
    if any(len(vector) != dimension for vector in normalized):
        raise ValueError("embedding dimensions do not match")
    mean = (
        sum(vector[index] for vector in normalized) / len(normalized) for index in range(dimension)
    )
    return normalize_vector(mean)[0]


def encode_float32(vector: Iterable[float]) -> bytes:
    values = tuple(vector)
    return struct.pack(f"<{len(values)}f", *values)


def decode_float32(blob: bytes, dimension: int) -> tuple[float, ...]:
    expected = dimension * 4
    if len(blob) != expected:
        raise ValueError(f"vector blob has {len(blob)} bytes; expected {expected}")
    return tuple(struct.unpack(f"<{dimension}f", blob))
