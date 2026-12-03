"""Models the owner can switch to, with a coarse tier (strong / standard / light) and effort levels.

Codex: ~/.codex/models_cache.json, written by the Codex CLI itself; tiers are guessed from the
model descriptions. Claude: no local catalog exists, so a dated built-in list is used, and
~/.config/relay/claude_models.json replaces it when present (same shape as CLAUDE_MODELS). Models
the engine sees in Claude Code transcripts (message.model) are remembered in the state dir and added
with a tier guessed from the family (opus strong, sonnet standard, haiku light, others standard and
flagged tier_guessed until config "model_tiers" confirms them).

The stage rule's models are computed here: the newest model of each tier (stage_picks).
"""
import json
import os
import re

from relay import config

CLAUDE_MODELS = {
    "as_of": "2026-11-02",
    "source": "models seen in this Mac's Claude Code transcripts and the Claude Code model list",
    "models": [
        {"slug": "claude-opus-5-5", "name": "Opus 5.5", "alias": "opus", "tier": "strong",
         "efforts": ["low", "medium", "high", "xhigh", "max"]},
        {"slug": "claude-sonnet-5-5", "name": "Sonnet 5.5", "alias": "sonnet", "tier": "standard",
         "efforts": ["low", "medium", "high", "xhigh", "max"]},
        {"slug": "claude-haiku-5-5", "name": "Haiku 5.5", "alias": "haiku", "tier": "light", "efforts": []},
    ],
}

TIERS = ("light", "standard", "strong")
TIER_EFFORT = {"strong": "high", "standard": "medium", "light": "low"}
FAMILY_TIER = {"opus": "strong", "sonnet": "standard", "haiku": "light"}
_STRONG = re.compile(r"frontier|most demanding|most capable|complex coding", re.I)
_LIGHT = re.compile(r"fast and (affordable|efficient)|easier tasks|lightweight", re.I)


def _codex_tier(description):
    if _STRONG.search(description or ""):
        return "strong"
    if _LIGHT.search(description or ""):
        return "light"
    return "standard"


def codex_models(path=None):
    path = path or config.home(".codex", "models_cache.json")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    out = []
    for m in data.get("models") or []:
        if not isinstance(m, dict) or m.get("visibility") not in (None, "list") or not m.get("slug"):
            continue
        out.append({"slug": m["slug"], "name": m.get("display_name") or m["slug"],
                    "tier": _codex_tier(m.get("description")), "description": m.get("description") or "",
                    "efforts": [e.get("effort") for e in m.get("supported_reasoning_levels") or []
                                if isinstance(e, dict) and e.get("effort")],
                    "default_effort": m.get("default_reasoning_level"),
                    "priority": m.get("priority") if isinstance(m.get("priority"), (int, float)) else 1e9})
    return out


_VERSION = re.compile(r"\d+(?:[.-]\d{1,2}(?!\d))*")


def version(slug):
    """Version from a slug as a tuple: claude-fable-5-2 -> (5, 2), gpt-6.1-sol -> (6, 1); () when none."""
    for tok in _VERSION.findall(slug or ""):
        if len(tok) < 8:  # an 8-digit date such as 20251101 is not a version
            return tuple(int(x) for x in re.split(r"[.-]", tok))
    return ()


def claude_slug(raw):
    """A Claude model slug from a transcript's message.model, or None for synthetic and foreign values."""
    if not isinstance(raw, str):
        return None
    raw = raw.strip().lower()
    return raw if re.fullmatch(r"claude-[a-z0-9][a-z0-9.-]*", raw) else None


def _family(slug):
    for tok in slug.split("-")[1:]:
        if tok.isalpha():
            return tok
    return ""


def _discovered(slug, template):
    """A catalog entry for a slug found in transcripts: tier guessed from the family."""
    fam = _family(slug)
    tier = FAMILY_TIER.get(fam)
    ver = ".".join(str(n) for n in version(slug))
    name = " ".join(p for p in (fam.capitalize() or slug, ver) if p)
    return {"slug": slug, "name": name, "tier": tier or "standard", "tier_guessed": tier is None,
            "discovered": True, "efforts": [] if tier == "light" else list(template.get("efforts") or [])}


def claude_models(path=None, seen=()):
    """Built-in list or the user's file, plus models from `seen` slugs that it does not name."""
    path = path or config.home(".config", "relay", "claude_models.json")
    data = CLAUDE_MODELS
    try:
        with open(path, encoding="utf-8") as f:
            loaded = json.load(f)
        if isinstance(loaded, dict) and isinstance(loaded.get("models"), list):
            data = loaded
    except (OSError, ValueError):
        pass
    out = [dict(m, name=m.get("name") or m.get("alias") or m["slug"]) for m in data["models"] if m.get("slug")]
    template = next((m for m in out if m.get("tier") == "standard"), {"efforts": []})
    for raw in sorted(seen):
        slug = claude_slug(raw)
        if slug and not find({"claude": out}, "claude", slug):  # a dated variant of a known slug is that model
            out.append(_discovered(slug, template))
    return out


def seen_path():
    return os.path.join(config.state_dir(), "models_seen.json")


def read_state():
    """{"seen": {slug: first_seen_ts}, "stale": {agent: rule line already announced}}; empty when unreadable."""
    try:
        with open(seen_path(), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    return {"seen": d.get("seen") if isinstance(d.get("seen"), dict) else {},
            "stale": d.get("stale") if isinstance(d.get("stale"), dict) else {}}


def write_state(state):
    """True when written; the engine keeps an in-memory copy of what it announced for when this fails."""
    path = seen_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=1)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def record_seen(raw_slugs, now=None, state=None):
    """Remember Claude slugs seen in transcripts; returns the slugs not remembered before.

    Persisted, so the next start does not rescan transcripts and a slug is reported only once.
    """
    state = state or read_state()
    new = []
    for raw in sorted({claude_slug(r) for r in raw_slugs} - {None}):
        if raw not in state["seen"]:
            state["seen"][raw] = now or 0
            new.append(raw)
    if new:
        write_state(state)
    return new


def _pick_newest(models, tier):
    best = None
    for m in models:
        if m["tier"] != tier or m.get("tier_guessed"):  # an unconfirmed guess never becomes a stage model
            continue
        key = (version(m["slug"]), -m.get("priority", 1e9))
        if best is None or key > best[0]:
            best = (key, m)
    return best[1] if best else None


def _effort(model, tier):
    want = TIER_EFFORT[tier]
    efforts = model.get("efforts") or []
    if want in efforts or not efforts:
        return want
    return model.get("default_effort") or efforts[0]


def stage_picks(agent, cfg=None, cat=None):
    """{tier: (slug, effort)} for the stage rule: the newest model of each tier, then config "stage_tiers".

    config "stage_tiers" is {agent: {tier: "slug" or ["slug", "effort"]}} and wins for the tiers it names.
    """
    cfg = config.load_user() if cfg is None else cfg
    cat = cat if cat is not None else load(cfg)
    models = cat.get(agent) or []
    out = {}
    for tier in TIERS:
        m = _pick_newest(models, tier)
        if m:
            out[tier] = (m["slug"], _effort(m, tier))
    st = cfg.get("stage_tiers")
    over = st.get(agent) if isinstance(st, dict) else None
    over = over if isinstance(over, dict) else {}
    for tier in TIERS:
        v = over.get(tier)
        if isinstance(v, str) and v:
            m = find(cat, agent, v)
            out[tier] = (v, _effort(m, tier) if m else TIER_EFFORT[tier])
        elif isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(x, str) and x for x in v):
            out[tier] = (v[0], v[1])
    return out


def stage_tiers(agent, cfg=None):
    """One line naming the model and effort per tier, e.g. "strong = Opus 5.5 high; ..."."""
    cfg = config.load_user() if cfg is None else cfg
    cat = load(cfg)
    names = {m["slug"]: m["name"] for m in cat.get(agent) or []}
    picks = stage_picks(agent, cfg, cat)
    line = "; ".join(f"{t} = {names.get(picks[t][0], picks[t][0])} {picks[t][1]}" for t in reversed(TIERS) if t in picks)
    return line or "no model list found, ask the owner which model to use"


def load(cfg=None, seen=None):
    """{agent: [model, ...]}: config "model_tiers" ({slug: tier}) applied on top, which also confirms a guess."""
    overrides = (cfg or {}).get("model_tiers")
    overrides = overrides if isinstance(overrides, dict) else {}
    if seen is None:
        seen = read_state()["seen"]
    cat = {"claude": claude_models(seen=seen), "codex": codex_models()}
    for models in cat.values():
        for m in models:
            if overrides.get(m["slug"]) in TIERS:
                m["tier"] = overrides[m["slug"]]
                m.pop("tier_guessed", None)
    return cat


def find(cat, agent, slug):
    for m in cat.get(agent) or []:
        if m["slug"] == slug or (slug or "")[len(m["slug"]):][:1] in ("-", "[", "@", ":") \
                and (slug or "").startswith(m["slug"]):  # dated or suffixed variant, e.g. -20260101 or [1m]
            return m
    return None


def cheaper(cat, agent, slug):
    """The best model one tier below `slug`, or None."""
    cur = find(cat, agent, slug)
    if not cur or cur["tier"] == "light":
        return None
    want = TIERS[TIERS.index(cur["tier"]) - 1]
    for m in cat.get(agent) or []:
        if m["tier"] == want:
            return m
    return None
