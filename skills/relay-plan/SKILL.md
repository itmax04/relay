---
name: relay-plan
description: Plan a multi-stage task as stages with a model tier each, and stop at stage boundaries with a one-line model recommendation for the next session. Use at the start of a task with several stages (not for questions or small edits), at a stage boundary, and when the context grows past the limit in the relay block.
---

# relay-plan

A strong model is wasted on mechanical work, and a long chat re-sends its whole history with
every call. So a multi-stage task is split into stages, each stage gets the cheapest tier that
can do it, and work continues in a fresh session when the tier changes. The agent never switches
a running session's model. In Claude Code the next session can start on the owner's click; in
Codex the owner always opens it and picks the model and effort by hand.

## Tiers

Give each stage the cheapest tier that can do it well. Judge its real difficulty, not its name
or how important it sounds.

- light: mechanical edits, tests, docs.
- standard: the default. Implementation from a plan, ordinary bugs, most reviews.
- strong: only for a reason you can name: design with open trade-offs, a bug that survived a real
  attempt, security, data loss, concurrency. Say the reason whenever you recommend strong.

The model and effort for each tier, and the context limit, are in the "Tiers" line of the relay
block in your global instructions (`~/.claude/CLAUDE.md` or `~/.codex/AGENTS.md`). Use exactly
those names; relay keeps them current.

## When to use it

- Use it for a task with several stages. For a question or a small edit, just answer.
- At the start: a short plan, one line per stage, each with its tier.
- Stop only at a stage boundary, and only when the next stage has a different tier or the
  context is above the limit in the relay block. Otherwise go on to the next stage in the same session.
- Never ask to switch the model in the middle of a session: the next stage starts in a new
  session from the handoff.
- Every time a session ends and the work goes on in a new one (a stage boundary, the context
  limit, or a finished step that has a next step), end with the recommendation line below, even
  when the next session keeps the same tier.

## Independent review

A review belongs to the stage it checks. Never make it a stage or a session of its own, and never
recommend a new session for it. Before spawning a reviewer, read the relay-review skill: it sets
the brief, the two-pass shape for strong reviews and the re-review scope.

- Run it yourself when the project's process or the change's risk calls for one, after the stage's
  checks and before stopping.
- Choose its tier by the risk of the change: none or light for docs and mechanical edits (unless
  the process requires one), standard by default, strong only for security, data loss, concurrency
  or a design that is expensive to undo.
- Claude Code: a fresh subagent (Agent tool, not a fork) on that tier's model and effort.
- Codex: `spawn_agent` with `fork_turns: "none"`, and `model` and `reasoning_effort` of that tier
  set explicitly; left out, they are inherited from your session.
- A reviewer with no parent history counts as the fresh session a project process may ask for.
- With no subagent tool, review the diff yourself and say the review was not independent.
- Fix what it finds, rerun the checks, and report the verdict in the stage's summary.

## Before stopping

1. Verify the stage: run its checks and look at the result, and run the independent review if one
   is needed.
2. Update the handoff with the relay-handoff skill (its Next section names the next stage).
3. End with the recommendation line:

   `<next stage>, <tier> → <model> <effort>, in a new session. Prompt: «<prompt>»`

   - Model and effort: exactly the names from the Tiers line for that tier.
   - The prompt names the concrete next action (what to do, on which PR, task or files, from
     which handoff), so the new session can start without asking. Not just "continue".
4. How the new session starts depends on the agent:
   - Codex: stop at the recommendation line. The owner opens the session and picks the model and
     effort by hand. Never start a session or change the model or effort, and write no tag.
   - Claude, if your tools include `wrap_up` and `start_session`: ask with `wrap_up` (one question,
     e.g. "Start the next stage?", and a reply button that starts it). On the click call
     `start_session` with `initiation: user_asked`, `context: fresh`, `model`, `effort` and the prompt.
     `start_session` takes only the same model family or cheaper and an effort not above the current
     one; for a move up, say the model must be picked by hand. Do not ask "Push the branch?" when the
     push or PR belongs to the next stage: the new session does it. Write no tag.
   - Claude without those tools (the CLI): write the machine tag as the very last line, exactly
     (one-line JSON, the same prompt, `model` and `effort` as in the line above; relay reads it to
     offer the new session):

     `<!-- relay-next {"model": "<model>", "effort": "<effort>", "prompt": "<prompt>"} -->`

## Examples

Reply in the user's language; these examples are in English. Claude examples show the tag
fallback; with the button from step 4, leave the tag out.

Plan at the start:

```
Plan:
1. Design the block format and installation locations — strong
2. Implement install/uninstall and tests — standard
3. Update README and status — light
Starting stage 1.
```

Checkpoint at a stage boundary (the next stage has another tier):

```
Stage 1 is done: the block format is agreed, tests pass (12 OK). Handoff updated: .relay/handoff.md.
➡️ Next stage — implement install/uninstall, standard → Sonnet 5.5 medium, in a new session. Prompt: «Continue from .relay/handoff.md: implement block install/uninstall and their tests».
<!-- relay-next {"model": "Sonnet 5.5", "effort": "medium", "prompt": "Continue from .relay/handoff.md: implement block install/uninstall and their tests"} -->
```

End of a session in Codex (the review ran inside the stage; no tag, the owner opens the session by hand):

```
Stage 2 is done, PR #83 is open. Independent review (subagent, standard): no P0/P1. Handoff updated.
➡️ Next stage — delivery, standard → gpt-6.1-sol medium, in a new session. Prompt: «Deliver PR #83 from the handoff, then prepare the handoff for T-6a2b».
```

Stop because of the context size (same tier, but the context is above the 150K limit):

```
⏸ Context is 162K; continuing is expensive. Stage 2 is halfway done: install is implemented and verified, uninstall is not.
Handoff updated: .relay/handoff.md.
➡️ Next stage — stage 2 (continued): uninstall and tests, standard → Sonnet 5.5 medium, in a new session. Prompt: «Continue from .relay/handoff.md: finish uninstall and the install/uninstall tests».
<!-- relay-next {"model": "Sonnet 5.5", "effort": "medium", "prompt": "Continue from .relay/handoff.md: finish uninstall and the install/uninstall tests"} -->
```

A small question gets a plain answer, without a plan:

```
> What port does the engine use?
127.0.0.1:8765.
```
