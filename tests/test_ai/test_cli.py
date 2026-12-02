"""Tests del punto de entrada principal."""
import main


def test_main_propagates_subcommand_exit_code(monkeypatch):
    monkeypatch.setattr(main.sys, "argv", ["main.py", "analyze-ai"])
    monkeypatch.setattr(main, "run_analyze_ai", lambda args: 3)

    assert main.main() == 3
