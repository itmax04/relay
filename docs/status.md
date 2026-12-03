# relay — status (2026-11-07, on top of 7155f7c)

Rules and checks are in `AGENTS.md`.

## Model discovery (2026-11-17, not committed)
- `relay/catalog.py`: Claude models seen in transcripts (`message.model`, subagent calls included,
  collected in `live.Session.models_seen`) are remembered in `<state>/models_seen.json` (no rescans)
  and added to the catalog; tier from the family (opus strong, sonnet standard, haiku light; unknown
  family such as fable: standard + `tier_guessed`, name "Fable 5.2"). `model_tiers` still wins and
  confirms a guess. A dated variant of a known slug is that model; `<synthetic>`/non-claude ignored.
- `STAGE_TIERS` is gone: `catalog.stage_picks(agent, cfg)` takes the newest model per tier by slug
  version (Codex: ties by the cache's `priority`; "complex coding" in a description now means
  strong, so astra is the strong Codex model). A tier-guessed model is never picked until
  `model_tiers` confirms it. Config `stage_tiers` {agent: {tier: "slug" | ["slug","effort"]}} wins
  per tier. The "if /model lists gpt-6" second set is dropped. Efforts: strong high, standard medium,
  light low (falls back to the model's default when it does not support it).
- Engine (every 30 s scan): `_discover_models` sends one notice per new slug; `_check_stage_rules`
  sends one notice per change of the computed Tiers line when the installed block's line differs
  (`install.rule_stale`), remembered in the same state file. Advice only: nothing is rewritten.
- `/api/catalog` gains optional `tier_guessed`, `discovered`, `priority` fields; the app ignores them.
- Tests: `tests/test_discovery.py`; 124 Python tests OK, `swift test` 22 (2 skipped) OK.
- Review (Sonnet, standard tier, 1 pass) found and I fixed: bad `stage_tiers`/`model_tiers` types
  crashing the tick (typed guards, notice paths wrapped in try/except), a notice burst on first run
  (one batched notice), repeats when the state file is unwritable (in-memory `announced` set), a
  raw `startswith` hiding e.g. `claude-opus-5-50` (match only at `-`, `[`, `@`, `:`). Not fixed:
  a disabled notifier still marks notices as announced; `stage_tiers` uses the user config only
  (as `relay install` does), not the project one; `gpt-oss-120b`-style Codex slugs would parse as
  version 120; two engines at once can lose each other's state entries.
- NOT verified: a real macOS notification, a real `relay install` rewrite with the new line
  (the installed Codex block still names gpt-5.6, so the first engine start will announce it).

## relay-review skill (2026-11-17, not committed; installed on the owner's yes the same day)
- Why: reviews were 14% of Claude spend over 2026-11-03..17; 6 of 56 sdlc:reviewer runs on Opus
  made 393 calls (~60% of review spend). Disabling subagents would cost more (~85 vs 44.5 units).
- `skills/relay-review/SKILL.md`: tier with a named reason (standard default), two passes for strong
  (standard over the diff, strong over named hunks + uncertain findings), a narrow brief (diff,
  goal, risk focus, scope, ~15/25 call budget, output format), re-review of the fix diff only,
  explicit `model`/`effort` on every spawn (also for project agents like sdlc:reviewer).
- RULE review line and `relay-plan` point to it; tests 104 OK.
- Installed 2026-11-17: `relay install claude` and `relay install codex` linked the skill and rewrote
  both rule blocks (checked: "relay-review skill" in ~/.claude/CLAUDE.md and ~/.codex/AGENTS.md).
- NOT done: measuring the effect (compare review calls and Opus share a week before/after).
- Also designed, not built: model switch inside a stage, `docs/design/mid-stage-switch.md`
  (forecast −1.5…4.5% of Claude spend).

## ACTIVE: manual Codex, review inside the stage, tiers by real difficulty (2026-11-09)
- Codex: the agent ends with the recommendation line (model, effort, prompt) and the owner opens the
  session by hand. No `relay-next` tag in the Codex rule, the engine ignores Codex tags (no `next` card),
  the Continue sheet has no "Open in Codex". `relay/mcp.py` from branch
  `claude/session-confirmation-button-a61249` is deliberately NOT merged; `relay install|uninstall codex`
  removes its `[mcp_servers.relay]` block from `~/.codex/config.toml`.
- Claude: `install.NEXT["claude"]` and `relay-plan` step 4 carried over from that branch
  (`wrap_up` + `start_session` in the desktop app, the tag in the CLI).
- Review: never a stage or a session. The agent runs it before stopping (Claude: Agent tool; Codex:
  `spawn_agent` with `fork_turns: "none"` and explicit model and effort), tier by the change's risk.
- Guard Stop hook now asks for the full recommendation line, not only "start a new session".
- `relay run` (Codex dispatcher, picks a model per step for processes it starts) is unchanged.
- Installed rule blocks are updated only on the owner's yes, from this checkout:
  `python3 -c "from relay import install; [install._put_rule(a, install.TARGETS[a]['instructions']()) for a in ('claude','codex')]; install._drop_codex_mcp()"`
- `~/Developer/lingo/docs/process/CODEX.md` §5 still names a fresh Codex session as the reviewer; the
  rule treats a subagent with no parent history as equal, the text there is not changed.

## Opt-in: disable agent progress summaries (2026-11-09, not committed)
- `relay install claude --no-agent-summaries` sets `env.CLAUDE_CODE_DISABLE_AGENT_PROGRESS_SUMMARIES="1"` in
  settings.json (merge with backup, default off); uninstall removes only that key; `status("claude")` reports
  `agent_summaries_disabled`. 2 tests.
- Verified: the string is NOT in the 2.1.317 binary or in the changelog up to 2.1.319; it IS in the 2.1.319
  darwin-arm64 binary (an undocumented env list, effective only for the value "1"). So it needs Claude Code
  2.1.319+; install prints a note on older versions. The installed CLI is 2.1.317.
- Unverified: that it really stops the `agent_summary` side-queries, the savings (unmeasured: compare
  `relay usage` over comparable days before and after), and whether the Claude desktop app honours it.
- Not applied to the real `~/.claude/settings.json`. The gist's Bun preload is deliberately not used.

## Third-party skill pack (Claude Code session, 2026-11-07, not committed yet)
- Six small MIT skills copied unchanged into `skills/<name>/` with the upstream `LICENSE`; source
  repo and pinned commit of each in `skills/THIRD_PARTY.md`: `ponytail` (DietrichGebert/ponytail),
  `diagnosing-bugs`, `grilling`, `tdd`, `writing-for-agents` (mattpocock/skills),
  `verification-before-completion` (obra/superpowers). The six `SKILL.md` are ~32 KB, ~40 KB with
  their supporting files (a skill's extra files load only when the skill reads them).
  Owner's choice: a pack of small skills, not one merged skill (a skill loads whole into context).
- `relay install claude|codex` links every `skills/*` with a `SKILL.md` into `~/.claude/skills` /
  `~/.agents/skills`. Only relay links (symlink to `skills/<same name>` of a relay checkout) are
  replaced or removed; a foreign file, directory or link with the same name is skipped and printed.
  `uninstall` removes every relay link in the folder, also for skills no longer shipped.
- `/api/agents`: new `skills_linked` and `skills_missing` (bundled skills without a relay link);
  `skill_linked` / `plan_skill_linked` stay. Settings → Agents shows "Skill pack" and the install
  command when something is missing.
- NOT done: the real `relay install` on the owner's Mac (needs the owner's "yes"); the effect on
  usage is to be measured with `relay usage` for a week before and after the install.
- `tdd` points to `codebase-design` and `code-review` from its repo; they are not in the pack, and in
  Claude Code `code-review` is Claude Code's own built-in skill.

## Stage rule and relay-plan skill (Claude Code session, 2026-11-03, commits 792ec2a + next)
- `relay install claude|codex` writes a managed block (`<!-- relay:plan-rule begin/end -->`) to
  `~/.claude/CLAUDE.md` / `~/.codex/AGENTS.md`: plan stages with a tier each, stop only when the tier
  changes or the context passes `soft_limit`, continue in a new session from the handoff. Models per
  tier: computed by `catalog.stage_picks` (see "Model discovery"); the limit: user `soft_limit`.
  `--no-rule` skips the block, uninstall removes it, broken markers are left alone.
  Skill `skills/relay-plan` (examples, no model names) is linked like relay-handoff.
- `/api/agents`: `rule_installed` (block present and current; an outdated block counts as missing,
  rerun install) and `plan_skill_linked`; Settings → Agents shows "Stage rule" / "Plan skill".
- Installed for real by the owner's "yes" on 2026-11-03 (backups `*.relay-backup-20261103-191154`).
  Live Codex check (gpt-5.6-terra, read-only scratch dir): quotes the block, a small question gets a
  plain answer, a multi-stage task gets a plan with tiers after reading the skill.
- NOT verified: stop at a stage boundary and at the context limit in a real project. Changing
  `soft_limit` in Settings does not rewrite the block; rerun `relay install`.
- Open: rule says "Haiku 5.5 low" but the catalog lists no effort levels for Haiku.
- 2026-11-07: every session that ends with work left (stage boundary, context
  limit, finished step with a next one) must end with one line: next stage, tier → model + effort,
  "in a new session", and a concrete prompt (`RULE` in `relay/install.py`, format and examples in
  `skills/relay-plan`, `skills/relay-handoff` points to it). Installed:
  Block rewritten in both agents on the owner's "yes" (backups `*.relay-backup-20261107-120734`).

## Token-skills research (2026-11-07)
- Decision: ABVX `token-efficient-execution` added to the pack; Galvarcus (GPL-3.0), Token Optimizer
  (noncommercial), Caveman, RTK rejected. Full notes: `.relay/token-skills-research.md` (local).

## Phases
| Phase | What | State |
|---|---|---|
| 0 | Context guard hooks (soft 150K / hard 300K), relay-handoff skill, usage reports, Claude status line → quota | done (1e9d9a4) |
| 1 | `relay watch` engine: live tailing, rules, Groq advisor, local API + SSE, advice log with outcomes | done (f51ab78) |
| 2 | SwiftUI menu-bar app (thin client) | working version (9bc171c … 6b2950f) |
| 3 | Dispatcher `relay run`, Codex only | v1 (c44fc75) and v1.1 hardening (7155f7c), see `docs/design/dispatcher.md` |

## Verified
- Python tests 91 OK; `swift test` 21 OK + 2 skipped; `app/scripts/build.sh` builds (2026-11-07).
- Engine on real logs: sessions, context, soft/hard context advice; Codex stale quota ignored.
- App screens Now, Suggestions, Quotas, Report, Settings, popover with live data (screenshots).
- Groq key added from the app (Keychain service `relay.groq`, account `test`);
  `relay advisor check` → all three chain models OK.
- Claude guard hook fires live (Stop asks for a handoff above 150K).
- Continue sheet: hang fixed in 6b2950f (projectRoot looped forever at "/" for cwds with no
  .git/.relay ancestor, e.g. ~/Downloads). The owner clicked the real card button: the sheet opens.

## Not verified yet
1. A real LLM advice from Groq. All advice so far comes from rules. This is the main gap: run
   `relay watch` for a day on real sessions, check `advice.jsonl` (state dir
   `~/.local/state/relay/`) for advisor items, and have the owner mark them Useful/Wrong.
2. Claude quota: needs one reply in an interactive `claude` session (status line writes
   `quota.jsonl`). The app shows "?" and a hint until then.
3. Codex hooks: owner has to trust them in Codex `/hooks` (installed by `relay install codex`).
4. macOS notifications (osascript, high severity only, 1/h per session+rule).
5. In the UI: Useful/Wrong buttons (same client call as a passing live test), "Open in Codex",
   removing a Groq key.
6. A Codex model chip on a card (no active Codex session at the time; unit test only).

## Known small issues
- The main window opens on the desktop Space even when the owner is in a fullscreen app Space,
  so it seems to "disappear". `MenuBarView` calls `openWindow(id: "main")` +
  `NSApp.activate` on every Continue request; consider moving the window to the active Space.
- Terminal launch scripts (`TerminalLauncher` in `app/Sources/RelayApp/Services.swift`) rely on
  the login shell's PATH to find `claude` / `codex`; resolve absolute paths or prepend
  `/opt/homebrew/bin:/usr/local/bin`.
- Advice text is English from the engine (localise by `rule` later). README main text is Russian.

## Next, in order
1. Owner: one message in interactive `claude`; trust hooks in `codex` `/hooks`.
2. Watch for the first real Groq advice (above, item 1); fix whatever the live run shows.
3. The two small issues above (each a small, separate commit).
4. Dispatcher: the v1.1 acceptance run (scratch repo with Copy/Setup/Baseline, a baseline failure
   with 0 Codex calls, detach + resume after `kill`) is not recorded; `~/.local/state/relay/runs/`
   had only two toy runs from 2026-11-03 on 2026-11-07. Then Claude (`claude -p`) as a second agent;
   open: whether its stream-json carries rate-limit info.
5. Later: owner designs the look (`Theme.swift` only); Russian strings in the catalog.

## Next session on one click (implemented 2026-11-07, design: `docs/design/next-session.md`)
- Engine reads the `<!-- relay-next {...} -->` tag from Claude/Codex assistant messages (`live.parse_next`),
  rule `next` makes a `new_session` card with `suggested.prompt`; notifier fires for it.
- App: Continue sheet uses the agent's prompt, passes `--effort` to Claude, own agent is the default button.
- Verified: 100 Python tests, `swift test` (20 + 2 skipped), `app/scripts/build.sh`.
- Not verified: live run against the real engine and a sheet screenshot (worktree; engine on :8765 is the
  main checkout's). The RULE text changed, so `rule_installed` is false until the block is rewritten
  from main (command in the design doc, needs the owner's yes). Merge to main pending.

## Facts worth keeping (checked in official docs 2026-11-02/03)
- No hook or MCP server can change an agent's model or effort. Hooks can inject context and block
  a prompt/Stop. Real control only by owning the agent: Claude Agent SDK (setModel, interrupt) or
  Codex app-server (`turn/start` with model+effort). The SDK with claude.ai login is for personal use only.
- Claude quota sources: the CLI status line `rate_limits.{five_hour,seven_day}` (Pro/Max, after the
  first response) and the TS Agent SDK `/usage` (experimental). The desktop app does not run the
  status line.
- Advice delivery costs: the app and notifications cost the agent nothing; advice injected through a
  hook becomes part of the agent's context and counts against its quota.
