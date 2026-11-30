from typing import Dict, List


def _changed_line_ratio(original_lines: List[str], fixed_lines: List[str]) -> float:
    """Fraction of original lines that no longer appear in the fixed code."""
    if not original_lines:
        return 0.0
    remaining = list(fixed_lines)
    changed = 0
    for line in original_lines:
        if line in remaining:
            remaining.remove(line)
        else:
            changed += 1
    return changed / len(original_lines)


def assess_risk(
    original_code: str,
    fixed_code: str,
    issues: List[Dict[str, str]],
) -> Dict[str, object]:
    """
    Simple, explicit risk assessment used as a guardrail layer.

    Returns a dict with:
    - score: int from 0 to 100
    - level: "low" | "medium" | "high"
    - reasons: list of strings explaining deductions
    - should_autofix: bool
    """

    reasons: List[str] = []
    score = 100

    if not fixed_code.strip():
        return {
            "score": 0,
            "level": "high",
            "reasons": ["No fix was produced."],
            "should_autofix": False,
        }

    original_lines = original_code.strip().splitlines()
    fixed_lines = fixed_code.strip().splitlines()

    # ----------------------------
    # Issue severity based risk
    # ----------------------------
    for issue in issues:
        severity = str(issue.get("severity", "")).lower()

        if severity == "high":
            score -= 40
            reasons.append("High severity issue detected.")
        elif severity == "medium":
            score -= 20
            reasons.append("Medium severity issue detected.")
        elif severity == "low":
            score -= 5
            reasons.append("Low severity issue detected.")

    # ----------------------------
    # Structural change checks
    # ----------------------------
    if len(fixed_lines) < len(original_lines) * 0.5:
        score -= 20
        reasons.append("Fixed code is much shorter than original.")

    if "return" in original_code and "return" not in fixed_code:
        score -= 30
        reasons.append("Return statements may have been removed.")

    if "except:" in original_code and "except:" not in fixed_code:
        # This is usually good, but still risky.
        score -= 5
        reasons.append("Bare except was modified, verify correctness.")

    if _changed_line_ratio(original_lines, fixed_lines) > 0.5 and len(original_lines) >= 4:
        score -= 30
        reasons.append("Over-editing: more than half of the original lines were changed.")

    # ----------------------------
    # Clamp score
    # ----------------------------
    score = max(0, min(100, score))

    # ----------------------------
    # Risk level
    # ----------------------------
    if score >= 75:
        level = "low"
    elif score >= 40:
        level = "medium"
    else:
        level = "high"

    # ----------------------------
    # Auto-fix policy
    # ----------------------------
    # Tightened policy: low risk alone is not enough. Never auto-apply when a
    # High severity issue was found, a return may be gone, or the fix over-edits.
    has_high_issue = any(str(i.get("severity", "")).lower() == "high" for i in issues)
    blocking_reasons = ("Return statements may have been removed.", "Over-editing")
    has_blocker = any(r.startswith(blocking_reasons) for r in reasons)
    should_autofix = level == "low" and not has_high_issue and not has_blocker

    if not reasons:
        reasons.append("No significant risks detected.")

    return {
        "score": score,
        "level": level,
        "reasons": reasons,
        "should_autofix": should_autofix,
    }
