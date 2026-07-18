from image_index.infrastructure.logging_setup import redact_text


def test_redaction_removes_secrets_and_absolute_paths() -> None:
    source = r'Authorization: Bearer secret-token api_key="abc123" C:\private\image.png'
    redacted = redact_text(source)
    assert "secret-token" not in redacted
    assert "abc123" not in redacted
    assert "private" not in redacted
    assert "<redacted>" in redacted
    assert "<redacted-path>" in redacted
