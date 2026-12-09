from __future__ import annotations

import pytest

from rea_desktop.core import vlm
from rea_desktop.core.paths import AppPaths
from rea_desktop.core.settings import Settings, load_settings, save_settings
from tests.conftest import MemoryKeyring
from tests.fake_vlm import fake_vlm


def _configure(paths: AppPaths, enabled: bool = True, base: str = "https://api.example.com/v1") -> None:
    s = Settings()
    s.vlm.enabled = enabled
    s.vlm.base_url = base
    s.vlm.model = "vision-1"
    save_settings(paths.settings_file, s)


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        (
            "https://generativelanguage.googleapis.com/v1beta/openai/",
            "https://generativelanguage.googleapis.com/v1beta/openai",
        ),
        ("https://api.example.com/v1/chat/completions", "https://api.example.com/v1"),
        ("http://localhost:11434/v1", "http://localhost:11434/v1"),
        ("http://127.0.0.1:8000/v1", "http://127.0.0.1:8000/v1"),
    ],
)
def test_base_url_normalized(given: str, expected: str) -> None:
    assert vlm.normalize_base_url(given) == expected


@pytest.mark.parametrize(
    "bad", ["", "ftp://x.com", "api.example.com", "http://api.example.com/v1", "https://"]
)
def test_bad_base_urls_rejected(bad: str) -> None:
    with pytest.raises(vlm.VlmConfigError):
        vlm.normalize_base_url(bad)


def test_key_lives_only_in_the_keychain(tmp_paths: AppPaths, memory_keyring: MemoryKeyring) -> None:
    assert vlm.get_api_key() is None
    vlm.set_api_key("  sk-secret  ")
    assert memory_keyring.items == {(vlm.KEYRING_SERVICE, vlm.KEYRING_ACCOUNT): "sk-secret"}
    _configure(tmp_paths)
    assert "sk-secret" not in tmp_paths.settings_file.read_text(encoding="utf-8")
    vlm.delete_api_key()
    vlm.delete_api_key()  # deleting twice is fine
    assert vlm.get_api_key() is None
    with pytest.raises(vlm.VlmConfigError):
        vlm.set_api_key("   ")


def test_ready_needs_enabled_fields_and_key(tmp_paths: AppPaths) -> None:
    assert not vlm.ready(tmp_paths)
    _configure(tmp_paths)
    assert not vlm.ready(tmp_paths)  # no key yet
    vlm.set_api_key("sk")
    assert vlm.ready(tmp_paths)
    _configure(tmp_paths, enabled=False)
    assert not vlm.ready(tmp_paths)


def test_env_for_one_job(tmp_paths: AppPaths, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(vlm.VlmConfigError, match="Chưa cấu hình VLM"):
        vlm.vlm_env(tmp_paths)
    _configure(tmp_paths)
    vlm.set_api_key("sk-123")
    env = vlm.vlm_env(tmp_paths)
    assert env == {
        "REA_VLM_BASE_URL": "https://api.example.com/v1",
        "REA_VLM_API_KEY": "sk-123",
        "REA_VLM_MODEL": "vision-1",
        "REA_VLM_MEDIA": "both",
    }


def test_developer_env_fallback(tmp_paths: AppPaths, monkeypatch: pytest.MonkeyPatch) -> None:
    for k, v in {"REA_VLM_BASE_URL": "https://dev/v1", "REA_VLM_API_KEY": "k", "REA_VLM_MODEL": "m"}.items():
        monkeypatch.setenv(k, v)
    assert vlm.ready(tmp_paths) and vlm.vlm_env(tmp_paths)["REA_VLM_MODEL"] == "m"
    assert vlm.status(load_settings(tmp_paths.settings_file).settings).from_env


def test_check_connection_ok_and_sends_no_image() -> None:
    with fake_vlm() as fv:
        msg = vlm.check_connection(fv.base_url, "vision-1", fv.good_key)
        assert "127.0.0.1" in msg and "vision-1" in msg
        req = fv.requests[0]
        assert req["path"] == "/v1/chat/completions" and req["auth"] == f"Bearer {fv.good_key}"
        assert req["body"]["messages"] == [{"role": "user", "content": "Reply with: ok"}]


@pytest.mark.parametrize(
    ("mode", "key", "expected"),
    [
        ("ok", "sk-wrong", "401/403"),
        ("404", None, "404"),
        ("429", None, "429"),
        ("garbage", None, "không đúng dạng"),
    ],
)
def test_check_connection_errors_are_actionable(mode: str, key: str | None, expected: str) -> None:
    with fake_vlm() as fv:
        fv.mode = mode
        with pytest.raises(vlm.VlmConfigError, match=expected) as err:
            vlm.check_connection(fv.base_url, "vision-1", key or fv.good_key)
        assert "sk-" not in err.value.message  # the key never appears in messages


def test_check_connection_unreachable() -> None:
    with pytest.raises(vlm.VlmConfigError, match="Không kết nối được tới 127.0.0.1"):
        vlm.check_connection("http://127.0.0.1:9/v1", "m", "k", timeout=2)


def test_gemini_address_hint() -> None:
    from rea_desktop.core.vlm import _address_hint

    assert "v1beta/openai" in _address_hint(
        "https://generativelanguage.googleapis.com/v1beta/interactions/chat/completions"
    )
    assert "v1beta/openai" not in _address_hint(
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    )


def test_ipv4_addresses_are_tried_first(monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression (20/11/2026): with 8 dead IPv6 addresses listed first, urllib waited the full timeout on
    each before reaching IPv4, so 'Test connection' showed nothing for minutes."""
    import socket

    from rea_desktop.core import net

    v6 = (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2001:db8::1", 443, 0, 0))
    v4 = (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.0.2.1", 443))
    v6b = (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2001:db8::2", 443, 0, 0))
    monkeypatch.setattr(net, "_original_getaddrinfo", lambda *a, **k: [v6, v4, v6b])
    assert [r[0] for r in net._ipv4_first("x", 443)] == [socket.AF_INET, socket.AF_INET6, socket.AF_INET6]
    assert net._ipv4_first("x", 443)[1:] == [v6, v6b]  # IPv6 still tried, in the resolver's order
