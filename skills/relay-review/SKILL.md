---
name: relay-review
description: Brief and size an independent review subagent so it stays narrow and cheap without losing quality. Use before spawning a reviewer (Agent tool, Codex spawn_agent, or a project reviewer agent such as sdlc:reviewer), and before a re-review after fixes.
---

# relay-review

A review costs most when the reviewer re-learns the project: it reads far beyond the change, and
on a strong model every extra call costs double. Measured on the owner's Claude transcripts
(2026-11-03..17): reviews were 14% of all spend; 6 of 56 ran on Opus, averaged ~65 calls each and
took ~60% of the review spend, while Sonnet reviews averaged ~10 calls. Quality comes from
focus on the change and the right tier for its risk, not from reading the whole project.

## Steps

1. **Pick the tier.** Standard by default. Strong only for a named reason in the change itself:
   security, data loss, concurrency, or a design that is expensive to undo. Write the reason in
   one line; with no reason you can name, the tier is standard. Light for docs and mechanical edits
   when the project's process asks for a review at all.
2. **Choose the shape.**
   - Standard or light: one reviewer over the whole diff.
   - Strong: two passes. First a standard reviewer over the whole diff. Then a strong reviewer
     over only the risky hunks (files and line ranges you name) plus the first pass's findings
     marked uncertain.
   - Re-review after fixes: only the diff since the last reviewed commit, plus the previous
     findings to confirm closed. The full diff again only when the fixes reshaped the change.
3. **Write the brief.** The reviewer starts with no history, so the brief carries everything:
   - the exact diff: `git diff <base>..<head>` or the commit range, and the list of changed files;
   - what the change must do: acceptance criteria or the task in two or three lines;
   - the risk focus (step 1's reason) and, for the strong pass, the hunks;
   - scope: read the diff and the changed files; open another file only to check a specific
     caller or contract the diff touches, and name why;
   - budget: about 15 tool calls (standard) or 25 (strong pass); past it, report what is unchecked;
   - output: findings ranked by severity, each with file:line, the failure scenario, and a verdict;
     "unchecked" items listed apart.
4. **Spawn with the tier set explicitly.** Left out, model and effort are inherited from your
   session, which is usually the strong one.
   - Claude Code: Agent tool with `model` (sonnet / opus / haiku) and `effort` from the Tiers line;
     a project reviewer agent (e.g. `subagent_type: "sdlc:reviewer"`) still gets `model` and
     `effort`, they override its frontmatter. A fresh agent, not a fork.
   - Codex: `spawn_agent` with `fork_turns: "none"`, `model` and `reasoning_effort` of the tier.
   - The project's process decides whether a review is needed and its checklist; this skill decides
     its size. Put the process's checklist into the brief.
5. **Close it.** Fix the findings, rerun the checks, re-review per step 2 if the process requires
   it. Report in one line: tier and reason, passes, calls used, verdict.

Done when: the tier has a stated reason (or is standard), every pass had an explicit model and
effort, and the report line is written.

## Example brief (standard pass)

```
Review the change in ~/Developer/relay, commits e88df99..HEAD (git diff e88df99..HEAD).
Changed: relay/install.py, tests/test_relay.py.
Goal: `relay install claude --no-agent-summaries` sets one env key in settings.json with a backup;
uninstall removes only that key.
Focus: settings.json merge must not drop the owner's keys (data loss).
Scope: the diff and the changed files; open other files only to check a caller the diff touches.
Budget: ~15 tool calls; list what you could not check.
Output: findings by severity with file:line and failure scenario, then a verdict.
```
