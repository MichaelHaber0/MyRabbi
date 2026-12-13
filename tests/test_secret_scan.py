"""The secret scanner itself is tested so that 'no secrets found' means something."""

from __future__ import annotations

import pytest
from scripts.scan_secrets import scan_text

# Fake tokens are assembled at runtime so this file does not itself contain token literals.
FAKES = {
    "github-token": "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8",
    "aws-access-key": "AKIA" + "ABCDEFGHIJKLMNOP",
    "private-key-block": "-----BEGIN " + "RSA PRIVATE KEY-----",
    "groq-key": "gsk_" + "A1b2C3d4E5f6G7h8I9j0K1l2",
    "openai-style-key": "sk-" + "proj_abcdefghijklmnopqrstuv12345",
    "google-api-key": "AIza" + "SyA-1234567890abcdefghijklmnopqrstu",
}


@pytest.mark.parametrize(("name", "fake"), FAKES.items())
def test_known_token_shapes_are_detected(name: str, fake: str) -> None:
    findings = scan_text(f"x = '{fake}'\n")
    assert any(name in f for f in findings), (name, findings)


def test_high_entropy_assignment_is_detected() -> None:
    value = "Zr8Qw3Lk9X" + "v2Pm7Td4Hn6Bs1Yc5Jf0Ug"
    assert scan_text(f'API_KEY = "{value}"')


def test_ordinary_code_and_empty_example_values_pass() -> None:
    assert scan_text("MYRABBI_USER_ID_PEPPER=\nbudget = 0\nsecret_name = 'pepper'\n") == []


def test_allow_marker_suppresses_a_vetted_line() -> None:
    value = "Zr8Qw3Lk9X" + "v2Pm7Td4Hn6Bs1Yc5Jf0Ug"
    assert scan_text(f'token = "{value}"  # secret-scan: allow') == []
