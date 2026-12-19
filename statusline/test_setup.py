import json
import os
import subprocess
import sys
import tempfile
import unittest

try:
    import tomllib
except ImportError:  # Python 3.11 미만(macOS 기본 3.9): Codex TOML 검증 테스트만 건너뛴다
    tomllib = None

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETUP = os.path.join(REPO, "setup-statusline.sh")
SRC = os.path.join(REPO, "statusline", "statusline.py")


class TestSetup(unittest.TestCase):
    def _run(self, home):
        env = dict(os.environ, HOME=home)
        return subprocess.run(["bash", SETUP], env=env,
                              capture_output=True, text=True)

    def assertStable(self, home, dest):
        """dest가 저장소가 아니라 ~/.agent-system의 고정 복사본을 가리키고, 내용은 원본과 같다."""
        stable = os.path.join(home, ".agent-system", "statusline", "statusline.py")
        self.assertEqual(os.path.realpath(dest), os.path.realpath(stable))
        self.assertFalse(os.path.islink(stable))
        self.assertTrue(os.access(stable, os.X_OK))
        with open(stable) as a, open(SRC) as b:
            self.assertEqual(a.read(), b.read())

    def test_survives_source_removal(self):
        """원본(저장소·플러그인 캐시)이 사라져도 설치된 상태바는 동작한다."""
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as repo:
            import shutil
            shutil.copytree(REPO, os.path.join(repo, "a"), ignore=shutil.ignore_patterns(".git", ".worktrees", "docs"))
            r = subprocess.run(["bash", os.path.join(repo, "a", "setup-statusline.sh")],
                               env=dict(os.environ, HOME=home), capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            shutil.rmtree(os.path.join(repo, "a"))
            p = subprocess.run([os.path.join(home, ".claude", "statusline.py")],
                               input='{"model": {"display_name": "Opus"}}',
                               capture_output=True, text=True, cwd=tempfile.gettempdir())
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("Opus", p.stdout)
            for tool in ("handoff-index.sh", "wiki-index.sh"):
                t = os.path.join(home, ".agent-system", "bin", tool)
                self.assertFalse(os.path.islink(t))
                self.assertTrue(os.access(t, os.X_OK))

    def test_fresh_install(self):
        with tempfile.TemporaryDirectory() as home:
            r = self._run(home)
            self.assertEqual(r.returncode, 0, r.stderr)
            dest = os.path.join(home, ".claude", "statusline.py")
            self.assertTrue(os.path.islink(dest))
            self.assertStable(home, dest)
            with open(os.path.join(home, ".claude", "settings.json")) as f:
                d = json.load(f)
            self.assertEqual(d["statusLine"]["type"], "command")
            self.assertEqual(d["statusLine"]["command"], "~/.claude/statusline.py")
            # 설치 안 된 도구는 폴더를 만들지 않고 건너뛴다
            self.assertFalse(os.path.exists(os.path.join(home, ".gemini")))
            self.assertFalse(os.path.exists(os.path.join(home, ".codex")))
            self.assertIn("건너뜀", r.stdout)

    def test_preserves_existing_keys_and_backs_up(self):
        with tempfile.TemporaryDirectory() as home:
            cdir = os.path.join(home, ".claude")
            os.makedirs(cdir)
            with open(os.path.join(cdir, "settings.json"), "w") as f:
                json.dump({"theme": "dark"}, f)
            r = self._run(home)
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(os.path.join(cdir, "settings.json")) as f:
                d = json.load(f)
            self.assertEqual(d["theme"], "dark")        # 기존 키 보존
            self.assertIn("statusLine", d)              # 새 키 머지
            backups = os.listdir(os.path.join(cdir, "backups"))
            self.assertTrue(any(b.startswith("settings.json.bak.") for b in backups))


    # --- Antigravity ---
    def test_antigravity_installed_when_dir_exists(self):
        with tempfile.TemporaryDirectory() as home:
            adir = os.path.join(home, ".gemini", "antigravity-cli")
            os.makedirs(adir)
            with open(os.path.join(adir, "statusline.py"), "w") as f:
                f.write("# 직접 만든 스크립트\n")
            with open(os.path.join(adir, "settings.json"), "w") as f:
                json.dump({"title": {"type": "command"}, "statusLine": {"command": "old"}}, f)
            r = self._run(home)
            self.assertEqual(r.returncode, 0, r.stderr)
            dest = os.path.join(adir, "statusline.py")
            self.assertTrue(os.path.islink(dest))
            self.assertStable(home, dest)
            with open(os.path.join(adir, "settings.json")) as f:
                d = json.load(f)
            self.assertEqual(d["title"], {"type": "command"})  # 기존 키 보존
            self.assertEqual(d["statusLine"], {"type": "command", "enabled": True,
                                               "command": "~/.gemini/antigravity-cli/statusline.py"})
            backups = os.listdir(os.path.join(adir, "backups"))
            self.assertTrue(any(b.startswith("statusline.py.bak.") for b in backups))  # 직접 만든 것 백업
            self.assertTrue(any(b.startswith("settings.json.bak.") for b in backups))

    def test_rerun_changes_nothing(self):
        """다시 실행해도 바로가기는 그대로고, 바뀐 게 없으니 백업도 생기지 않는다.
        (처음에 설정 파일이 없어 첫 실행도 백업이 없다 — backups 폴더가 없어야 한다)"""
        with tempfile.TemporaryDirectory() as home:
            tools = (".claude", ".codex", os.path.join(".gemini", "antigravity-cli"))
            for d in tools:
                os.makedirs(os.path.join(home, d))
            self.assertEqual(self._run(home).returncode, 0)
            r = self._run(home)
            self.assertEqual(r.returncode, 0, r.stderr)
            for d in tools:
                self.assertFalse(os.path.exists(os.path.join(home, d, "backups")), d)
            self.assertStable(home, os.path.join(home, ".gemini", "antigravity-cli", "statusline.py"))
            with open(os.path.join(home, ".codex", "config.toml")) as f:
                self.assertEqual(f.read().count("status_line"), 1)

    def test_broken_settings_json_left_untouched(self):
        """주석·문법 오류로 못 읽는 settings.json은 덮어쓰지 않고, 그 도구는 건너뛴다."""
        with tempfile.TemporaryDirectory() as home:
            cdir = os.path.join(home, ".claude")
            os.makedirs(cdir)
            broken = '{"permissions": {"allow": ["x"]},  // 주석\n "theme": "dark"}\n'
            with open(os.path.join(cdir, "settings.json"), "w") as f:
                f.write(broken)
            r = self._run(home)
            self.assertEqual(r.returncode, 1)
            self.assertIn("Claude Code", r.stderr)
            with open(os.path.join(cdir, "settings.json")) as f:
                self.assertEqual(f.read(), broken)
            self.assertFalse(os.path.lexists(os.path.join(cdir, "statusline.py")))

    # --- Codex ---
    def _codex(self, home, text, rc=0):
        cdir = os.path.join(home, ".codex")
        os.makedirs(cdir)
        if text is not None:
            with open(os.path.join(cdir, "config.toml"), "w") as f:
                f.write(text)
        r = self._run(home)
        self.assertEqual(r.returncode, rc, r.stderr)
        with open(os.path.join(cdir, "config.toml")) as f:
            return f.read(), r

    @unittest.skipUnless(tomllib, "tomllib 없음 (Python < 3.11)")
    def test_codex_adds_to_existing_tui_table(self):
        with tempfile.TemporaryDirectory() as home:
            text, _ = self._codex(home, 'model = "x"\n\n[tui]\nfullscreen_transcript = true\n\n[projects."/a"]\ntrust_level = "trusted"\n')
            d = tomllib.loads(text)
            self.assertEqual(d["tui"]["status_line"], sys_install().CODEX_STATUS_ITEMS)
            self.assertTrue(d["tui"]["fullscreen_transcript"])
            self.assertEqual(d["projects"]["/a"]["trust_level"], "trusted")
            self.assertEqual(d["model"], "x")
            self.assertTrue(any(b.startswith("config.toml.bak.") for b in
                                os.listdir(os.path.join(home, ".codex", "backups"))))

    @unittest.skipUnless(tomllib, "tomllib 없음 (Python < 3.11)")
    def test_codex_replaces_multiline_status_line(self):
        with tempfile.TemporaryDirectory() as home:
            text, _ = self._codex(home, '[tui]\nstatus_line = [\n  "git-branch",\n  "codex-version",\n] # 메모\ntheme = "dark"\n')
            d = tomllib.loads(text)
            self.assertEqual(d["tui"]["status_line"], sys_install().CODEX_STATUS_ITEMS)
            self.assertEqual(d["tui"]["theme"], "dark")
            self.assertEqual(text.count("status_line"), 1)

    @unittest.skipUnless(tomllib, "tomllib 없음 (Python < 3.11)")
    def test_codex_appends_tui_table_when_missing(self):
        with tempfile.TemporaryDirectory() as home:
            text, _ = self._codex(home, 'model = "x"\n[features]\nfoo = true\n')
            d = tomllib.loads(text)
            self.assertEqual(d["tui"]["status_line"], sys_install().CODEX_STATUS_ITEMS)
            self.assertTrue(d["features"]["foo"])

    @unittest.skipUnless(tomllib, "tomllib 없음 (Python < 3.11)")
    def test_codex_creates_config_when_absent(self):
        with tempfile.TemporaryDirectory() as home:
            text, _ = self._codex(home, None)
            self.assertEqual(tomllib.loads(text)["tui"]["status_line"], sys_install().CODEX_STATUS_ITEMS)

    def test_codex_broken_toml_left_untouched(self):
        with tempfile.TemporaryDirectory() as home:
            broken = '[tui\nstatus_line = ['
            text, r = self._codex(home, broken, rc=1)
            self.assertEqual(text, broken)
            self.assertIn("Codex", r.stderr)


def sys_install():
    sys.path.insert(0, os.path.dirname(SRC))
    import install
    return install


if __name__ == "__main__":
    unittest.main()
