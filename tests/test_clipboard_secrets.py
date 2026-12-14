"""Tests for clipboard secret redaction + write length cap (routes_media)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_media


def test_redact_sk_key():
    out = routes_media._redact_secrets("key is sk-proj-abcdefghijklmnopqrstuvwxyz1234567890")
    assert out == "key is sk-[REDACTED]"


def test_redact_github_pat():
    assert "ghp_[REDACTED]" in routes_media._redact_secrets("token ghp_" + "A" * 40)


def test_redact_jwt():
    jwt = ("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0."
           "dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U")
    assert routes_media._redact_secrets(jwt) == "[REDACTED JWT]"


def test_redact_private_key():
    key = "-----BEGIN RSA PRIVATE KEY-----\nMIIEpAIBAAKCAQEA...\n-----END RSA PRIVATE KEY-----"
    assert routes_media._redact_secrets(key) == "[REDACTED PRIVATE KEY]"


def test_redact_aws_key():
    assert "AKIA[REDACTED]" in routes_media._redact_secrets("AKIAIOSFODNN7EXAMPLE")


def test_redact_plain_text_unchanged():
    assert routes_media._redact_secrets("hello world, nothing secret here") == \
        "hello world, nothing secret here"


def test_redact_non_string():
    assert routes_media._redact_secrets(None) is None
    assert routes_media._redact_secrets(123) == 123
