from pydantic import JsonValue

from accord_api.domain.redaction import redact


def test_redacts_sensitive_keys_and_contact_details_recursively() -> None:
    details: dict[str, JsonValue] = {
        "Authorization": "Bearer test-credential",
        "headers": {
            "sessionToken": "test-token",
            "api_key": "test-key",
            "password": "test-password",
            "clientSecret": "test-secret",
        },
        "audio_chunk": [1, 2],
        "notes": ["Call +91 98765 43210 or email tech@example.com", "Call (415) 555-0132"],
        "amount_minor": 180000,
        "meeting_date": "2026-12-07",
    }
    assert redact(details) == {
        "Authorization": "[REDACTED]",
        "headers": {
            "sessionToken": "[REDACTED]",
            "api_key": "[REDACTED]",
            "password": "[REDACTED]",
            "clientSecret": "[REDACTED]",
        },
        "audio_chunk": "[REDACTED]",
        "notes": ["Call [REDACTED] or email [REDACTED]", "Call [REDACTED]"],
        "amount_minor": 180000,
        "meeting_date": "2026-12-07",
    }
    assert details["Authorization"] == "Bearer test-credential"
