"""quote_popup.py 테스트. 표준 라이브러리만 사용한다: python -m unittest discover -s tests -v

QUOTE_POPUP_SWIFT 에 macOS 버전 QuotePopup 바이너리 경로를 주면 명언 목록·추가·시간 설정 결과를
Swift 구현과 바이트 단위로 비교한다.
"""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "quote_popup.py"
spec = importlib.util.spec_from_file_location("quote_popup", str(SCRIPT))
qp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qp)

SAMPLE = (ROOT / "quotes.md").read_text(encoding="utf-8")


def run(args, env=None, cwd=None, timeout=30):
    full_env = dict(os.environ)
    full_env.update(env or {})
    full_env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run([sys.executable, str(SCRIPT)] + list(args), env=full_env, cwd=cwd,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)


def wait_for(predicate, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return predicate()


class ParseTests(unittest.TestCase):
    def test_sample_file(self):
        quotes = qp.parse_quotes(SAMPLE)
        self.assertEqual(len(quotes), 3)
        self.assertEqual(quotes[0], qp.Quote("시작하기 어렵다면, 첫 단계를 더 작게 나누자.", ""))

    def test_only_list_section_and_last_separator(self):
        raw = ("- 무시\n## 다른 제목\n- 무시\n## 명언 목록\n  - 하나 — 둘 — 출처  \n-붙음\n- Well begun. — Aristotle\r\n"
               "## 기타\n- 무시")
        self.assertEqual(qp.parse_quotes(raw), [qp.Quote("하나 — 둘", "출처"), qp.Quote("Well begun.", "Aristotle")])

    def test_bom_and_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "quotes.md"
            path.write_bytes("﻿## 명언 목록\n- 가\n".encode("utf-8"))
            self.assertEqual(qp.load_quotes(path), [qp.Quote("가", "")])
            self.assertEqual(qp.load_quotes(Path(tmp) / "none.md"), [])


class PickTests(unittest.TestCase):
    def test_never_repeats_last(self):
        quotes = [qp.Quote(str(i), "") for i in range(3)]
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / ".last"
            previous = None
            for _ in range(200):
                chosen = qp.pick_quote(quotes, state)
                self.assertNotEqual(chosen, previous)
                self.assertEqual(state.read_text(encoding="utf-8"), chosen.text)
                previous = chosen

    def test_single_and_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / ".last"
            self.assertIsNone(qp.pick_quote([], state))
            only = [qp.Quote("a", "")]
            self.assertEqual(qp.pick_quote(only, state), only[0])
            self.assertEqual(qp.pick_quote(only, state), only[0])


class AddTests(unittest.TestCase):
    def add(self, contents, text, author=None):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "quotes.md"
            path.write_bytes(contents.encode("utf-8"))
            qp.add_quote(text, author, path)
            return path.read_bytes().decode("utf-8")

    def test_append_to_sample(self):
        self.assertEqual(self.add(SAMPLE, "새 명언", "출처"), SAMPLE + "- 새 명언 — 출처\n")

    def test_insert_before_next_section(self):
        self.assertEqual(self.add("## 명언 목록\n- a\n\n\n## 메모\n", "b"), "## 명언 목록\n- a\n- b\n\n\n## 메모\n")

    def test_no_trailing_newline(self):
        self.assertEqual(self.add("## 명언 목록\n- a", "b"), "## 명언 목록\n- a\n- b\n")

    def test_empty_section(self):
        self.assertEqual(self.add("## 명언 목록\n", "b"), "## 명언 목록\n- b\n")

    def test_invalid_entries(self):
        for text, author in [("", None), ("a\nb", None), ("a — b", None), ("a", ""), ("a", "x\u2028y")]:
            with self.assertRaises(qp.QuoteError):
                self.add(SAMPLE, text, author)

    def test_missing_section(self):
        with self.assertRaises(qp.QuoteError):
            self.add("# 제목\n- a\n", "b")


class TimingTests(unittest.TestCase):
    def test_parse_and_ranges(self):
        self.assertEqual(qp.Timing.parse("25", "7"), qp.Timing(25.0, 7.0))
        self.assertEqual(qp.Timing.parse("0.5", "1e1"), qp.Timing(0.5, 10.0))
        for interval, duration in [("0", "7"), ("1441", "7"), ("25", "0"), ("25", "3601"), ("inf", "7"),
                                   ("nan", "7"), ("2_5", "7"), (" 25", "7"), ("", "7"), ("25분", "7")]:
            self.assertIsNone(qp.Timing.parse(interval, duration), (interval, duration))
        self.assertIsNotNone(qp.Timing.parse("1440", "3600"))

    def test_description_matches_swift_format(self):
        self.assertEqual(qp.FALLBACK_TIMING.description, "화면 사용 시간 25.0분마다 7.0초 동안 표시")
        self.assertEqual(qp.Timing(0.5, 2.25).description, "화면 사용 시간 0.5분마다 2.25초 동안 표시")

    def test_read_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            self.assertIsNone(qp.Timing.read(home))
            qp.Timing(10, 3).write(home)
            self.assertEqual(qp.Timing.read(home), qp.Timing(10.0, 3.0))
            (home / "timing.json").write_text('{"interval": 0, "duration": 3}', encoding="utf-8")
            self.assertIsNone(qp.Timing.read(home))


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.env = {"QUOTE_POPUP_HOME": str(self.home)}

    def tearDown(self):
        self.tmp.cleanup()

    def qp(self, *args):
        return run(args, self.env)

    def test_requires_install(self):
        result = self.qp("list")
        self.assertEqual(result.returncode, 1)
        self.assertIn("설치", result.stderr.decode("utf-8"))

    def test_help_and_usage(self):
        self.assertEqual(self.qp().returncode, 0)
        self.assertEqual(self.qp("help").stdout.decode("utf-8").splitlines()[1], "qp now")
        self.assertEqual(self.qp("bogus").returncode, 2)
        self.assertEqual(self.qp("now", "extra").returncode, 2)

    def test_list_add_timing(self):
        shutil.copy(str(SCRIPT), str(self.home / "quote_popup.py"))
        shutil.copy(str(ROOT / "quotes.md"), str(self.home / "quotes.md"))
        self.assertEqual(self.qp("add", "  Well begun is half done. ", "속담").returncode, 0)
        listing = self.qp("list").stdout.decode("utf-8").splitlines()
        self.assertEqual(listing[-1], "4. Well begun is half done. — 속담")
        self.assertEqual(self.qp("add", "a — b").returncode, 1)
        self.assertEqual(self.qp("add").returncode, 2)
        self.assertEqual(self.qp("timing").stdout.decode("utf-8").strip(), "화면 사용 시간 25.0분마다 7.0초 동안 표시")
        self.assertEqual(self.qp("timing", "10", "3").returncode, 0)
        self.assertEqual(self.qp("timing").stdout.decode("utf-8").strip(), "화면 사용 시간 10.0분마다 3.0초 동안 표시")
        self.assertEqual(self.qp("timing", "0", "3").returncode, 2)
        self.assertEqual(self.qp("timing", "1").returncode, 2)
        removed = self.qp("remove", "2")
        self.assertEqual(removed.returncode, 0)
        self.assertEqual(removed.stdout.decode("utf-8").strip(),
                         "명언을 삭제했습니다: 막혔다면 지금 답할 수 있는 질문부터 적어 보자.")
        listing = self.qp("list").stdout.decode("utf-8").splitlines()
        self.assertEqual(len(listing), 3)
        self.assertEqual(listing[1], "2. 오늘 시도한 것을 한 줄로 남겨 두자.")
        self.assertEqual(self.qp("remove", "4").returncode, 1)
        self.assertEqual(self.qp("remove", "0").returncode, 1)
        self.assertEqual(self.qp("remove", "-1").returncode, 2)
        self.assertEqual(self.qp("remove", "x").returncode, 2)
        self.assertEqual(self.qp("remove").returncode, 2)
        (self.home / "quotes.md").write_text("## 명언 목록\n", encoding="utf-8")
        self.assertEqual(self.qp("list").stdout.decode("utf-8").strip(), "등록된 명언이 없습니다.")
        self.assertEqual(self.qp("remove", "1").returncode, 1)

    def test_now_without_daemon(self):
        result = self.qp("now")
        self.assertEqual(result.returncode, 1)
        self.assertFalse((self.home / qp.NOW_REQUEST).exists())


class DaemonTests(unittest.TestCase):
    """실제 상주 알림 프로세스를 띄우고 팝업은 기록 파일로 대신한다."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        shutil.copy(str(ROOT / "quotes.md"), str(self.home / "quotes.md"))
        self.env = dict(os.environ, QUOTE_POPUP_HOME=str(self.home), QUOTE_POPUP_ASSUME_ACTIVE="1",
                        QUOTE_POPUP_FAKE_UI="1", PYTHONIOENCODING="utf-8")
        self.log = self.home / "popup-test.log"
        self.daemon = None

    def tearDown(self):
        if self.daemon and self.daemon.poll() is None:
            self.daemon.kill()
            self.daemon.wait()
        self.tmp.cleanup()

    def start(self):
        self.daemon = subprocess.Popen([sys.executable, str(SCRIPT), "daemon", str(self.home)], env=self.env)
        self.assertTrue(wait_for(lambda: qp.daemon_running(self.home)), "daemon did not start")

    def popups(self):
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def test_interval_now_manual_cycle_and_stop(self):
        qp.Timing(0.01, 0.2).write(self.home)  # 0.6초마다 0.2초
        self.start()
        self.assertTrue(wait_for(lambda: len(self.popups()) >= 2, 15), self.popups())
        self.assertTrue(self.popups()[0].endswith("\t0.2"))

        # 두 번째 데몬은 잠금 때문에 바로 끝난다
        second = subprocess.run([sys.executable, str(SCRIPT), "daemon", str(self.home)], env=self.env, timeout=10)
        self.assertEqual(second.returncode, 0)

        # qp now 이후에는 25분 주기가 되어 자동 알림이 더 뜨지 않는다
        before = len(self.popups())
        result = run(["now"], self.env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(wait_for(lambda: len(self.popups()) == before + 1, 5))
        time.sleep(2.0)
        self.assertEqual(len(self.popups()), before + 1)

        self.assertTrue(qp.stop_daemon(self.home))
        self.assertEqual(self.daemon.wait(10), 0)
        self.assertFalse(qp.daemon_running(self.home))
        self.assertIn("즉시 표시", (self.home / qp.LOG_FILE).read_text(encoding="utf-8"))

    def test_empty_list_is_not_shown(self):
        (self.home / "quotes.md").write_text("## 명언 목록\n", encoding="utf-8")
        qp.Timing(0.01, 0.2).write(self.home)
        self.start()
        self.assertTrue(wait_for(lambda: "비어 있습니다" in (self.home / qp.LOG_FILE).read_text(encoding="utf-8"), 10))
        self.assertEqual(self.popups(), [])
        self.assertTrue(qp.stop_daemon(self.home))


@unittest.skipIf(sys.platform == "win32", "Windows 설치는 CI 의 windows-e2e 작업에서 실제 레지스트리로 검증한다")
class PosixInstallTests(unittest.TestCase):
    """HOME 을 임시 폴더로 바꿔 Linux 설치 경로(심볼릭 링크, 자동 시작, PATH 설정)를 검증한다."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.home = self.root / "data"
        self.env = {"HOME": str(self.root), "XDG_CONFIG_HOME": "", "XDG_DATA_HOME": "", "SHELL": "/bin/bash",
                    "QUOTE_POPUP_HOME": str(self.home), "QUOTE_POPUP_NO_START": "1", "PATH": "/usr/bin:/bin"}
        self.link = self.root / ".local" / "bin" / "qp"

    def tearDown(self):
        self.tmp.cleanup()

    def installed_qp(self, *args):
        full = dict(os.environ, **self.env, PYTHONIOENCODING="utf-8")
        return subprocess.run([str(self.link)] + list(args), env=full, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=30)

    def test_install_use_reinstall_uninstall(self):
        result = run(["install", "30", "5"], self.env)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8"))
        out = result.stdout.decode("utf-8")
        self.assertIn("새 터미널을 열면", out)
        self.assertIn("30.0분마다 5.0초", out)
        self.assertTrue(self.link.is_symlink())
        autostart = self.root / ".config" / "autostart" / (qp.APP_ID + ".desktop")
        self.assertIn(" daemon ", autostart.read_text(encoding="utf-8"))
        self.assertEqual((self.root / ".bashrc").read_text(encoding="utf-8").count('export PATH="$HOME/.local/bin:$PATH"'), 1)

        self.assertEqual(self.installed_qp("add", "설치 후 추가").returncode, 0)
        self.assertIn("4. 설치 후 추가", self.installed_qp("list").stdout.decode("utf-8"))
        self.assertIn("30.0분마다 5.0초", self.installed_qp("timing").stdout.decode("utf-8"))

        # 값 없이 다시 설치하면 설정과 명언을 유지하고 PATH 줄을 중복으로 넣지 않는다
        self.assertEqual(run(["install"], self.env).returncode, 0)
        self.assertIn("30.0분마다 5.0초", self.installed_qp("timing").stdout.decode("utf-8"))
        self.assertIn("설치 후 추가", (self.home / "quotes.md").read_text(encoding="utf-8"))
        self.assertEqual((self.root / ".bashrc").read_text(encoding="utf-8").count(".local/bin"), 1)

        result = run(["uninstall"], self.env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.link.exists() or self.link.is_symlink())
        self.assertFalse(autostart.exists())
        self.assertFalse((self.home / "quote_popup.py").exists())
        self.assertTrue((self.home / "quotes.md").exists())
        self.assertTrue((self.home / "timing.json").exists())

    def test_existing_qp_is_protected(self):
        self.link.parent.mkdir(parents=True)
        self.link.write_text("#!/bin/sh\necho other\n", encoding="utf-8")
        result = run(["install"], self.env)
        self.assertEqual(result.returncode, 1)
        self.assertIn("기존 qp", result.stderr.decode("utf-8"))
        self.assertEqual(self.link.read_text(encoding="utf-8"), "#!/bin/sh\necho other\n")
        self.assertFalse((self.home / "quote_popup.py").exists())

    def test_invalid_install_arguments(self):
        self.assertEqual(run(["install", "0"], self.env).returncode, 2)
        self.assertEqual(run(["install", "1", "2", "3"], self.env).returncode, 2)
        self.assertFalse(self.home.exists())


@unittest.skipUnless(os.environ.get("QUOTE_POPUP_SWIFT"), "QUOTE_POPUP_SWIFT 에 macOS 바이너리 경로를 주면 실행")
class SwiftParityTests(unittest.TestCase):
    """같은 입력에서 Swift 구현과 결과 파일·출력이 같은지 비교한다."""

    CASES = [
        ("기본", SAMPLE, [("새 명언", "출처")]),
        ("다음 제목 앞", "## 명언 목록\n- a\n\n\n## 메모\n- x\n", [("b", None), ("c", "d")]),
        ("끝 줄바꿈 없음", "# t\n## 명언 목록\n- a — b — c", [("영어 English", None)]),
        ("빈 목록", "## 명언 목록\n", [("하나", None)]),
        ("CRLF", "## 명언 목록\r\n- a\r\n\r\n## 기타\r\n", [("b", None)]),
        ("목록 두 개", "## 명언 목록\n- a\n## 명언 목록 2\n- b\n", [("c", None)]),
    ]

    def setUp(self):
        self.swift = os.environ["QUOTE_POPUP_SWIFT"]

    def both(self, contents, action):
        outputs = []
        for impl in ("swift", "python"):
            with tempfile.TemporaryDirectory() as tmp:
                Path(tmp, "quotes.md").write_bytes(contents.encode("utf-8"))
                results = action(impl, tmp)
                outputs.append((Path(tmp, "quotes.md").read_bytes(), results))
        return outputs

    def call(self, impl, tmp, *args):
        if impl == "swift":
            cmd = [self.swift, "--quotes", tmp] + list(args)
            result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        else:
            result = run(args, {"QUOTE_POPUP_HOME": tmp})
        return result.returncode, result.stdout

    def test_add_and_list_match(self):
        for name, contents, additions in self.CASES:
            def action(impl, tmp):
                if impl == "python":
                    shutil.copy(str(SCRIPT), os.path.join(tmp, "quote_popup.py"))
                results = []
                for text, author in additions:
                    results.append(self.call(impl, tmp, "add", text, *([author] if author is not None else [])))
                results.append(self.call(impl, tmp, "list"))
                return results
            swift, python = self.both(contents, action)
            self.assertEqual(swift, python, name)

    REMOVALS = [
        ("기본", SAMPLE, ["2", "1", "1"]),
        ("다음 제목 앞", "## 명언 목록\n- a\n\n\n## 메모\n- x\n", ["1", "1"]),
        ("끝 줄바꿈 없음", "# t\n## 명언 목록\n- a — b — c\n- d", ["2"]),
        ("CRLF", "## 명언 목록\r\n- a\r\n- b\r\n\r\n## 기타\r\n", ["1"]),
        ("목록 두 개", "## 명언 목록\n- a\n## 명언 목록 2\n- b\n", ["2", "1"]),
        ("범위 밖", SAMPLE, ["0", "4", "99999999999999999999999", "+1", "x"]),
        ("붙은 줄", "## 명언 목록\n- a\u2028- b\n- c\n", ["1", "3"]),
    ]

    def test_remove_matches(self):
        for name, contents, numbers in self.REMOVALS:
            def action(impl, tmp):
                if impl == "python":
                    shutil.copy(str(SCRIPT), os.path.join(tmp, "quote_popup.py"))
                results = [self.call(impl, tmp, "remove", number) for number in numbers]
                results.append(self.call(impl, tmp, "list"))
                return results
            swift, python = self.both(contents, action)
            self.assertEqual(swift, python, name)

    def test_invalid_add_matches(self):
        for text in ["a — b", "", "  "]:
            def action(impl, tmp):
                if impl == "python":
                    shutil.copy(str(SCRIPT), os.path.join(tmp, "quote_popup.py"))
                return [self.call(impl, tmp, "add", text)[0]]
            swift, python = self.both(SAMPLE, action)
            self.assertEqual(swift, python, text)

    def test_timing_matches(self):
        for interval, duration in [("25", "7"), ("0.5", "2.25"), ("1440", "3600"), ("0", "7"), ("25", "abc"),
                                   ("1e1", "1")]:
            with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
                shutil.copy(str(SCRIPT), os.path.join(b, "quote_popup.py"))
                s = subprocess.run([self.swift, "--timing", a, "set", interval, duration], stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL)
                p = run(["timing", interval, duration], {"QUOTE_POPUP_HOME": b})
                self.assertEqual((s.returncode, s.stdout), (p.returncode, p.stdout), (interval, duration))


if __name__ == "__main__":
    unittest.main()
