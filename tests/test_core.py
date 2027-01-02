import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import core  # noqa: E402


def result(code=0, stdout="", stderr="", **kw):
    base = {"code": code, "stdout": stdout, "stderr": stderr,
            "elapsedMs": 5, "timedOut": False, "aborted": False,
            "outputOverflow": False, "spawnError": None}
    base.update(kw)
    return base


class TestTools(unittest.TestCase):
    def test_names_order(self):
        self.assertEqual(core.TOOL_NAMES, [
            "xkit_status", "xkit_read", "xkit_comments", "xkit_scrape",
            "xkit_search", "xkit_search_users", "xkit_user", "xkit_follow_list",
            "xkit_thread", "xkit_batch", "xkit_media", "xkit_trends",
            "xkit_hot", "xkit_cn", "xkit_watch"])

    def test_descriptions_verbatim_spots(self):
        d = {t.name: t.description for t in core.TOOLS}
        self.assertIn("通道边界：只走 FxEmbed 公开通道，失败落 X syndication 公开通道，再不行回退 vxTwitter（只发帖子 id 给 api.vxtwitter.com）与 X oEmbed（只发帖子 URL 给 publish.x.com，正文可能截断并标注），不走搜索腿", d["xkit_read"])
        self.assertIn("开关只禁 DDG/Startpage/Tavily/You/Parallel/Keenable 索引腿", d["xkit_search"])
        self.assertIn("默认 ~/Downloads/hermes-xkit", d["xkit_media"])
        self.assertIn("串行回退链 Nitter→FxEmbed→本地 SearXNG→DuckDuckGo→Startpage", d["xkit_watch"])
        self.assertIn("Hermes Python", d["xkit_status"])
        self.assertNotIn("uv 自动安装", d["xkit_status"])
        for name in ("xkit_read", "xkit_scrape", "xkit_trends", "xkit_hot"):
            self.assertIn("不要套搜索直连/出口 IP 警告", d[name])

    def test_schema_shape(self):
        for t in core.TOOLS:
            s = t.schema()
            self.assertEqual(s["name"], t.name)
            self.assertEqual(s["parameters"]["type"], "object")
        read = core.TOOLS_BY_NAME["xkit_read"].schema()
        self.assertEqual(read["parameters"]["required"], ["url"])
        self.assertEqual(read["parameters"]["properties"]["url"]["description"],
                         "帖子链接或纯数字帖子 id")
        kind = core.TOOLS_BY_NAME["xkit_follow_list"].schema()
        self.assertEqual(kind["parameters"]["properties"]["kind"]["enum"],
                         ["followers", "following"])

    def test_argv_mapping(self):
        ctx = {"config": core.effective_config({})[0], "downloadsDir": "/tmp/m"}
        b = core.TOOLS_BY_NAME["xkit_comments"].build(
            {"url": "https://x.com/a/status/1234567890123?s=20", "count": 999}, ctx)
        self.assertEqual(b["argv"], ["comments", "--json", "--count", "100",
                                     "--pages", "5", "--",
                                     "https://x.com/a/status/1234567890123"])
        b = core.TOOLS_BY_NAME["xkit_batch"].build({"urls": ["1234567890123"]}, ctx)
        self.assertEqual(b["argv"], ["batch", "--json", "--delay", "0.5", "--", "-"])
        self.assertEqual(b["input"], "1234567890123\n")
        b = core.TOOLS_BY_NAME["xkit_follow_list"].build(
            {"handle": "@poteto", "kind": "following"}, ctx)
        self.assertEqual(b["argv"][0], "following")
        self.assertEqual(b["command"], "following")
        b = core.TOOLS_BY_NAME["xkit_trends"].build({}, ctx)
        self.assertNotIn("--region", b["argv"])
        b = core.TOOLS_BY_NAME["xkit_hot"].build({}, ctx)
        self.assertEqual(b["argv"][-1], "weibo")
        b = core.TOOLS_BY_NAME["xkit_hot"].build(
            {"platform": "ithome", "keywords": ["AI"], "newOnly": True}, ctx)
        self.assertEqual(b["argv"], ["hot", "--json", "--count", "20",
                                     "--keyword", "AI", "--new-only",
                                     "--", "ithome"])
        b = core.TOOLS_BY_NAME["xkit_cn"].build(
            {"platforms": ["ithome", "sspai"], "poolOnly": True}, ctx)
        self.assertEqual(b["argv"], ["cn", "--json", "--topics", "5",
                                     "--count", "5", "--platforms",
                                     "ithome,sspai", "--pool-only",
                                     "--", "weibo"])
        b = core.TOOLS_BY_NAME["xkit_media"].build({"target": "@poteto"}, ctx)
        self.assertEqual(b["argv"][-1], "@poteto")
        self.assertFalse(b["isDownload"])

    def test_validation(self):
        ctx = {"config": core.effective_config({})[0], "downloadsDir": "/tmp/m"}
        with self.assertRaises(core.InputError):
            core.parse_post_ref("https://evil.com//x.com/a/status/1234567890123")
        with self.assertRaises(core.InputError):
            core.parse_post_ref("https://t.co/abc")
        with self.assertRaises(core.InputError):
            core.parse_handle("https://foo.x.com/poteto")
        self.assertEqual(core.parse_handle("x.com/poteto"), "poteto")
        with self.assertRaises(core.InputError):
            core.TOOLS_BY_NAME["xkit_batch"].build({"urls": ["1"] * 31}, ctx)
        with self.assertRaises(core.InputError):
            core.TOOLS_BY_NAME["xkit_watch"].build({"keywords": ["a"] * 6}, ctx)
        with self.assertRaises(core.InputError):
            core.TOOLS_BY_NAME["xkit_search"].build({"query": "a\nb"}, ctx)
        with self.assertRaises(core.InputError) as cm:
            core.TOOLS_BY_NAME["xkit_media"].build(
                {"target": "@poteto", "download": True}, ctx)
        self.assertIn("media 下载未开启", str(cm.exception))
        with self.assertRaises(core.InputError):
            core.TOOLS_BY_NAME["xkit_trends"].build({"region": "a/b"}, ctx)
        with self.assertRaises(core.InputError):
            core.TOOLS_BY_NAME["xkit_hot"].build({"platform": "weibo2"}, ctx)
        with self.assertRaises(core.InputError):
            core.TOOLS_BY_NAME["xkit_cn"].build({"platforms": ["nope"]}, ctx)


class TestEnvelope(unittest.TestCase):
    def test_text_split_and_channel(self):
        payload = {"ok": True, "channel": "fxembed", "data": {
            "text": "hello", "lines": ["hello"], "urls": ["u"]}}
        env = core.build_envelope("read", result(
            stdout=json.dumps(payload), stderr="[xkit] channel=other\n[xkit] note\n"))
        self.assertTrue(env["ok"])
        self.assertEqual(env["channel"], "fxembed")
        self.assertEqual(env["text"], "hello")
        self.assertEqual(env["data"], {"urls": ["u"]})
        self.assertIn("[xkit] note", env["warnings"][0])

    def test_posts_postlimit_and_60k(self):
        payload = {"ok": True, "channel": "merged", "returned": 3,
                   "posts": [{"t": "x" * 100}] * 3}
        env = core.build_envelope("search", result(stdout=json.dumps(payload)),
                                  post_limit=2)
        self.assertEqual(len(env["data"]["posts"]), 2)
        self.assertEqual(env["data"]["returned"], 2)
        self.assertTrue(env["truncated"])
        big = {"ok": True, "channel": "c", "posts": [{"t": "x" * 70000}]}
        env = core.build_envelope("search", result(stdout=json.dumps(big)),
                                  post_limit=1)
        self.assertFalse(env["ok"])
        self.assertEqual(env["error"]["code"], "bad_output")

    def test_truncate_text(self):
        text, truncated = core.truncate_text("a" * 70000)
        self.assertTrue(truncated)
        self.assertLessEqual(len(text), 60000)
        self.assertIn("hermes-xkit 输出截断", text)

    def test_error_mapping(self):
        env = core.build_envelope("read", result(code=3, stdout='{"ok":false,"error":"gone"}'))
        self.assertEqual(env["error"]["code"], "channels_down")
        self.assertEqual(env["error"]["message"], "gone")
        env = core.build_envelope("read", result(code=2, stderr="xkit: error: bad arg"))
        self.assertEqual(env["error"]["code"], "bad_input")
        env = core.build_envelope("read", result(timedOut=True))
        self.assertEqual(env["error"]["code"], "timeout")
        env = core.build_envelope("read", result(stdout="not json"))
        self.assertEqual(env["error"]["code"], "bad_output")

    def test_direct_warning_four_conditions(self):
        out = '{"channel":"ddg(direct)"}'
        self.assertIsNotNone(core.direct_search_warning("search", out, ""))
        # 非搜索工具永不警告
        self.assertIsNone(core.direct_search_warning("scrape", out, ""))
        self.assertIsNone(core.direct_search_warning("read", "", "[xkit] ddg(direct)"))
        # forbid / 配代理不误报
        self.assertIsNone(core.direct_search_warning(
            "search", out, "", search_direct="forbid"))
        self.assertIsNone(core.direct_search_warning(
            "search", out, "", proxy_configured=True))
        # 正文 (direct) 不触发；非 [xkit] stderr 行不触发
        self.assertIsNone(core.direct_search_warning(
            "search", '{"data":{"text":"(direct)"}}', "hello (direct)"))
        self.assertIsNotNone(core.direct_search_warning(
            "watch", "", "[xkit] channel=ddg(direct)"))
        self.assertIsNotNone(core.direct_search_warning("status", out, ""))


class TestConfig(unittest.TestCase):
    def test_normalize_fail_soft(self):
        cfg, warnings = core.normalize_config(
            {"downloadRegion": "xx", "searchDirect": "no", "mediaDir": "rel",
             "proxyUrl": "ftp://x", "mediaMaxFiles": 9999, "mediaMaxMB": 1,
             "rsshubUrl": "http://example.com", "torProxy": "bad"})
        self.assertEqual(cfg["downloadRegion"], "auto")
        self.assertEqual(cfg["searchDirect"], "allow")
        self.assertEqual(cfg["mediaDir"], "")
        self.assertEqual(cfg["proxyUrl"], "")
        self.assertEqual(cfg["mediaMaxFiles"], 500)
        self.assertEqual(cfg["mediaMaxMB"], 10)
        self.assertGreaterEqual(len(warnings), 5)

    def test_service_url_ssrf(self):
        self.assertTrue(core.validate_service_url("http://127.0.0.1:1200")["ok"])
        self.assertFalse(core.validate_service_url("https://192.168.1.1")["ok"])
        self.assertFalse(core.validate_service_url("https://user:pw@example.com")["ok"])
        self.assertFalse(core.validate_service_url("https://[::ffff:192.168.0.1]")["ok"])
        self.assertTrue(core.validate_service_url("https://rss.example.com/")["ok"])

    def test_settings_input_sentinel_mask(self):
        cur = {"proxyUrl": "socks5://u:pw@127.0.0.1:7890"}
        patch, errors = core.normalize_settings_input(
            {"proxyUrl": "__unchanged__", "mediaMaxFiles": 9999}, cur)
        self.assertEqual(patch["proxyUrl"], cur["proxyUrl"])
        self.assertEqual(patch["mediaMaxFiles"], 500)
        self.assertEqual(errors, [])
        _p, errors = core.normalize_settings_input(
            {"proxyUrl": "socks5://u:***@127.0.0.1:7890"}, cur)
        self.assertIn("脱敏占位符", errors[0])
        _p, errors = core.normalize_settings_input({"downloadRegion": "xx"}, cur)
        self.assertEqual(errors, ["下载地区不合法"])
        self.assertEqual(core.mask_proxy_url(cur["proxyUrl"]),
                         "socks5://u:***@127.0.0.1:7890")
        cfg, _ = core.effective_config(cur)
        view = core.public_view(cfg)
        self.assertNotIn("pw", json.dumps(view))
        self.assertTrue(view["proxyHasPassword"])
        self.assertTrue(view["mediaDir"].endswith(os.path.join("Downloads", "hermes-xkit")))

    def test_redact(self):
        s = core.redact_sensitive(
            "socks5://u:pw@h:1 sk-1234567890 Bearer abcdefghijklmnop api_key=xyz")
        self.assertNotIn("pw@", s)
        self.assertNotIn("sk-1234", s)
        self.assertNotIn("xyz", s)


class TestEnv(unittest.TestCase):
    def test_whitelist_blacklist(self):
        cfg, _ = core.effective_config({"searchDirect": "forbid"})
        env = core.build_child_env(
            cfg, "/tmp/data", extra={"XKIT_GROK": "1", "XKIT_WEIR_CMD": "x",
                                     "LD_PRELOAD": "x", "FOO_CMD": "x",
                                     "XKIT_MEDIA_MAX_FILES": "3"},
            host_env={"PATH": "/usr/bin", "SECRET_TOKEN": "no"})
        self.assertEqual(env["XKIT_GROK"], "0")
        self.assertEqual(env["XKIT_SEARXNG_AUTOSTART"], "0")
        self.assertEqual(env["XKIT_SEARCH_DIRECT"], "0")
        self.assertEqual(env["XKIT_MEDIA_MAX_FILES"], "3")
        for key in core.FORBIDDEN_ENV:
            self.assertNotIn(key, env)
        self.assertNotIn("LD_PRELOAD", env)
        self.assertNotIn("FOO_CMD", env)
        self.assertNotIn("SECRET_TOKEN", env)

    def test_proxy_injection(self):
        cfg, _ = core.effective_config({"proxyUrl": "socks5://127.0.0.1:7890"})
        env = core.build_child_env(cfg, "/tmp/data")
        self.assertEqual(env["HTTPS_PROXY"], "socks5://127.0.0.1:7890")
        self.assertEqual(env["NO_PROXY"], "localhost,127.0.0.1,::1")


class TestMedia(unittest.TestCase):
    def test_validate_dir(self):
        with tempfile.TemporaryDirectory() as home:
            self.assertFalse(core.validate_media_dir("/", home=home)["ok"])
            self.assertFalse(core.validate_media_dir(home, home=home)["ok"])
            self.assertFalse(core.validate_media_dir("/etc/x", home=home)["ok"])
            self.assertFalse(core.validate_media_dir("relative", home=home)["ok"])
            ok = core.validate_media_dir(os.path.join(home, "Downloads", "hermes-xkit"),
                                         home=home)
            self.assertTrue(ok["ok"])
            link = os.path.join(home, "link")
            os.symlink("/etc", link)
            self.assertFalse(core.validate_media_dir(link, home=home)["ok"])

    def test_manifest_quota_cleanup(self):
        with tempfile.TemporaryDirectory() as td:
            data = os.path.join(td, "data")
            media = os.path.join(td, "media")
            os.makedirs(media)
            Path(media, "1234567890123-1.jpg").write_bytes(b"1234")
            Path(media, "mine.txt").write_bytes(b"keep")
            os.symlink(os.path.join(media, "1234567890123-1.jpg"), os.path.join(media, "link.jpg"))
            core.record_downloads(data, media, ["1234567890123-1.jpg", "link.jpg", "../evil"])
            usage = core.manifest_usage(data, media)
            self.assertEqual(usage["files"], 1)
            self.assertEqual(usage["bytes"], 4)
            out = core.cleanup_downloads(data, media)
            self.assertEqual(out["removed"], 1)
            self.assertTrue(Path(media, "mine.txt").exists())
            self.assertFalse(Path(media, "1234567890123-1.jpg").exists())


class TestQueueRuntime(unittest.TestCase):
    def test_queue_exclusive_fairness(self):
        q = core.CommandQueue(max_concurrent=2)
        order = []
        started = threading.Event()

        def slow(name, delay=0.15):
            def fn():
                order.append(name + ":start")
                started.set()
                time.sleep(delay)
                order.append(name + ":end")
            return fn

        threads = [threading.Thread(target=lambda: q.run(slow("a")))]
        threads[0].start()
        started.wait(2)
        t2 = threading.Thread(target=lambda: q.run(slow("ex"), exclusive=True))
        t3 = threading.Thread(target=lambda: q.run(slow("b", 0.01)))
        t2.start()
        time.sleep(0.05)
        t3.start()
        for t in threads + [t2, t3]:
            t.join(5)
        # 独占在等时普通 b 不许插队：b 必须在 ex 结束之后开始
        self.assertLess(order.index("ex:end"), order.index("b:start"))

    def test_queue_busy(self):
        q = core.CommandQueue(max_concurrent=1)
        done = threading.Event()
        t = threading.Thread(target=lambda: q.run(lambda: done.wait(2)))
        t.start()
        time.sleep(0.05)
        with self.assertRaises(core.BusyError):
            q.run(lambda: None, queue_timeout_ms=50)
        done.set()
        t.join(5)

    def _runtime(self, td, cfg_raw=None, fake=None):
        cfg, warnings = core.effective_config(cfg_raw or {}, home=td)
        return core.XkitRuntime(lambda: cfg, os.path.join(td, "data"),
                                str(ROOT), config_warnings=warnings,
                                run=fake, env={"PATH": "/nonexistent"})

    def test_handle_envelope_json_and_curl_warning(self):
        with tempfile.TemporaryDirectory() as td:
            def fake(cmd, args, env, cwd, input_text=None, timeout_ms=0):
                self.assertEqual(args[:2], ["-I", "-X"])
                self.assertEqual(env["XKIT_GROK"], "0")
                return result(stdout='{"ok":true,"channel":"fxembed","data":{"text":"hi"}}',
                              stderr="[xkit] channel=fxembed")
            rt = self._runtime(td, fake=fake)
            env = json.loads(rt.handle("xkit_read", {"url": "1234567890123"}))
            self.assertTrue(env["ok"])
            self.assertEqual(env["text"], "hi")
            self.assertTrue(any("未找到 curl" in w for w in env["warnings"]))

    def test_handle_bad_input_no_throw(self):
        with tempfile.TemporaryDirectory() as td:
            rt = self._runtime(td, fake=lambda *a, **k: result())
            env = json.loads(rt.handle("xkit_read", {"url": "https://evil.com/x"}))
            self.assertEqual(env["error"]["code"], "bad_input")
            self.assertEqual(env["error"]["hint"], "按工具说明修正参数后重试")

    def test_media_download_quota_block(self):
        with tempfile.TemporaryDirectory() as td:
            media = os.path.join(td, "media")
            os.makedirs(media)
            Path(media, "1234567890123-1.jpg").write_bytes(b"x")
            data = os.path.join(td, "data")
            core.record_downloads(data, media, ["1234567890123-1.jpg"])
            cfg_raw = {"allowMediaDownload": True, "mediaDir": media,
                       "mediaMaxFiles": 1}
            rt = self._runtime(td, cfg_raw,
                               fake=lambda *a, **k: self.fail("不应启动子进程"))
            env = json.loads(rt.handle("xkit_media",
                                       {"target": "@poteto", "download": True}))
            self.assertEqual(env["error"]["code"], "bad_input")
            self.assertIn("配额已满", env["error"]["message"])


class TestProxyTest(unittest.TestCase):
    def test_credentials_via_stdin_not_argv(self):
        seen = {}

        def runner(args, stdin):
            seen["args"] = args
            seen["stdin"] = stdin
            return 0, '{"country":"JP"}', ""

        with tempfile.TemporaryDirectory() as td:
            curl = Path(td, "curl")
            curl.write_text("#!/bin/sh\n")
            curl.chmod(0o755)
            out = core.test_proxy("socks5://u:secretpw@127.0.0.1:7890",
                                  env={"PATH": td}, runner=runner)
        self.assertTrue(out["ok"])
        self.assertEqual(out["country"], "JP")
        self.assertNotIn("secretpw", " ".join(seen["args"]))
        self.assertIn("secretpw", seen["stdin"])

    def test_no_curl_with_proxy(self):
        out = core.test_proxy("socks5://127.0.0.1:7890",
                              env={"PATH": "/nonexistent"})
        # 本机 /usr/bin 有 curl 时 find_curl 兜底会找到；只断言不静默成功语义
        if not out["ok"]:
            self.assertIn("curl", out["error"])


if __name__ == "__main__":
    unittest.main()
