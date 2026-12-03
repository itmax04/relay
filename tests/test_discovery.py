"""Model discovery: transcripts add Claude models, stage tiers come from the catalog, one notice per change."""
import io
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from relay import catalog, config, install, live, notify, watch  # noqa: E402


def call(model, n=1, sidechain=False):
    return {"type": "assistant", "sessionId": "s1", "isSidechain": sidechain, "requestId": f"r{n}{model}",
            "timestamp": "2026-11-17T10:00:00Z", "cwd": "/x",
            "message": {"id": f"m{n}{model}", "role": "assistant", "model": model, "content": [],
                        "usage": {"input_tokens": 10, "output_tokens": 5}}}


class Env(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.home = self._t.name
        p = mock.patch.dict(os.environ, {"HOME": self.home, "RELAY_STATE_DIR": os.path.join(self.home, "state")})
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self._t.cleanup)

    def write(self, rel, text):
        path = os.path.join(self.home, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        return path

    def codex_cache(self, models):
        self.write(".codex/models_cache.json", json.dumps({"models": [
            {"slug": s, "display_name": s, "visibility": "list", "priority": pr, "description": d,
             "supported_reasoning_levels": [{"effort": e} for e in ("low", "medium", "high")]}
            for s, d, pr in models]}))


class DiscoveryTests(Env):
    def test_version_and_slug_parsing(self):
        self.assertEqual(catalog.version("claude-fable-5-2"), (5, 2))
        self.assertEqual(catalog.version("claude-opus-5-5-20260101"), (5, 5))
        self.assertEqual(catalog.version("claude-3-5-sonnet-20241022"), (3, 5))
        self.assertEqual(catalog.version("gpt-6.1-sol"), (6, 1))
        self.assertEqual(catalog.version("nothing"), ())
        for bad in ("<synthetic>", "gpt-6", None, 5, ""):
            self.assertIsNone(catalog.claude_slug(bad))

    def test_unknown_family_is_standard_and_flagged(self):
        m = {x["slug"]: x for x in catalog.claude_models("/nonexistent", seen=["claude-fable-5-2", "<synthetic>"])}
        f = m["claude-fable-5-2"]
        self.assertEqual((f["name"], f["tier"], f["tier_guessed"]), ("Fable 5.2", "standard", True))
        self.assertEqual(len(m), 4)  # synthetic ignored

    def test_known_family_guessed_without_flag(self):
        m = {x["slug"]: x for x in catalog.claude_models(
            "/nonexistent", seen=["claude-opus-5-6", "claude-haiku-6-0", "claude-sonnet-5-5-20260301"])}
        self.assertEqual((m["claude-opus-5-6"]["tier"], m["claude-opus-5-6"]["name"]), ("strong", "Opus 5.6"))
        self.assertFalse(m["claude-opus-5-6"]["tier_guessed"])
        self.assertEqual((m["claude-haiku-6-0"]["tier"], m["claude-haiku-6-0"]["efforts"]), ("light", []))
        self.assertNotIn("claude-sonnet-5-5-20260301", m)  # dated variant of a built-in model

    def test_config_tier_override_wins_and_confirms(self):
        cat = catalog.load({"model_tiers": {"claude-fable-5-2": "strong", "claude-opus-5-5": "light"}},
                           seen=["claude-fable-5-2"])
        m = {x["slug"]: x for x in cat["claude"]}
        self.assertEqual(m["claude-fable-5-2"]["tier"], "strong")
        self.assertNotIn("tier_guessed", m["claude-fable-5-2"])
        self.assertEqual(m["claude-opus-5-5"]["tier"], "light")

    def test_record_seen_persists_and_reports_once(self):
        self.assertEqual(catalog.record_seen(["claude-fable-5-2", "<synthetic>"], 5), ["claude-fable-5-2"])
        self.assertEqual(catalog.record_seen(["claude-fable-5-2"], 6), [])
        self.assertIn("claude-fable-5-2", catalog.load({})["claude"][-1]["slug"])  # read back from the state file

    def test_session_collects_models_including_subagents(self):
        path = os.path.join(self.home, "s1.jsonl")
        with open(path, "w") as f:
            for d in (call("claude-fable-5-2"), call("claude-haiku-5-5", 2, sidechain=True)):
                f.write(json.dumps(d) + "\n")
        s = live.Session("claude", path)
        live.Tailer()._read(s, 0, os.path.getsize(path))
        self.assertEqual(s.models_seen, {"claude-fable-5-2", "claude-haiku-5-5"})


class StageTierTests(Env):
    def test_newest_per_tier_claude(self):
        picks = catalog.stage_picks("claude", {}, catalog.load({}, seen=["claude-opus-5-6", "claude-sonnet-5-4"]))
        self.assertEqual(picks, {"strong": ("claude-opus-5-6", "high"), "standard": ("claude-sonnet-5-5", "medium"),
                                 "light": ("claude-haiku-5-5", "low")})

    def test_guessed_model_is_never_picked(self):
        picks = catalog.stage_picks("claude", {}, catalog.load({}, seen=["claude-fable-9-0"]))
        self.assertEqual(picks["standard"][0], "claude-sonnet-5-5")
        cfg = {"model_tiers": {"claude-fable-9-0": "standard"}}
        self.assertEqual(catalog.stage_picks("claude", cfg, catalog.load(cfg, seen=["claude-fable-9-0"]))
                         ["standard"][0], "claude-fable-9-0")

    def test_newest_per_tier_codex_from_cache(self):
        self.codex_cache([("gpt-6.1-terra", "Efficient model", 2), ("gpt-6.1-sol", "Previous generation model for coding", 1),
                          ("gpt-6-astra", "Previous generation model for complex coding and professional work.", 3),
                          ("gpt-6-luna", "Fast and affordable model for easier tasks.", 6),
                          ("gpt-5.6-luna", "Legacy fast model for simpler tasks.", 9),
                          ("gpt-5.6-sol", "Legacy model for coding", 7)])
        p = catalog.stage_picks("codex", {})
        self.assertEqual({t: s for t, (s, _) in p.items()},
                         {"strong": "gpt-6-astra", "standard": "gpt-6.1-sol", "light": "gpt-6-luna"})  # tie 6.1: priority
        self.assertEqual([e for _, e in (p["strong"], p["standard"], p["light"])], ["high", "medium", "low"])

    def test_config_stage_tiers_override_per_tier(self):
        cfg = {"stage_tiers": {"claude": {"strong": "claude-sonnet-5-5", "light": ["claude-haiku-5-5", "medium"]}}}
        p = catalog.stage_picks("claude", cfg, catalog.load({}))
        self.assertEqual(p["strong"], ("claude-sonnet-5-5", "high"))
        self.assertEqual(p["light"], ("claude-haiku-5-5", "medium"))
        self.assertEqual(p["standard"], ("claude-sonnet-5-5", "medium"))  # untouched tier stays computed

    def test_stage_tiers_line_and_install(self):
        config.save_user({"stage_tiers": {"claude": {"strong": ["claude-opus-5-5", "max"]}}})
        self.assertIn("strong = Opus 5.5 max", catalog.stage_tiers("claude"))
        install.install("claude")
        self.assertFalse(install.rule_stale("claude"))
        config.save_user({"stage_tiers": {"claude": {"strong": ["claude-opus-5-5", "high"]}}})
        self.assertTrue(install.rule_stale("claude"))


class NoticeTests(Env):
    def engine(self):
        self.sent = getattr(self, "sent", [])
        tailer = live.Tailer(discover=lambda a, s: [])
        e = watch.Engine(config.load("/nonexistent"), use_llm=False, tailer=tailer, out=io.StringIO(),
                         notifier=notify.Notifier(True, send=lambda *a: self.sent.append(a)))
        return e

    def feed(self, e, *models):
        path = os.path.join(self.home, f"s{len(e.tailer.sessions)}.jsonl")
        with open(path, "w") as f:
            for i, m in enumerate(models):
                f.write(json.dumps(call(m, i)) + "\n")
        s = live.Session("claude", path)
        live.Tailer()._read(s, 0, os.path.getsize(path))
        e.tailer.sessions[path] = s

    def test_new_model_announced_once_across_restarts(self):
        e = self.engine()
        self.feed(e, "claude-fable-5-2", "claude-opus-5-5", "<synthetic>")
        e._discover_models(time.time())
        e._discover_models(time.time())
        self.assertEqual(len(self.sent), 1)
        self.assertIn("claude-fable-5-2", self.sent[0][2])
        self.assertIn("tier guessed: standard", self.sent[0][2])
        e2 = self.engine()  # restart: the state file remembers it
        self.feed(e2, "claude-fable-5-2")
        e2._discover_models(time.time())
        self.assertEqual(len(self.sent), 1)
        self.feed(e2, "claude-fable-5-3")
        e2._discover_models(time.time())
        self.assertEqual(len(self.sent), 2)

    def test_stale_rule_announced_once_per_change(self):
        install.install("claude")
        e = self.engine()
        e._check_stage_rules()
        self.assertEqual(self.sent, [])  # current block: silent
        config.save_user({"stage_tiers": {"claude": {"strong": ["claude-opus-5-5", "max"]}}})
        e._check_stage_rules()
        e._check_stage_rules()
        self.assertEqual(len(self.sent), 1)
        self.assertIn("relay install claude", self.sent[0][2])
        config.save_user({"stage_tiers": {"claude": {"strong": ["claude-opus-5-5", "xhigh"]}}})
        e._check_stage_rules()
        self.assertEqual(len(self.sent), 2)  # a new computed line is news again
        install.install("claude")
        e._check_stage_rules()
        self.assertEqual(len(self.sent), 2)
        self.assertNotIn("claude", catalog.read_state()["stale"])

    def test_first_run_batches_old_models_into_one_notice(self):
        e = self.engine()
        self.feed(e, "claude-sonnet-4-5", "claude-opus-4-1", "claude-fable-5-2")
        e._discover_models(time.time())
        self.assertEqual(len(self.sent), 1)
        self.assertIn("fable", self.sent[0][2].lower())

    def test_unwritable_state_does_not_repeat_notices(self):
        install.install("claude")
        config.save_user({"stage_tiers": {"claude": {"strong": ["claude-opus-5-5", "max"]}}})
        e = self.engine()
        self.feed(e, "claude-fable-5-2")
        with mock.patch.object(catalog, "write_state", return_value=False):
            for _ in range(3):
                e._check_stage_rules()
                e._discover_models(time.time())
        self.assertEqual(len(self.sent), 2)  # one stale notice, one new model

    def test_bad_config_types_do_not_crash(self):
        for bad in ("x", ["a"], 5, {"claude": "x"}, {"claude": ["a"]}):
            catalog.stage_picks("claude", {"stage_tiers": bad}, catalog.load({"model_tiers": bad}))
        self.assertIsNotNone(catalog.stage_tiers("claude", {"stage_tiers": "x", "model_tiers": []}))

    def test_tick_survives_notice_failure(self):
        e = self.engine()
        with mock.patch.object(e, "_check_stage_rules", side_effect=ValueError("boom")), \
                mock.patch.object(watch, "read_codex_quota", return_value=None):
            e.tick()
        self.assertIn("stage rule check failed", e.out.getvalue())

    def test_known_slug_match_needs_a_boundary(self):
        cat = {"claude": catalog.claude_models("/nonexistent")}
        self.assertIsNotNone(catalog.find(cat, "claude", "claude-opus-5-5-20260101"))
        self.assertIsNone(catalog.find(cat, "claude", "claude-opus-5-50"))

    def test_no_rule_block_no_notice(self):
        self.engine()._check_stage_rules()
        self.assertEqual(self.sent, [])

    def test_disabled_notifier_sends_nothing(self):
        e = self.engine()
        e.notifier.enabled = False
        self.feed(e, "claude-fable-5-2")
        e._discover_models(time.time())
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
