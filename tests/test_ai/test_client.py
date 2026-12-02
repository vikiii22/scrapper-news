"""Tests para la extracción de JSON y el cliente LLM local."""
import httpx
import pytest

from src.ai.client import LLMClient, LLMError, LLMTimeoutError
from src.ai.json_utils import extract_json


@pytest.mark.parametrize(
    "raw",
    [
        '{"a": 1}',
        '```json\n{"a": 1}\n```',
        'Aquí está:\n{"a": 1}\nFin.',
    ],
)
def test_extract_json_variants(raw):
    assert extract_json(raw) == {"a": 1}


def test_extract_json_raises_on_garbage():
    with pytest.raises(ValueError):
        extract_json("no hay json")


def test_chat_json_posts_expected_payload(monkeypatch, settings):
    captured = {}

    def fake_post(url, json, headers, timeout):
        captured.update(
            {"url": url, "json": json, "headers": headers, "timeout": timeout}
        )
        return httpx.Response(
            200, json={"choices": [{"message": {"content": '{"ok": true}'}}]}
        )

    monkeypatch.setattr(httpx, "post", fake_post)

    assert LLMClient(settings).chat_json("sys", "user") == {"ok": True}
    assert captured["url"] == f"{settings.base_url}/chat/completions"
    assert captured["json"]["model"] == settings.model
    assert captured["json"]["messages"][0]["role"] == "system"
    assert captured["json"]["messages"][1]["role"] == "user"
    assert captured["json"]["seed"] == settings.seed
    assert captured["json"]["response_format"] == {"type": "json_object"}


def test_chat_json_retries_then_raises(monkeypatch, settings):
    calls = []

    def failing_post(*args, **kwargs):
        calls.append(1)
        return httpx.Response(500, text="boom")

    monkeypatch.setattr(httpx, "post", failing_post)

    with pytest.raises(LLMError):
        LLMClient(settings).chat_json("sys", "user")

    assert len(calls) == settings.max_retries + 1


def test_chat_json_raises_timeout_after_retries(monkeypatch, settings):
    calls = []

    def failing_post(*args, **kwargs):
        calls.append(1)
        raise httpx.TimeoutException("slow")

    monkeypatch.setattr(httpx, "post", failing_post)

    with pytest.raises(LLMTimeoutError):
        LLMClient(settings).chat_json("sys", "user")

    assert len(calls) == settings.max_retries + 1


def test_chat_json_does_not_retry_on_plain_4xx(monkeypatch, settings):
    calls = []

    def failing_post(*args, **kwargs):
        calls.append(1)
        return httpx.Response(400, text="bad request")

    monkeypatch.setattr(httpx, "post", failing_post)

    with pytest.raises(LLMError):
        LLMClient(settings).chat_json("sys", "user")

    assert len(calls) == 1


def test_chat_json_retries_without_response_format_when_rejected(monkeypatch, settings):
    calls = []

    def fake_post(url, json, headers, timeout):
        calls.append(dict(json))
        if len(calls) == 1:
            return httpx.Response(400, text="response_format is not supported")
        return httpx.Response(
            200, json={"choices": [{"message": {"content": '{"ok": true}'}}]}
        )

    monkeypatch.setattr(httpx, "post", fake_post)

    assert LLMClient(settings).chat_json("sys", "user") == {"ok": True}
    assert len(calls) == 2
    assert "response_format" in calls[0]
    assert "response_format" not in calls[1]
