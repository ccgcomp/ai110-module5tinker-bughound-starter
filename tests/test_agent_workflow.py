from bughound_agent import BugHoundAgent
from llm_client import MockClient


def test_workflow_runs_in_offline_mode_and_returns_shape():
    agent = BugHoundAgent(client=None)  # heuristic-only
    code = "def f():\n    print('hi')\n    return True\n"
    result = agent.run(code)

    assert isinstance(result, dict)
    assert "issues" in result
    assert "fixed_code" in result
    assert "risk" in result
    assert "logs" in result

    assert isinstance(result["issues"], list)
    assert isinstance(result["fixed_code"], str)
    assert isinstance(result["risk"], dict)
    assert isinstance(result["logs"], list)
    assert len(result["logs"]) > 0


def test_offline_mode_detects_print_issue():
    agent = BugHoundAgent(client=None)
    code = "def f():\n    print('hi')\n    return True\n"
    result = agent.run(code)

    assert any(issue.get("type") == "Code Quality" for issue in result["issues"])


def test_offline_mode_proposes_logging_fix_for_print():
    agent = BugHoundAgent(client=None)
    code = "def f():\n    print('hi')\n    return True\n"
    result = agent.run(code)

    fixed = result["fixed_code"]
    assert "logging" in fixed
    assert "logging.info(" in fixed


def test_mock_client_forces_llm_fallback_to_heuristics_for_analysis():
    # MockClient returns non-JSON for analyzer prompts, so agent should fall back.
    agent = BugHoundAgent(client=MockClient())
    code = "def f():\n    print('hi')\n    return True\n"
    result = agent.run(code)

    assert any(issue.get("type") == "Code Quality" for issue in result["issues"])
    # Ensure we logged the fallback path
    assert any("Falling back to heuristics" in entry.get("message", "") for entry in result["logs"])


class _FakeClient:
    """Returns canned replies: first call = analyzer JSON, second = fixer code."""

    def __init__(self, analysis, fix):
        self.analysis, self.fix = analysis, fix

    def complete(self, system_prompt, user_prompt):
        return self.analysis if "Return ONLY valid JSON" in system_prompt else self.fix


def test_invalid_severity_from_llm_falls_back_to_heuristics():
    bad = '[{"type": "Code Quality", "severity": "Catastrophic", "msg": "print found"}]'
    agent = BugHoundAgent(client=_FakeClient(bad, "x = 1"))
    result = agent.run("def f():\n    print('hi')\n    return True\n")

    assert all(i["severity"] in ("Low", "Medium", "High") for i in result["issues"])
    assert any("failed validation" in e["message"] for e in result["logs"])


def test_over_editing_fix_is_not_autofixed():
    # Only a print() issue (Low severity), but the "fix" rewrites the whole file.
    original = "def a():\n    return 1\n\ndef b():\n    print('hi')\n    return 2\n"
    rewritten = "def alpha():\n    return 10\n\ndef beta():\n    return 20\n\ndef gamma():\n    return 30\n"
    analysis = '[{"type": "Code Quality", "severity": "Low", "msg": "print found"}]'
    result = BugHoundAgent(client=_FakeClient(analysis, rewritten)).run(original)

    assert result["risk"]["should_autofix"] is False
    assert any("Over-editing" in r for r in result["risk"]["reasons"])
