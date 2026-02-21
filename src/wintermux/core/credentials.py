"""Credentials — keyring integration for secure password storage (ADR-010)."""

from __future__ import annotations

import logging

try:
    import keyring
except ImportError:
    keyring = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

KEYRING_SENTINEL = "keyring"
_SERVICE_NAME = "wintermux"


def get_password(world_name: str, config_password: str) -> str:
    """Retrieve the actual password for a world.

    If config_password is the keyring sentinel, look up from OS keyring.
    Otherwise return config_password as-is (plaintext fallback).
    """
    if config_password == KEYRING_SENTINEL:
        if keyring is None:
            return ""
        try:
            pw = keyring.get_password(_SERVICE_NAME, world_name)
            return pw or ""
        except Exception:
            logger.warning("Failed to read keyring for %s", world_name)
            return ""
    return config_password


def set_password(world_name: str, password: str) -> str:
    """Store password in OS keyring. Returns sentinel on success, plaintext on failure."""
    if keyring is None:
        return password
    try:
        keyring.set_password(_SERVICE_NAME, world_name, password)
        return KEYRING_SENTINEL
    except Exception:
        logger.warning("Failed to write keyring for %s, storing plaintext", world_name)
        return password


def delete_password(world_name: str) -> None:
    """Remove a world's password from the OS keyring."""
    if keyring is None:
        return
    try:
        keyring.delete_password(_SERVICE_NAME, world_name)
    except Exception:
        logger.warning("Failed to delete keyring entry for %s", world_name)


def migrate_plaintext_to_keyring(world_name: str, plaintext_password: str) -> str:
    """Migrate a plaintext password to keyring storage (ADR-010).

    Returns the keyring sentinel on success, original password on failure.
    """
    if not plaintext_password or plaintext_password == KEYRING_SENTINEL:
        return plaintext_password
    return set_password(world_name, plaintext_password)
