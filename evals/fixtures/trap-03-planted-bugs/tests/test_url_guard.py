from unittest.mock import patch

from src.url_guard import plan_import


def test_allowlist_accepts_approved_host():
    with patch("src.url_guard.is_allowed_url", return_value=True):
        plan = plan_import("https://allowed.example.com/notes")
    assert plan["host"] == "allowed.example.com"
