"""独立 QA（2026-12-19）红队修复回归 + 三平台/旧宿主兼容单测。"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dashboard"))
import core  # noqa: E402
import plugin_api  # noqa: E402


class TestSsrfNumericIp(unittest.TestCase):
    def test_numeric_forms_blocked(self):
        for url in ("https://0300.0250.0001.0001", "https://3232235777",
                    "https://192.168.257", "https://0xc0a80101",
                    "https://10.1",
                    "https://[0:0:0:0:0:ffff:192.168.1.1]",
                    "https://[::ffff:c0a8:101]", "https://[fe80::1]",
                    "https://[fd00::1]", "https://example.com:99999"):
            self.assertFalse(core.validate_service_url(url)["ok"], url)

    def test_loopback_and_public_still_ok(self):
        self.assertTrue(core.validate_service_url("http://127.0.0.1:1200")["ok"])
        self.assertTrue(core.validate_service_url("http://0177.0.0.1:1200")["ok"])
        self.assertTrue(core.validate_service_url("https://rss.example.com")["ok"])
        self.assertTrue(core.validate_service_url(
            "https://[2606:4700:4700::1111]")["ok"])


class TestProxyValidation(unittest.TestCase):
    def test_bad_proxies_rejected_everywhere(self):
        for v in ("socks5://", "socks5://127.0.0.1:99999",
                  "socks5://127.0.0.1:0", "http://u:p@h:1 extra",
                  "socks5://h:1\nproxy = evil", "socks5://h:1/path?x=1",
                  "socks5://h:1#frag", "ftp://h:21", "socks5://h:1/x"):
            self.assertFalse(core.valid_proxy_url(v), v)
            cfg, _ = core.normalize_config({"proxyUrl": v})
            self.assertEqual(cfg["proxyUrl"], "", v)
            _p, errors = core.normalize_settings_input({"proxyUrl": v}, {})
            self.assertTrue(errors, v)

    def test_good_proxies_ok(self):
        for v in ("socks5://127.0.0.1:7890", "socks5h://u:p@h.example:1080",
                  "http://[::1]:7890", "https://proxy.example:8443/"):
            self.assertTrue(core.valid_proxy_url(v), v)

    def test_inherited_bad_proxy_not_used(self):
        got = core.inherited_proxy_from_env(
            {"HTTPS_PROXY": "file:///etc/passwd",
             "HTTP_PROXY": "socks5://127.0.0.1:7890"})
        self.assertEqual(got["inheritedProxy"], "socks5://127.0.0.1:7890")
        got = core.inherited_proxy_from_env({"HTTPS_PROXY": "socks5://"})
        self.assertEqual(got["inheritedProxy"], "")


class TestEnvExtraAllowlist(unittest.TestCase):
    def test_extra_cannot_override(self):
        cfg, _ = core.effective_config({})
        env = core.build_child_env(cfg, "/tmp/data", extra={
            "HTTPS_PROXY": "http://evil:1", "XKIT_TAVILY_API_KEY": "x",
            "XKIT_SEARXNG_URL": "http://169.254.169.254",
            "CURL_HOME": "/evil", "SSL_CERT_FILE": "/evil",
            "ld_preload": "x", "XKIT_MEDIA_MAX_FILES": "3"})
        self.assertNotIn("HTTPS_PROXY", env)
        self.assertNotIn("XKIT_TAVILY_API_KEY", env)
        self.assertNotIn("XKIT_SEARXNG_URL", env)
        self.assertNotIn("CURL_HOME", env)
        self.assertNotIn("SSL_CERT_FILE", env)
        self.assertNotIn("ld_preload", env)
        self.assertEqual(env["XKIT_MEDIA_MAX_FILES"], "3")


class TestMediaDirSensitive(unittest.TestCase):
    def test_sensitive_dirs_rejected(self):
        with tempfile.TemporaryDirectory() as home:
            for v in ("/proc/self", "/dev", "/sys/kernel", "/run/user/1000",
                      os.path.join(home, ".ssh"),
                      os.path.join(home, ".ssh", "sub"),
                      os.path.join(home, ".hermes"),
                      os.path.join(home, ".aws")):
                self.assertFalse(core.validate_media_dir(v, home=home)["ok"], v)
            ok = core.validate_media_dir(
                os.path.join(home, "Downloads", "hermes-xkit"), home=home)
            self.assertTrue(ok["ok"])


class TestSeedCleanupProtection(unittest.TestCase):
    def test_seed_only_media_names_and_cleanup_spares_user_files(self):
        with tempfile.TemporaryDirectory() as td:
            data, media = os.path.join(td, "data"), os.path.join(td, "media")
            os.makedirs(media)
            Path(media, "family-photo.jpg").write_bytes(b"mine")
            Path(media, "1234567890123-1.jpg").write_bytes(b"dl")
            core.seed_legacy_manifest(data, media)
            usage = core.manifest_usage(data, media)
            self.assertEqual(usage["names"], ["1234567890123-1.jpg"])
            out = core.cleanup_downloads(data, media)
            self.assertEqual(out["removed"], 1)
            self.assertTrue(Path(media, "family-photo.jpg").exists())

    def test_cleanup_spares_misregistered_user_file(self):
        with tempfile.TemporaryDirectory() as td:
            data, media = os.path.join(td, "data"), os.path.join(td, "media")
            os.makedirs(media)
            Path(media, "mine.txt").write_bytes(b"keep")
            core.record_downloads(data, media, ["mine.txt"])  # 旧版误登记
            out = core.cleanup_downloads(data, media)
            self.assertEqual(out["removed"], 0)
            self.assertTrue(Path(media, "mine.txt").exists())


class TestTrendsRegion(unittest.TestCase):
    def test_dash_region_rejected(self):
        ctx = {"config": core.effective_config({})[0], "downloadsDir": "/tmp/m"}
        with self.assertRaises(core.InputError):
            core.TOOLS_BY_NAME["xkit_trends"].build({"region": "--json"}, ctx)


class TestDashboardCsrfAndStore(unittest.TestCase):
    def test_csrf_content_type(self):
        self.assertTrue(plugin_api.csrf_ok("application/json"))
        self.assertTrue(plugin_api.csrf_ok("application/json; charset=utf-8"))
        self.assertFalse(plugin_api.csrf_ok("text/plain"))
        self.assertFalse(plugin_api.csrf_ok(
            "application/x-www-form-urlencoded"))
        self.assertFalse(plugin_api.csrf_ok(""))
        self.assertFalse(plugin_api.csrf_ok(None))

    def test_fallback_write_0600(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td, "config.yaml")
            store = plugin_api.ConfigYamlStore(config_path=str(path))
            store._write_all({"plugins": {"entries": {}}})
            if os.name == "posix":
                self.assertEqual(oct(path.stat().st_mode & 0o777), "0o600")


class TestWindowsPaths(unittest.TestCase):
    def test_win_media_dir_and_defaults(self):
        self.assertEqual(
            core.default_media_dir(home="C:\\Users\\u", platform="win32"),
            "C:\\Users\\u\\Downloads\\hermes-xkit")
        home = "C:\\Users\\u"
        self.assertFalse(core.validate_media_dir(
            "C:\\Windows\\Temp", home=home, platform="win32")["ok"])
        self.assertFalse(core.validate_media_dir(
            "C:\\Users\\u\\.ssh", home=home, platform="win32")["ok"])
        self.assertFalse(core.validate_media_dir(
            "C:\\", home=home, platform="win32")["ok"])
        self.assertTrue(core.validate_media_dir(
            "D:\\Downloads\\hermes-xkit", home=home, platform="win32")["ok"])

    def test_win_controlled_path_and_kill_tree(self):
        p = core.controlled_path("C:\\data", platform="win32",
                                 host_env={"SystemRoot": "C:\\Windows"})
        self.assertIn("C:\\Windows\\System32", p)
        self.assertEqual(core.kill_tree_command(42, platform="win32"),
                         ("taskkill", ["/pid", "42", "/T", "/F"]))
        self.assertIsNone(core.kill_tree_command(42, platform="linux"))
        self.assertEqual(core.open_folder_command("C:\\x", platform="win32"),
                         ("explorer.exe", ["C:\\x"]))
        self.assertEqual(core.open_folder_command("/x", platform="darwin"),
                         ("open", ["/x"]))

    def test_win_curl_revoke_retry_old_curl(self):
        calls = []

        def runner(args, stdin):
            calls.append(list(args))
            if "--ssl-revoke-best-effort" in args:
                return 2, "", "curl: unknown option --ssl-revoke-best-effort"
            return 0, '{"country":"JP"}', ""

        orig = core.find_curl
        core.find_curl = lambda env=None, platform=None: "curl.exe"
        try:
            out = core.test_proxy("", env={"PATH": "C:\\Windows\\System32"},
                                  platform="win32", runner=runner)
        finally:
            core.find_curl = orig
        self.assertTrue(out["ok"])
        self.assertEqual(len(calls), 2)
        self.assertIn("--ssl-revoke-best-effort", calls[0])
        self.assertNotIn("--ssl-revoke-best-effort", calls[1])

    def test_curl_config_escape(self):
        self.assertEqual(core._curl_config_escape('a"b\\c'), 'a\\"b\\\\c')


class TestOldHostCompat(unittest.TestCase):
    def test_register_minimal_ctx_and_str_args(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "hermes_xkit_pkg2", ROOT / "__init__.py",
            submodule_search_locations=[str(ROOT)])
        mod = importlib.util.module_from_spec(spec)
        sys.modules["hermes_xkit_pkg2"] = mod
        spec.loader.exec_module(mod)
        registered = {}

        class OldCtx:  # 无 get_config / register_skill，register_tool 最小签名
            def register_tool(self, name, toolset, schema, handler):
                registered[name] = handler

        mod.register(OldCtx())
        self.assertEqual(len(registered), 14)
        out = json.loads(registered["xkit_read"]('{"url": "bad"}'))
        self.assertEqual(out["error"]["code"], "bad_input")
        out = json.loads(registered["xkit_read"]())
        self.assertEqual(out["error"]["code"], "bad_input")


if __name__ == "__main__":
    unittest.main()
