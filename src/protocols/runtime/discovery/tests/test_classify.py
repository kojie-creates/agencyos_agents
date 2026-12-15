"""Tests for runtime/discovery/classify.py (WQ-DISCO-P1)."""
from src.protocols.runtime.discovery.classify import classify


def test_known_ai_client_apps():
    assert classify("ChatGPT.exe", [], ("openai",)) == ("ai_client_app", "high")
    assert classify("claude.exe", [], ("anthropic",)) == ("ai_client_app", "high")
    assert classify("Codex.exe", [], ("openai",)) == ("ai_client_app", "high")


def test_model_server():
    assert classify("ollama.exe", [], ("openai",)) == ("model_server", "high")


def test_incidental_hosts_demoted():
    # the overcount fix: shells/editors that only reference the token
    assert classify("cmd.exe", ["cmd", "/c", "cd openai-proj"], ("openai",)) == ("incidental", "low")
    assert classify("extension-host.exe", ["...openai..."], ("openai",)) == ("incidental", "low")


def test_agent_framework_from_cmdline():
    assert classify("python.exe", ["python", "-m", "langchain", "run"], ("openai",)) == ("agent_framework", "medium")


def test_sdk_service_real_invocation():
    assert classify("python.exe", ["python", "-m", "openai"], ("openai",)) == ("sdk_service", "medium")


def test_sdk_service_low_when_incidental_mention():
    assert classify("python.exe", ["python", "app.py", "--openai-key"], ("openai",)) == ("sdk_service", "low")
