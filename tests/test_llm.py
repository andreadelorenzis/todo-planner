"""The provider of the AI, with no real request."""
import io
import json
import subprocess
import urllib.error

import pytest
from fastapi.testclient import TestClient

from planner import ai, assistant, claude, config, gemini, llm
from planner.server import app


@pytest.fixture
def google(monkeypatch):
    sent, box = [], {}

    def urlopen(req, timeout):
        sent.append(req)
        if box.get("code"):
            raise urllib.error.HTTPError(req.full_url, box["code"], "x", {}, io.BytesIO(b'{"error": {"message": "bad key"}}'))
        parts = [{"text": "let me think", "thought": True}, {"text": box["text"]}]
        return io.BytesIO(json.dumps({"candidates": [{"content": {"parts": parts}, "finishReason": "STOP"}]}).encode())
    monkeypatch.setattr(gemini.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(config, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "k3y")
    monkeypatch.setattr(config, "GEMINI_MODEL", "gemini-x")
    return sent, box


def test_gemini_answers(google):
    sent, box = google
    box["text"] = '{"text": "ok"}'
    assert llm.available() is None and llm.ask("sys", "hello", {"type": "object"}) == {"text": "ok"}
    req, = sent
    assert "gemini-x:generateContent" in req.full_url and "k3y" not in req.full_url and req.get_header("X-goog-api-key") == "k3y"
    data = json.loads(req.data)
    assert data["contents"][0]["parts"][0]["text"] == "hello" and data["generationConfig"]["responseJsonSchema"] == {"type": "object"}


@pytest.mark.parametrize("code, why", [(429, "limit"), (503, "overloaded"), (400, "bad key")])
def test_an_error_is_told_and_not_tried_again(google, code, why):
    sent, box = google
    box["code"] = code
    with pytest.raises(llm.AIError, match=why):
        llm.ask("s", "p", {})
    assert len(sent) == 1


def test_bad_answer_and_missing_key(google, monkeypatch):
    google[1]["text"] = "not json"
    with pytest.raises(llm.AIError, match="JSON"):
        llm.ask("s", "p", {})
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    assert "missing" in llm.available()
    with pytest.raises(llm.AIError):
        llm.ask("s", "p", {})
    assert len(google[0]) == 1


def test_tool_arguments_come_as_text():
    assert assistant._args('{"day": "2031-01-01"}') == {"day": "2031-01-01"}
    assert assistant._args({"a": 1}) == {"a": 1} and assistant._args("nope") == {} and assistant._args(None) == {}
    assert None not in ai.ESTIMATE_SCHEMA["properties"]["goals"]["items"]["properties"]["cadence"].get("enum", [])


def test_the_provider_is_chosen_in_settings(google, monkeypatch):
    h = {"Authorization": "Bearer t0k"}
    google[1]["text"] = '{"from": "gemini"}'
    monkeypatch.setattr(claude, "available", lambda *a: None)
    monkeypatch.setattr(claude, "ask", lambda *a: {"from": "claude"})
    with TestClient(app) as c:
        assert [(p["id"], p["on"]) for p in c.get("/api/note", headers=h).json()["ai"]] == [("gemini", True), ("claude", False), ("claude2", False)]
        assert llm.ask("s", "p", {}) == {"from": "gemini"}
        assert c.post("/api/ai", headers=h, json={"provider": "claude"}).json()["ai"][1]["on"]
        assert llm.ask("s", "p", {}) == {"from": "claude"}
        assert c.post("/api/ai", headers=h, json={"provider": "other"}).status_code == 400


def test_each_claude_account_uses_its_own_token(monkeypatch):
    used = []

    def run(cmd, env, **k):
        used.append((env.get("CLAUDE_CODE_OAUTH_TOKEN"), "CLAUDE_CODE_OAUTH_TOKEN_2" in env))
        return subprocess.CompletedProcess(cmd, 0, '{"subtype": "success", "structured_output": {"a": 1}}', "")
    monkeypatch.setattr(config, "CLAUDE_ENABLED", True)
    monkeypatch.setattr(claude.shutil, "which", lambda b: b)
    monkeypatch.setattr(claude.subprocess, "run", run)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "one")
    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN_2", raising=False)
    llm.choose("claude2")
    assert "missing" in llm.available()
    with pytest.raises(llm.AIError):
        llm.ask("s", "p", {})
    assert used == []
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN_2", "two")
    assert llm.ask("s", "p", {}) == {"a": 1}
    llm.choose("claude")
    llm.ask("s", "p", {})
    assert used == [("two", False), ("one", False)]
