---
name: relay-plan
description: Plan a multi-stage task as stages with a model tier each, and stop at stage boundaries with a one-line model recommendation for the next session. Use at the start of a task with several stages (not for questions or small edits), at a stage boundary, and when the context grows past the limit in the relay block.
---

# relay-plan

A strong model is wasted on mechanical work, and a long chat re-sends its whole history with
every call. So a multi-stage task is split into stages, each stage gets the cheapest tier that
can do it, and work continues in a fresh session when the tier changes. The agent only advises:
the user switches the model, never the agent.

## Tiers

- strong: design, hard debugging.
- standard: implementation from a plan.
- light: mechanical edits, tests, docs.

The model and effort for each tier, and the context limit, are in the "Tiers" line of the relay
block in your global instructions (`~/.claude/CLAUDE.md` or `~/.codex/AGENTS.md`). Use exactly
those names; relay keeps them current. In Claude Code the user switches with `/model`.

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

## Before stopping

1. Verify the stage: run its checks and look at the result.
2. Update the handoff with the relay-handoff skill (its Next section names the next stage).
3. End with the recommendation line:

   `<next stage>, <tier> → <model> <effort>, in a new session. Prompt: «<prompt>»`

   - Model and effort: exactly the names from the Tiers line for that tier.
   - The prompt names the concrete next action (what to do, on which PR, task or files, from
     which handoff), so the new session can start without asking. Not just "continue".
4. Let the owner confirm the new session with a button, so the tag stays hidden:
   - Claude, if your tools include `wrap_up` and `start_session`: ask with `wrap_up` (one question,
     e.g. "Start the next stage?", and a reply button that starts it). On the click call
     `start_session` with `initiation: user_asked`, `context: fresh`, `model`, `effort` and the prompt.
     `start_session` takes only the same model family or cheaper and an effort not above the current
     one; for a move up, say the model must be picked by hand. Do not ask "Push the branch?" when the
     push or PR belongs to the next stage: the new session does it. Write no tag.
   - Codex, if you have the tool `start_next_session` (relay MCP): call it with `model`, `effort`,
     `prompt` (and `cwd` if it is not the server's directory). It shows a confirm box and opens the
     session in Terminal. Write no tag. If it says nothing was started, use the tag below.
   - Otherwise (Claude Code CLI, no such tool) write the machine tag as the very last line, exactly
     (one-line JSON, the same prompt, `model` and `effort` as in the line above; relay reads it to
     offer the new session):

   `<!-- relay-next {"model": "<model>", "effort": "<effort>", "prompt": "<prompt>"} -->`

## Examples

Reply in the user's language; these examples are in Russian. They show the tag fallback; with a
button (step 4) leave the tag out.

Plan at the start:

```
План:
1. Спроектировать формат блока и места установки — strong
2. Реализовать install/uninstall и тесты — standard
3. Обновить README и status — light
Начинаю этап 1.
```

Checkpoint at a stage boundary (the next stage has another tier):

```
Этап 1 готов: формат блока согласован, тесты проходят (12 OK). Handoff обновлён: .relay/handoff.md.
➡️ Следующий этап — реализация install/uninstall, standard → Sonnet 5.5 medium, в новой сессии. Промпт: «Продолжи по handoff .relay/handoff.md: реализуй install/uninstall блока и тесты к ним».
<!-- relay-next {"model": "Sonnet 5.5", "effort": "medium", "prompt": "Продолжи по handoff .relay/handoff.md: реализуй install/uninstall блока и тесты к ним"} -->
```

End of a session in Codex (a review stage is done, delivery is next):

```
Ревью готово: APPROVE опубликован в PR #83. Handoff обновлён.
➡️ Следующий этап — доставка, standard → gpt-6.1-sol medium, в новой сессии. Промпт: «Доставь PR #83 по handoff с учётом опубликованного APPROVE, затем подготовь handoff для T-6a2b».
<!-- relay-next {"model": "gpt-6.1-sol", "effort": "medium", "prompt": "Доставь PR #83 по handoff с учётом опубликованного APPROVE, затем подготовь handoff для T-6a2b"} -->
```

Stop because of the context size (same tier, but the context is above the 150K limit):

```
⏸ Контекст 162K — дальше дорого. Этап 2 сделан наполовину: install готов и проверен, uninstall нет.
Handoff обновлён: .relay/handoff.md.
➡️ Следующий этап — этап 2 (продолжение): uninstall и тесты, standard → Sonnet 5.5 medium, в новой сессии. Промпт: «Продолжи по handoff .relay/handoff.md: допиши uninstall и тесты к install/uninstall».
<!-- relay-next {"model": "Sonnet 5.5", "effort": "medium", "prompt": "Продолжи по handoff .relay/handoff.md: допиши uninstall и тесты к install/uninstall"} -->
```

A small question gets a plain answer, without a plan:

```
> Какой порт у движка?
127.0.0.1:8765.
```
