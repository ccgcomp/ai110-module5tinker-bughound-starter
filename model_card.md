# BugHound Mini Model Card (Reflection)

Fill this out after you run BugHound in **both** modes (Heuristic and Gemini).

---

## 1) What is this system?

**Name:** BugHound  
**Purpose:** Analyze a Python snippet, propose a fix, and run reliability checks before suggesting whether the fix should be auto-applied.

**Intended users:** Students learning agentic workflows and AI reliability concepts.

---

## 2) How does it work?

**Plan:** `run()` logs a plan to scan, fix, then check risk. **Analyze:** heuristics look for `print(`, a bare `except:` and `TODO`. With Gemini, the analyzer prompt returns a JSON list of issues instead. **Act:** heuristics swap `print(` for `logging.info(` and rewrite bare excepts. With Gemini, the fixer prompt returns rewritten code. **Test:** `assess_risk` scores the fix from 0 to 100. **Reflect:** `should_autofix` decides between auto-applying and asking a human.

Heuristics are deterministic and offline. Gemini can find more kinds of issues but is free-form, so its output has to be validated. Gemini runs were NOT done for this write-up (key stays on my machine, 20 requests/day quota), so everything below is heuristic mode and MockClient tests only.

---

## 3) Inputs and outputs

**Inputs:** the four files in `sample_code/` (cleanish, print_spam, flaky_try_except, mixed_issues) plus a comments-only file I wrote.

**Outputs (heuristic mode, real runs):**

| Input | Issues | Score | Level | Auto-fix? |
|---|---|---|---|---|
| cleanish.py | none | 100 | low | yes |
| print_spam.py | Low | 95 | low | yes |
| flaky_try_except.py | High | 55 | medium | no |
| mixed_issues.py | Low, High, Medium | 30 | high | no |
| comments-only file | Low, Medium | 75 | low | **yes (wrong)** |

---

## 4) Reliability and safety rules

1. **Severity deduction (High -40, Medium -20, Low -5).** Worse problems mean less trust in an automatic fix. False positive: a High issue the fix fully resolves still blocks auto-fix. False negative: an issue with an unrecognized severity word gets no deduction (now blocked earlier by the Part 2 validation).
2. **Return-removed check.** If `return` is in the original but not the fix, subtract 30. Removing returns changes behavior. False positive: a word like "return" in a comment. False negative: a fix that changes *what* is returned still passes.
3. **Over-editing check (new).** If more than half of the original lines no longer appear in the fix (files of 4+ lines), subtract 30. This catches Gemini rewriting a whole file to fix one print. False positive: a legitimate refactor. False negative: a fix that changes few lines but changes them wrongly.
4. **Tightened auto-fix policy (new).** Auto-fix now needs level low AND no High-severity issue AND no return-removed or over-editing reason. With today's weights each of those alone already drops the score below 75, so this is defense in depth, not a visible change on the samples. It protects against someone retuning the weights later.

**Changes I made:**
- Part 2: `analyze()` rejects Gemini issues with a severity outside Low/Medium/High (or an empty msg) and falls back to heuristics, logging why.
- Part 3: tightened `should_autofix` as in rule 4. Re-ran all four samples: decisions unchanged.
- Part 4: added the over-editing rule and a MockClient-style test.

---

## 5) Observed failure modes

1. **False positive on comments (risky fix).** Input is only comments, e.g. `# TODO: write this module` and `# print("debug") is how we used to do it`. BugHound reported a Low and a Medium issue, rewrote the comment to `# logging.info("debug")...`, added `import logging`, scored 75 (low) and said it was safe to auto-apply. Nothing was wrong with the file, so the "fix" is pure noise. Cause: the heuristics use plain substring checks and never skip comments or strings.
2. **Over-editing scored as safe (fixed).** A fake fixer rewrote a 6-line file into three renamed functions for a single `print`. Before the guardrail it scored 95 (low) and was auto-fixable. The test `test_over_editing_fix_is_not_autofixed` fails without the new rule and passes with it.

---

## 6) Heuristic vs Gemini comparison

Real run on Nov 30 with `gemini-3.5-flash-lite`, using 4 Gemini requests. The starter's default `gemini-flash-lite-latest` had returned a 404 in an earlier project, so I used a current model. Heuristic mode here uses `MockClient`, the same as the app's "Heuristic only" setting, so its fixer returns a placeholder instead of real code.

| Input | Mode | Issues found | Score / level | Auto-fix? |
|---|---|---|---|---|
| mixed_issues.py | Heuristic | print (Low), bare except (High), TODO (Medium) | 0 / high | no |
| mixed_issues.py | Gemini | TODO (Low), print (Low), bare except (High) | 15 / high | no |
| cleanish.py | Heuristic | none | 100 / low | yes |
| cleanish.py | Gemini | none | 100 / low | yes |

**Detection:** both modes found the same three problems in `mixed_issues.py`. Gemini rated the TODO as Low where the heuristic rule says Medium, and it explained *why* a bare except is risky: it also catches SystemExit and KeyboardInterrupt. Both modes correctly left `cleanish.py` alone. Gemini's JSON passed parsing and my severity validation on both files, so no fallback happened.

**Fixes:** Gemini's fix was small and mostly sensible. It removed the `print`, changed `except:` to `except Exception:`, and kept both `return` lines. But it also **deleted the TODO comment, even though the comment says it is intentional.** That is a real over-edit of something the author marked as wanted.

**Risk decision:** my over-editing rule fired on Gemini's fix ("more than half of the original lines were changed"), even though only 3 non-blank lines changed: the TODO comment, the print, and the except. The rule counts deleted **blank lines** as changed lines, so in this 9-line file 5 lines counted as changed (56%). Without the 2 blank lines it would be 3 of 7 (43%) and the rule would not fire. Auto-fix was blocked anyway because of the High-severity issue, so the decision was right, but the over-editing reason itself was a false positive. A better version would ignore blank lines when computing the ratio.

## 7) Human-in-the-loop decision

Scenario: the fix heavily rewrites code (over-editing) even though the issue was Low severity. Trigger: more than half of the original lines changed. It lives in `risk_assessor.py` because that is where the policy decision is made, so the UI and the workflow both get it. Message: "This fix rewrote most of your file. Review the diff before applying."

---

## 8) Improvement idea

Make the heuristics skip comments and string literals (for example by tokenizing with Python's `tokenize` module) so the comments-only file produces no issues. That removes the false positive in failure mode 1 with little added complexity.

---

## AI suggestion I revised

Claude proposed tightening `should_autofix` for Part 3. I accepted it, but when I checked the scores, each blocker alone already pushes the level below "low", so it changes no decision on the samples. I kept it as a safety net and wrote that down instead of claiming it fixed something. For the Part 4 guardrail I used a changed-line ratio rather than a file-length check.
