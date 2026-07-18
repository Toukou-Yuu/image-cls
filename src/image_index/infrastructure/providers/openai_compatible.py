from __future__ import annotations

from time import perf_counter

import httpx

from image_index.application.config import ProviderProfile
from image_index.application.dto import ProviderHealth


class OpenAICompatibleProbe:
    """Minimal transport probe; classification requests are intentionally phase 1 work."""

    def __init__(self, profile: ProviderProfile) -> None:
        self.profile = profile

    def check(self) -> ProviderHealth:
        if self.profile.protocol == "fake":
            return ProviderHealth(ok=True, message="FAKE PROVIDER READY", latency_ms=0.0)
        url = self.profile.base_url.rstrip("/") + self.profile.endpoint_overrides.get(
            "models", "/models"
        )
        headers = dict(self.profile.extra_headers)
        if self.profile.api_key:
            headers["Authorization"] = f"Bearer {self.profile.api_key}"
        started = perf_counter()
        try:
            response = httpx.get(url, headers=headers, timeout=self.profile.timeout_seconds)
            response.raise_for_status()
        except httpx.TimeoutException:
            return ProviderHealth(ok=False, message="请求超时")
        except httpx.HTTPStatusError as error:
            return ProviderHealth(ok=False, message=f"HTTP {error.response.status_code}")
        except httpx.HTTPError:
            return ProviderHealth(ok=False, message="无法连接 Provider")
        return ProviderHealth(
            ok=True,
            message="连接成功",
            latency_ms=(perf_counter() - started) * 1000,
        )
