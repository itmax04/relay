# Model switch inside a stage (design, 2026-11-17)

Status: agreed with the owner in a brainstorm on 2026-11-17, not implemented.
Base: `main` at e88df99 plus the uncommitted `--no-agent-summaries` work (see `docs/status.md`).

## Goal
Today the agent stops only at a stage boundary. Inside a stage the tier is fixed: if the hard part
of a strong stage is done after 10 calls, the remaining 40 run on the strong model too. New
behaviour: after a finished task or subtask, when the remaining work of the stage needs another
tier and is large enough to pay for the switch, the agent stops and recommends the switch, e.g.
«Рекомендую сменить модель на Claude Sonnet 5.5 (medium): …». The owner switches by hand; relay and
the agent never switch a model.

## Owner decisions (brainstorm 2026-11-17)
1. Where to switch depends on the context size:
   - context below `switch_limit` (default 100K, new config key): `/model` in the same session, then
     the owner says "continue". No handoff, the whole context stays.
   - at or above `switch_limit`: new session from the handoff, exactly as at a stage boundary
     (recommendation line, button or `relay-next` tag).
   This replaces the owner decision "Never switch the model mid-session" (AGENTS.md, RULE, skill)
   for contexts below `switch_limit`.
2. Both directions: down (hard part done, the rest is easier) and up (the task turned out harder:
   a bug survived a real attempt, a design question with open trade-offs appeared). An upward switch
   still names its reason, like any strong recommendation.
3. Stop only when the remaining work at the new tier is large: guideline 10–15+ calls or several
   files. A small tail is finished on the current model.
4. Both the agent (rule) and the engine (cards) detect it. The agent knows what is ahead; the engine
   sees only what already happened.
5. Desktop app: the line plus `wrap_up` buttons; the owner changes the model in the picker and clicks
   "continue". No tool call changes the model (no `set_session_model`).
6. Both agents, Claude Code and Codex. Codex: the line only, no buttons, no tag.
7. Effort alone is no reason to stop. The effort of the new tier comes from the Tiers line.
8. The plan at the start marks expected switch points inside a stage; the agent adds new ones as
   they appear.
9. A refusal ("continue on the current model") closes the question until the end of the stage.
   Exception: an upward switch when the task got stuck may still be proposed.
10. Engine: the `mechanical` card names the way to switch (by context); the `repeat` card on a
    standard/light model also suggests the stronger model.

## Why 100K (estimate, to be tuned by measurement)
Weights from `relay/usage.py` (fresh 1.0, cache write 1.25, cache read 0.1, output 5.0):
- `/model` at context C: the new model starts with an empty cache, so C is written once: ~1.25·C.
- New session: start ~101K (76K fixed base + ~5K handoff + ~20K re-reads, numbers from the
  2026-11-09 measurement in `.relay/handoff.md`), plus ~3K handoff output (~15K weight). If the
  76K base is still cached for that model from another session, ~54K; if not, ~141K.
- Equal at C ≈ 45K (base cached) … 110K (base not cached). Every later call is cheaper in the
  smaller context, which pushes the threshold down; the lost details of a handoff push it up.
- Docs check (platform.claude.com prompt-caching, 2026-11-17): changing thinking parameters always
  invalidates cached message blocks; changing effort can too (setting it to the model default does
  not). The page does not say that a cache is per model; treat "a model switch is a full cache
  miss" as an assumption. The page also lists 0.05× reads on Opus 5.5 / Sonnet 5.5 and 2× writes for
  the 1-hour TTL; `usage.WEIGHTS` uses 0.1 and 1.25 (proxy, not changed here).

## Savings forecast (measured 2026-11-17, before implementation)
Script: scratchpad `forecast.py` (not in the repo), read-only over `~/.claude/projects/**/*.jsonl`,
calls deduped by (message id, requestId), window 2026-11-03..2026-11-17 (14 days), Claude only.
Cost = API prices from platform.claude.com (Opus 5.5 $4/$5/$0.20/$20 per MTok for input/5-min
write/read/output, Sonnet 5.5 exactly half) used as a proxy for Pro quota (the docs do not say how
Pro limits depend on the model).
- Spend split: Opus main sessions 45% of all Claude cost (1,821 calls), Opus subagents 10%,
  Sonnet main 26%, Fable 5.2 12% (not priced separately), Haiku 2%.
- "Simple" call = only tool calls from `live.MECHANICAL_TOOLS` plus any Bash, output < 2K tokens.
  On Opus main: 53% of calls, 39% of Opus-main cost. With the stricter `live.py` definition (Bash
  only ls/cat/grep/git status…) 19% of calls and no stretch long enough to switch.
- Ceiling (every simple Opus call at Sonnet price, no switching cost): −8.9% of all Claude cost.
- Simulated policy, 43 Opus main sessions:
  - one down-switch per session (the rest ≥10 calls, ≥70% simple): 9 sessions, −4.0% of all Claude;
  - switch down and back up per stretch (≥10 calls, ≥70% simple; rewrite cost on each switch):
    14 stretches, 21 owner stops in 14 days, −4.4%; at ≥80% simple: 15 stops, −1.4%;
  - stretch length 10/15/25 and `switch_limit` 100K/150K/250K do not change the result (the
    stretches that pay off come early, at small context).
- Forecast: −1.5…4.5% of Claude spend (3–10% of Opus-main), at the price of ~1–1.5 owner stops a
  day. Upward switches add cost (quality, not savings) and are not counted; Codex not measured.
- Not shown by the data: whether Sonnet really does those stretches as well; whether agents will
  recognise them (the simulation is an oracle over the past); the Pro quota formula.
- Context for comparison: median Opus-main call context is 145K (p25 116K, p75 174K); Opus
  subagents cost 10% of the total, so a cheaper model for subagents has a ceiling of about −5%
  with no owner stops.

## 1. Rule (`relay/install.py`, RULE)
The block is sent with every call: add as little text as possible. Changes:
- Replace the line "Stop only at a stage boundary, when the next stage has a different tier or the
  context is above {limit}K." with:
  `- Stop at a stage boundary when the next stage has a different tier or the context is above {limit}K. Also stop inside a stage after a finished task when the large rest of the stage (10+ calls or several files) needs another tier, down or up (up only for a named reason); then recommend the switch in one line («Рекомендую сменить модель на <model> <effort>: <why>; next: <rest>»). Below {switch}K context the owner switches with /model in this session and says continue; at {switch}K or above, continue in a new session as at a boundary. After the owner declines, don't ask again in this stage, except to go up when stuck. Effort alone is no reason to stop.`
  The recommendation sentence is written in the owner's language (the skill shows the English form).
- Remove "Never switch the model mid-session: continue in a new session from the handoff." The new
  line covers it: the agent never switches, the owner does.
- `{switch}` = `round(switch_limit / 1000)` from the user config, like `{limit}`.
- The plan line: "Start with a short plan of stages; give each the cheapest tier …" gets ", and mark
  expected tier changes inside a stage".
- `NEXT["claude"]`: add one sentence for the in-session case: "For a switch inside the session: ask
  with wrap_up, buttons 'Switched, continue' and 'Continue on <current model>'; change no model and
  start no session." Codex: the line only (the existing NEXT text already forbids changing models).
- A changed RULE makes `rule_installed` false until the block is rewritten (owner's yes, command in
  `docs/status.md`).

## 2. Skill (`skills/relay-plan/SKILL.md`)
- "When to use it": replace "Never ask to switch the model in the middle of a session" with a short
  section "Switching inside a stage" carrying decisions 1–3, 7–9 and the stop checklist below.
- Stop checklist inside a stage: finish and verify the subtask (checks green); no handoff below
  `switch_limit` (the context stays), handoff and recommendation line at or above it; the line;
  `wrap_up` buttons (Claude desktop) or nothing more (Codex, CLI).
- New examples:
  - plan with a switch point: `2. Implement the lock protocol — strong (lock protocol: concurrency), then standard for wiring and tests`;
  - down, below the limit: `Lock protocol done, tests green (14 OK). Рекомендую сменить модель на Claude Sonnet 5.5 (medium): the rest is wiring and tests. Context 62K: switch with /model here and say "continue".`;
  - up: `Рекомендую сменить модель на Claude Opus 5.5 (high): the race in the watcher survived two fixes (concurrency).`;
  - down, above the limit: same as the existing stage-boundary example, labelled "stage 2 (continued)".
- The Tiers line stays the source of model names and efforts.

## 3. Engine (`relay/rules.py`, `relay/config.py`, `relay/catalog.py`)
- `config.DEFAULTS["switch_limit"] = 100_000`.
- `mechanical_run`: keep the trigger. Reason text by context:
  `s.context < switch_limit` → "Switch with /model <name> in this session and continue."
  else → "Finish the step, write a handoff and continue on <name> in a new session."
  Add `context=s.context` to metrics. Action stays `switch_model`.
- `repeated_failures`: when the session model is standard or light and `catalog.stronger(...)`
  exists, set `model=<stronger slug>` (effort from the Tiers line for strong, if listed) and append
  "If the agent is stuck, a stronger model may help: <name>." to the reason. Action stays
  `stop_retrying`; the key does not change (no duplicate cards).
- `catalog.stronger(cat, agent, slug)`: the mirror of `cheaper` (one tier up, None for strong).
- Not in scope: parsing the agent's «Рекомендую сменить модель…» line in `live.py` (owner chose no).

## 4. Tests (`tests/test_relay.py`)
- `rule_block`: contains the in-stage stop text, `{switch}` resolved from config (default 100),
  no "Never switch the model mid-session"; Claude block has the wrap_up sentence, Codex block does not.
- `catalog.stronger`: light → standard → strong → None, unknown slug → None.
- `mechanical_run`: context below / above `switch_limit` gives the two reason texts.
- `repeated_failures`: standard model → `suggested.model` = strong slug; strong model → no model.
- Python suite stays green; `swift test` and the app build only if app code changes (none planned:
  cards already show `suggested.model`).

## 5. Docs
- AGENTS.md "Owner decisions": replace the stage-only wording with decision 1 in one line.
- `docs/status.md`: new ACTIVE block (what changed, what is unverified).
- README: the rule paragraph, if it states "only at stage boundaries".

## Not verified / risks
- The desktop app: that changing the model in the picker mid-session applies to the next turn of
  that session, and how a `wrap_up` button click then runs (on the new model?). Check live once
  after installing the rule.
- That a cache is per model (docs are silent); the 100K threshold is an estimate.
- Agents may stop too often or too rarely; measure with `relay usage` and the advice log for a week
  after install (count in-stage recommendations and the owner's answers).
- Codex `/model` mid-session behaviour with the paginated-history codex-cli 0.167 is not checked.
