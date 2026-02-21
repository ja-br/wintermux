"""Tests for credentials module — keyring integration."""

from unittest.mock import MagicMock, patch

from wintermux.core.credentials import (
    KEYRING_SENTINEL,
    delete_password,
    get_password,
    migrate_plaintext_to_keyring,
    set_password,
)


class TestGetPassword:
    def test_plaintext_returned_directly(self):
        assert get_password("world1", "mypassword") == "mypassword"

    def test_empty_returned_directly(self):
        assert get_password("world1", "") == ""

    def test_sentinel_reads_keyring(self):
        mock_kr = MagicMock()
        mock_kr.get_password.return_value = "secret123"
        with patch("wintermux.core.credentials.keyring", mock_kr):
            result = get_password("world1", KEYRING_SENTINEL)
        assert result == "secret123"
        mock_kr.get_password.assert_called_once_with("wintermux", "world1")

    def test_sentinel_keyring_returns_none(self):
        mock_kr = MagicMock()
        mock_kr.get_password.return_value = None
        with patch("wintermux.core.credentials.keyring", mock_kr):
            result = get_password("world1", KEYRING_SENTINEL)
        assert result == ""

    def test_sentinel_keyring_not_available(self):
        """If keyring is None (not installed), return empty string."""
        with patch("wintermux.core.credentials.keyring", None):
            result = get_password("world1", KEYRING_SENTINEL)
        assert result == ""

    def test_sentinel_keyring_exception(self):
        mock_kr = MagicMock()
        mock_kr.get_password.side_effect = Exception("keyring broken")
        with patch("wintermux.core.credentials.keyring", mock_kr):
            result = get_password("world1", KEYRING_SENTINEL)
        assert result == ""


class TestSetPassword:
    def test_stores_in_keyring(self):
        mock_kr = MagicMock()
        with patch("wintermux.core.credentials.keyring", mock_kr):
            result = set_password("world1", "secret")
        assert result == KEYRING_SENTINEL
        mock_kr.set_password.assert_called_once_with("wintermux", "world1", "secret")

    def test_keyring_failure_returns_plaintext(self):
        mock_kr = MagicMock()
        mock_kr.set_password.side_effect = Exception("keyring broken")
        with patch("wintermux.core.credentials.keyring", mock_kr):
            result = set_password("world1", "secret")
        assert result == "secret"

    def test_keyring_not_available(self):
        with patch("wintermux.core.credentials.keyring", None):
            result = set_password("world1", "secret")
        assert result == "secret"


class TestDeletePassword:
    def test_deletes_from_keyring(self):
        mock_kr = MagicMock()
        with patch("wintermux.core.credentials.keyring", mock_kr):
            delete_password("world1")
        mock_kr.delete_password.assert_called_once_with("wintermux", "world1")

    def test_delete_failure_silent(self):
        mock_kr = MagicMock()
        mock_kr.delete_password.side_effect = Exception("not found")
        with patch("wintermux.core.credentials.keyring", mock_kr):
            delete_password("world1")  # Should not raise

    def test_delete_keyring_not_available(self):
        with patch("wintermux.core.credentials.keyring", None):
            delete_password("world1")  # Should not raise


class TestMigratePlaintextToKeyring:
    def test_empty_password_noop(self):
        assert migrate_plaintext_to_keyring("w", "") == ""

    def test_sentinel_noop(self):
        assert migrate_plaintext_to_keyring("w", KEYRING_SENTINEL) == KEYRING_SENTINEL

    def test_migration_success(self):
        mock_kr = MagicMock()
        with patch("wintermux.core.credentials.keyring", mock_kr):
            result = migrate_plaintext_to_keyring("world1", "plaintext_pw")
        assert result == KEYRING_SENTINEL
        mock_kr.set_password.assert_called_once_with("wintermux", "world1", "plaintext_pw")

    def test_migration_failure_returns_original(self):
        mock_kr = MagicMock()
        mock_kr.set_password.side_effect = Exception("no keyring backend")
        with patch("wintermux.core.credentials.keyring", mock_kr):
            result = migrate_plaintext_to_keyring("world1", "plaintext_pw")
        assert result == "plaintext_pw"
