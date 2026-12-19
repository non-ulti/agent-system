import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import statusline as sl

ANSI = re.compile(r"\x1b\[[0-9;]*m")


def strip(s):
    return ANSI.sub("", s)


class TestStatusline(unittest.TestCase):
    def test_format_tokens(self):
        self.assertEqual(sl.format_tokens(None), "—")
        self.assertEqual(sl.format_tokens(0), "0")
        self.assertEqual(sl.format_tokens(500), "500")
        self.assertEqual(sl.format_tokens(999), "999")
        self.assertEqual(sl.format_tokens(1000), "1k")
        self.assertEqual(sl.format_tokens(1500), "1.5k")
        self.assertEqual(sl.format_tokens(15000), "15k")
        self.assertEqual(sl.format_tokens(15500), "15.5k")
        self.assertEqual(sl.format_tokens(1_200_000), "1.2M")
        self.assertEqual(sl.format_tokens(2_000_000), "2M")

    def test_bar_fill(self):
        self.assertEqual(sl.bar_fill(0), 0)
        self.assertEqual(sl.bar_fill(8), 2)     # 0.08*20=1.6 -> round 2
        self.assertEqual(sl.bar_fill(50), 10)
        self.assertEqual(sl.bar_fill(80), 16)
        self.assertEqual(sl.bar_fill(100), 20)
        self.assertEqual(sl.bar_fill(120), 20)  # 클램프
        self.assertEqual(sl.bar_fill(-5), 0)    # 클램프

    def test_pick_color(self):
        self.assertEqual(sl.pick_color(0), sl.GREEN)
        self.assertEqual(sl.pick_color(49), sl.GREEN)
        self.assertEqual(sl.pick_color(50), sl.ORANGE)
        self.assertEqual(sl.pick_color(79), sl.ORANGE)
        self.assertEqual(sl.pick_color(80), sl.RED)
        self.assertEqual(sl.pick_color(100), sl.RED)

    def test_make_bar(self):
        bar = sl.make_bar(8)
        # 색코드 제거 후 20칸, 앞 2칸 채움
        self.assertEqual(strip(bar), "██" + "░" * 18)
        self.assertIn(sl.GREEN, bar)  # 8% -> 초록


    def test_branch_from_worktree(self):
        data = {"workspace": {"git_worktree": "feature-x"}}
        self.assertEqual(sl.branch_from_worktree(data), "feature-x")
        self.assertIsNone(sl.branch_from_worktree({}))
        self.assertIsNone(sl.branch_from_worktree({"workspace": {}}))

    def test_branch_from_git_non_repo(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(sl.branch_from_git(d))
        self.assertIsNone(sl.branch_from_git(None))

    def test_branch_from_git_real_repo(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["git", "init", "-b", "my-branch", d],
                           capture_output=True, check=True)
            self.assertEqual(sl.branch_from_git(d), "my-branch")

    def test_resolve_branch_prefers_worktree(self):
        data = {"workspace": {"git_worktree": "wt"}, "cwd": "/tmp"}
        self.assertEqual(sl.resolve_branch(data), "wt")

    FULL = {
        "model": {"display_name": "Opus 4.8"},
        "effort": {"level": "high"},
        "cost": {"total_cost_usd": 0.0123},
        "context_window": {
            "used_percentage": 8,
            "total_input_tokens": 15500,
            "total_output_tokens": 1200,
        },
        "rate_limits": {"five_hour": {"used_percentage": 23.5}},
        "workspace": {"git_worktree": "feature-x"},
        "cwd": "/tmp",
    }

    def test_render_full(self):
        lines = strip(sl.render(self.FULL)).split("\n")
        self.assertEqual(
            lines[0], "feature-x · Opus 4.8 · high · $0.012 · ↑15.5k ↓1.2k")
        self.assertEqual(
            lines[1],
            "ctx ██░░░░░░░░░░░░░░░░░░ 8% · usage(24%)",
        )

    def test_format_reset_days(self):
        now = int(sl.time.time())
        self.assertEqual(sl.format_reset(now + 3 * 86400 + 4 * 3600 + 120), "3d4h")
        self.assertEqual(sl.format_reset(now + 2 * 3600 + 610), "2h10m")

    def test_render_seven_day(self):
        now = int(sl.time.time())
        data = {"rate_limits": {
            "five_hour": {"used_percentage": 23.5},
            "seven_day": {"used_percentage": 41.2,
                          "resets_at": now + 3 * 86400 + 4 * 3600 + 120},
        }}
        self.assertEqual(strip(sl.render(data)),
                         "usage(24%) · week ████░░░░░░ 41% (3d4h left)")

    def test_render_seven_day_only(self):
        data = {"rate_limits": {"seven_day": {"used_percentage": 10}}}
        self.assertEqual(strip(sl.render(data)), "week █░░░░░░░░░ 10%")

    def test_render_omits_missing_effort_and_cost(self):
        data = {"model": {"display_name": "Opus"}, "workspace": {"git_worktree": "b"}}
        self.assertEqual(strip(sl.render(data)), "b · Opus")

    def test_render_no_context_window_drops_second_line(self):
        data = {"model": {"display_name": "Opus"}}
        self.assertEqual(strip(sl.render(data)), "Opus")

    def test_render_null_tokens_shows_dash(self):
        data = {"context_window": {"used_percentage": 8}}
        line2 = strip(sl.render(data))
        self.assertIn("↑— ↓—", line2)

    def test_render_no_rate_limits(self):
        data = {"context_window": {"used_percentage": 8,
                                   "total_input_tokens": 100,
                                   "total_output_tokens": 50}}
        out = strip(sl.render(data))
        self.assertNotIn("usage(", out)
        self.assertNotIn("week", out)

    def test_render_empty_data(self):
        self.assertEqual(sl.render({}), "")

    # --- 모델별 주간 한도 (사용량 API) ---
    USAGE = {
        "limits": [
            {"kind": "session", "percent": 3, "resets_at": "2026-12-19T12:10:00+00:00"},
            # scope_key가 있어도 weekly_scoped가 아니면 고르지 않아야 한다
            {"kind": "weekly_all", "percent": 0, "scope_key": "all",
             "resets_at": "2026-12-22T06:00:00+00:00"},
            {"kind": "weekly_scoped", "percent": 1, "scope_key": "fable",
             "resets_at": "2026-12-22T06:00:00+00:00",
             "scope": {"model": {"id": None, "display_name": "Fable"}}},
        ],
    }

    def test_extract_scoped_limits(self):
        self.assertEqual(sl.extract_scoped_limits(self.USAGE), [
            {"name": "Fable", "percent": 1, "resets_at": 1797919200},
        ])

    def test_extract_scoped_limits_scope_key_fallback(self):
        usage = {"limits": [{"kind": "weekly_scoped", "percent": 5, "scope_key": "sonnet"}]}
        self.assertEqual(sl.extract_scoped_limits(usage),
                         [{"name": "sonnet", "percent": 5, "resets_at": None}])

    def test_extract_scoped_limits_bad_shapes(self):
        for bad in (None, [], "x", {}, {"limits": None}, {"limits": ["x", {"kind": "weekly_scoped"}]}):
            self.assertEqual(sl.extract_scoped_limits(bad), [])

    def _load(self, path, now, fetcher, token="tok"):
        return sl.load_scoped_limits(path=path, now=now,
                                     token_reader=lambda: token, fetcher=fetcher)

    def test_load_scoped_limits_caches_within_ttl(self):
        calls = []

        def fetcher(tok):
            calls.append(tok)
            return self.USAGE

        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "sub", "usage.json")
            now = 1797000000
            first = self._load(path, now, fetcher)
            second = self._load(path, now + 30, fetcher)
            self.assertEqual(len(calls), 1)
            self.assertEqual(first, second)
            self.assertEqual(first[0]["name"], "Fable")
            self._load(path, now + sl.USAGE_CACHE_TTL_SECS, fetcher)
            self.assertEqual(len(calls), 2)
            with open(path) as f:
                self.assertNotIn("tok", f.read())  # 토큰은 캐시에 남기지 않는다

    def test_load_scoped_limits_failure_keeps_previous(self):
        def boom(tok):
            raise OSError("network down")

        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "usage.json")
            now = 1797000000
            self._load(path, now, lambda t: self.USAGE)
            kept = self._load(path, now + 120, boom)
            self.assertEqual(kept[0]["name"], "Fable")

    def test_load_scoped_limits_no_token(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "usage.json")
            self.assertEqual(self._load(path, 1797000000, lambda t: self.USAGE, token=None), [])

    def test_load_scoped_limits_drops_expired(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "usage.json")
            self.assertEqual(self._load(path, 1797919200, lambda t: self.USAGE), [])

    def test_render_scoped_same_reset_omits_left(self):
        now = int(sl.time.time())
        reset = now + 3 * 86400 + 4 * 3600 + 120
        data = {"rate_limits": {"seven_day": {"used_percentage": 41.2, "resets_at": reset}}}
        scoped = [{"name": "Fable", "percent": 1, "resets_at": reset + 30}]
        self.assertEqual(strip(sl.render(data, scoped)),
                         "week ████░░░░░░ 41% (3d4h left) · fable ░░░░░░░░░░ 1%")

    def test_render_scoped_different_reset(self):
        now = int(sl.time.time())
        data = {"rate_limits": {"seven_day": {"used_percentage": 10, "resets_at": now + 86400 * 5}}}
        scoped = [{"name": "Fable", "percent": 62, "resets_at": now + 2 * 3600 + 610}]
        out = sl.render(data, scoped)
        self.assertTrue(strip(out).endswith("fable ██████░░░░ 62% (2h10m left)"))
        self.assertIn(sl.ORANGE, out)

    # --- Antigravity CLI (agy) 입력: 실제로 받은 JSON (fixture_antigravity.json) ---
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "fixture_antigravity.json")) as _f:
        AGY = json.load(_f)

    def test_render_antigravity_fixture(self):
        self.assertEqual(strip(sl.render(self.AGY)).split("\n"), [
            "Gemini Neon · high · ↑20.1k ↓83",
            "ctx █░░░░░░░░░░░░░░░░░░░ 4% / 1M · usage(5% · 4h04m left) · week █████░░░░░ 54% (14h04m left)",
        ])

    def test_model_effort_suffix_only_stripped_when_matching(self):
        self.assertEqual(sl.resolve_model_and_effort(
            {"model": {"display_name": "Gemini Neon (High)", "effort": "high"}}), ("Gemini Neon", "high"))
        self.assertEqual(sl.resolve_model_and_effort(
            {"model": {"display_name": "Foo (Beta)", "effort": "low"}}), ("Foo (Beta)", "low"))
        self.assertEqual(sl.resolve_model_and_effort(
            {"model": {"display_name": "Opus"}, "effort": {"level": "max"}}), ("Opus", "max"))
        self.assertEqual(sl.resolve_model_and_effort({}), (None, None))

    def test_resolve_cost_both_keys(self):
        self.assertEqual(sl.resolve_cost({"cost": {"total_cost_usd": 0.5}}), 0.5)
        self.assertEqual(sl.resolve_cost({"cost": {"total_usd": 1}}), 1.0)
        self.assertIsNone(sl.resolve_cost({"cost": {}}))

    def test_quota_shows_3p_when_used_or_non_gemini(self):
        quota = {"unknown-bucket": {"remaining_fraction": 0.1},  # 모르는 키는 표시 안 함
                 "3p-weekly": {"remaining_fraction": 0.8, "reset_in_seconds": 7200},
                 "3p-5h": {"remaining_fraction": 1},
                 "gemini-weekly": {"remaining_fraction": 0.5}}
        names = [w[0] for w in sl.quota_windows(quota, "Gemini Neon")]
        self.assertEqual(names, ["week", "3p"])  # 쓴 3p만, 주간 다음 순서
        names = [w[0] for w in sl.quota_windows(quota, "Claude Sonnet")]
        self.assertEqual(names, ["week", "3p-5h", "3p"])

    def test_quota_bad_shapes(self):
        for bad in (None, [], {"x": None}, {"x": {"remaining_fraction": "?"}},
                    {"gemini-5h": {"remaining_fraction": 0.1, "disabled": True}}):
            self.assertEqual(sl.quota_windows(bad, None), [])

    SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "statusline.py")

    def _run(self, stdin_text):
        return subprocess.run(
            [sys.executable, self.SCRIPT],
            input=stdin_text, capture_output=True, text=True,
            env={**os.environ, "AGENT_SYSTEM_STATUSLINE_NO_USAGE": "1"},  # 실제 API 호출 금지
        )

    def test_main_valid_json(self):
        p = self._run(json.dumps(self.FULL))
        self.assertEqual(p.returncode, 0)
        self.assertIn("Opus 4.8", strip(p.stdout))

    def test_main_garbage_never_crashes(self):
        p = self._run("this is not json")
        self.assertEqual(p.returncode, 0)
        self.assertEqual(p.stderr, "")

    def test_main_empty_input(self):
        p = self._run("")
        self.assertEqual(p.returncode, 0)
        self.assertEqual(p.stderr, "")


if __name__ == "__main__":
    unittest.main()
