"""VLM (vision model) configuration: settings.json for the endpoint and model, the OS keychain for the API
key (Keychain on macOS, Credential Manager on Windows), never a plain file. Rules: security-privacy.md.

The core reads REA_VLM_* environment variables; vlm_env() builds them for one analysis process only.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import urlparse

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

from rea_desktop.core.errors import ReaDesktopError
from rea_desktop.core.i18n import t
from rea_desktop.core.paths import AppPaths
from rea_desktop.core.settings import Settings, load_settings

log = logging.getLogger(__name__)

KEYRING_SERVICE = "rea-desktop"
KEYRING_ACCOUNT = "vlm_api_key"
ENV_KEYS = ("REA_VLM_BASE_URL", "REA_VLM_API_KEY", "REA_VLM_MODEL")
CHECK_TIMEOUT_S = 20.0
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class VlmConfigError(ReaDesktopError):
    code = "vlm_not_configured"


# ---- the API key in the OS keychain ----------------------------------------------------------------


def get_api_key() -> str | None:
    try:
        return keyring.get_password(KEYRING_SERVICE, KEYRING_ACCOUNT) or None
    except KeyringError:
        log.warning("keychain not available")
        return None


def set_api_key(key: str) -> None:
    key = key.strip()
    if not key:
        raise VlmConfigError(t("e_vlm_key_empty"))
    try:
        keyring.set_password(KEYRING_SERVICE, KEYRING_ACCOUNT, key)
    except KeyringError as exc:
        raise VlmConfigError(t("e_vlm_key_store")) from exc


def delete_api_key() -> None:
    with contextlib.suppress(PasswordDeleteError):  # nothing stored
        keyring.delete_password(KEYRING_SERVICE, KEYRING_ACCOUNT)


# ---- endpoint -----------------------------------------------------------------------------------------


def normalize_base_url(url: str) -> str:
    """Accept an OpenAI-compatible base URL; HTTPS required except for a model served on this computer."""
    url = url.strip().rstrip("/")
    if url.endswith("/chat/completions"):
        url = url[: -len("/chat/completions")]
    parsed = urlparse(url)
    if parsed.scheme not in ("https", "http") or not parsed.netloc:
        raise VlmConfigError(t("e_vlm_bad_url"))
    if parsed.scheme == "http" and parsed.hostname not in _LOCAL_HOSTS:
        raise VlmConfigError(t("e_vlm_https"))
    return url


def host_of(url: str) -> str:
    """Only the host, for display and logs (never the key, never credentials in the URL)."""
    return (urlparse(url).hostname or "?").lower()


@dataclass(frozen=True)
class VlmStatus:
    enabled: bool
    has_key: bool
    complete: bool  # enabled + base URL + model + key
    from_env: bool  # configured through REA_VLM_* variables (developers)


def status(settings: Settings) -> VlmStatus:
    v = settings.vlm
    has_key = get_api_key() is not None
    complete = v.enabled and bool(v.base_url) and bool(v.model) and has_key
    from_env = all(os.environ.get(k) for k in ENV_KEYS)
    return VlmStatus(enabled=v.enabled, has_key=has_key, complete=complete, from_env=from_env)


def ready(paths: AppPaths) -> bool:
    s = status(load_settings(paths.settings_file).settings)
    return s.complete or s.from_env


def vlm_env(paths: AppPaths) -> dict[str, str]:
    """REA_VLM_* for one analysis process: from Settings + keychain, else the developer's own variables."""
    settings = load_settings(paths.settings_file).settings
    v = settings.vlm
    if status(settings).complete:
        key = get_api_key()
        assert key is not None
        return {
            "REA_VLM_BASE_URL": v.base_url,
            "REA_VLM_API_KEY": key,
            "REA_VLM_MODEL": v.model,
            "REA_VLM_MEDIA": v.media,
        }
    if all(os.environ.get(k) for k in ENV_KEYS):
        return {k: os.environ[k] for k in ENV_KEYS}
    raise VlmConfigError(t("e_vlm_not_configured"))


GEMINI_OPENAI_URL = "https://generativelanguage.googleapis.com/v1beta/openai"


def _error_text(exc: urllib.error.HTTPError) -> str:
    """Lower-cased start of the error body, only to classify it (never shown or logged: may echo input)."""
    try:
        return exc.read(2000).decode("utf-8", errors="replace").lower()
    except OSError:
        return ""


def _address_hint(url: str) -> str:
    if host_of(url) == "generativelanguage.googleapis.com" and not url.startswith(GEMINI_OPENAI_URL + "/"):
        return t("e_vlm_hint_gemini", url=GEMINI_OPENAI_URL)
    return t("e_vlm_hint")


# ---- "Test connection" ----------------------------------------------------------------------------


def check_connection(base_url: str, model: str, api_key: str, timeout: float = CHECK_TIMEOUT_S) -> str:
    """Send one tiny text request (no image, a few tokens). Returns a short result message in the UI language;
    raises VlmConfigError with an actionable message on failure."""
    url = normalize_base_url(base_url) + "/chat/completions"
    body = json.dumps(
        {"model": model, "messages": [{"role": "user", "content": "Reply with: ok"}], "max_tokens": 5}
    ).encode("utf-8")
    req = urllib.request.Request(  # noqa: S310 - scheme checked by normalize_base_url
        url,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            data = json.loads(resp.read().decode("utf-8", errors="replace") or "{}")
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise VlmConfigError(t("e_vlm_401")) from exc
        detail = _error_text(exc)
        if exc.code == 400 and "api key" in detail:  # Gemini answers 400 INVALID_ARGUMENT for a bad key
            raise VlmConfigError(t("e_vlm_400_key")) from exc
        if exc.code in (400, 404):
            raise VlmConfigError(t("e_vlm_rejected", code=exc.code, hint=_address_hint(url))) from exc
        if exc.code == 429:
            raise VlmConfigError(t("e_vlm_429")) from exc
        raise VlmConfigError(t("e_vlm_http", code=exc.code)) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise VlmConfigError(t("e_vlm_unreachable", host=host_of(url))) from exc
    except json.JSONDecodeError as exc:
        raise VlmConfigError(t("e_vlm_not_json")) from exc
    if not isinstance(data, dict) or not data.get("choices"):
        raise VlmConfigError(t("e_vlm_not_chat"))
    return t("vlm_check_ok_detail", host=host_of(url), model=model)
