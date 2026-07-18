from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from image_index.application.config import ProviderProfile
from image_index.infrastructure.providers import OpenAICompatibleProbe


class Handler(BaseHTTPRequestHandler):
    authorization = ""

    def do_GET(self) -> None:
        type(self).authorization = self.headers.get("Authorization", "")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"data": []}')

    def log_message(self, _format: str, *args: object) -> None:
        return


def test_openai_compatible_probe_uses_models_endpoint() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        profile = ProviderProfile(
            protocol="openai_compatible",
            base_url=f"http://127.0.0.1:{server.server_port}/v1",
            api_key="local-secret",
            model="demo",
        )
        result = OpenAICompatibleProbe(profile).check()
        assert result.ok
        assert Handler.authorization == "Bearer local-secret"
    finally:
        server.shutdown()
        thread.join(timeout=2)


def test_fake_provider_never_performs_network_io() -> None:
    result = OpenAICompatibleProbe(ProviderProfile(protocol="fake", model="fake")).check()
    assert result.ok
    assert result.latency_ms == 0.0
