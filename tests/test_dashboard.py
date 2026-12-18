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


class FakeStore:
    def __init__(self):
        self.saved = {}

    def get_all(self):
        return dict(self.saved)

    def save(self, patch):
        self.saved.update(patch)
        return self.get_all()

    def reset(self):
        self.saved = {}
        return {}


class TestDashboard(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.store = FakeStore()
        self.data = os.path.join(self.td.name, "data")

    def tearDown(self):
        self.td.cleanup()

    def call(self, method, path, body=None, **kw):
        return plugin_api.handle(method, path, body, store=self.store,
                                 data_dir=self.data, home=self.td.name, **kw)

    def test_status_save_reset(self):
        status, payload = self.call("GET", "/status")
        self.assertEqual(status, 200)
        self.assertEqual(payload["settings"]["downloadRegion"], "auto")
        status, payload = self.call("POST", "/save", {
            "proxyUrl": "socks5://u:pw@127.0.0.1:7890",
            "downloadRegion": "cn", "searchDirect": "forbid",
            "allowMediaDownload": True, "mediaDir": "",
            "mediaMaxFiles": 9999, "mediaMaxMB": 1})
        self.assertEqual(status, 200)
        self.assertEqual(self.store.saved["mediaMaxFiles"], 500)
        self.assertEqual(self.store.saved["mediaMaxMB"], 10)
        self.assertNotIn("pw@", json.dumps(payload))
        # 哨兵保存不覆盖代理
        status, _ = self.call("POST", "/save", {"proxyUrl": "__unchanged__"})
        self.assertEqual(status, 200)
        self.assertEqual(self.store.saved["proxyUrl"], "socks5://u:pw@127.0.0.1:7890")
        status, payload = self.call("POST", "/reset", {})
        self.assertEqual(payload["settings"]["downloadRegion"], "auto")

    def test_save_validation(self):
        status, payload = self.call("POST", "/save", {"proxyUrl": "ftp://x"})
        self.assertEqual(status, 400)
        self.assertIn("代理地址不合法", payload["error"])
        status, payload = self.call("POST", "/save", {"mediaDir": "/etc"})
        self.assertEqual(status, 400)
        self.assertIn("系统目录", payload["error"])
        status, payload = self.call("POST", "/save", {"mediaDir": self.td.name})
        self.assertEqual(status, 400)
        self.assertIn("家目录", payload["error"])

    def test_cleanup_confirm(self):
        status, payload = self.call("POST", "/cleanup", {})
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"], "清理需要确认")
        status, payload = self.call("POST", "/cleanup", {"confirm": True})
        self.assertEqual(status, 200)
        self.assertEqual(payload["cleanup"]["removed"], 0)

    def test_test_proxy_sentinel(self):
        self.store.saved["proxyUrl"] = "socks5://127.0.0.1:7890"
        seen = {}

        def runner(args, stdin):
            seen["stdin"] = stdin
            return 0, '{"country":"CN"}', ""

        with tempfile.TemporaryDirectory() as td:
            curl = Path(td, "curl")
            curl.write_text("#!/bin/sh\n")
            curl.chmod(0o755)
            status, payload = plugin_api.handle(
                "POST", "/test-proxy", {"proxyUrl": "__unchanged__"},
                store=self.store, data_dir=self.data, home=self.td.name,
                env={"PATH": td}, test_runner=runner)
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        self.assertIn("127.0.0.1:7890", seen["stdin"])


class TestRegister(unittest.TestCase):
    def test_register_filters_kwargs(self):
        sys.path.insert(0, str(ROOT.parent))
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "hermes_xkit_pkg", ROOT / "__init__.py",
            submodule_search_locations=[str(ROOT)])
        mod = importlib.util.module_from_spec(spec)
        sys.modules["hermes_xkit_pkg"] = mod
        spec.loader.exec_module(mod)

        registered = {}

        class Ctx:
            def get_config(self, key, default=None):
                return default

            def register_tool(self, name=None, toolset=None, schema=None,
                              handler=None):  # 旧宿主：无 description/is_async
                registered[name] = (toolset, schema, handler)

            def register_skill(self, name, path):
                registered["skill"] = (name, str(path))

        mod.register(Ctx())
        self.assertEqual(len([k for k in registered if k.startswith("xkit_")]), 14)
        self.assertEqual(registered["skill"][0], "xkit")
        out = json.loads(registered["xkit_read"][2]({"url": "bad"}))
        self.assertEqual(out["error"]["code"], "bad_input")


if __name__ == "__main__":
    unittest.main()
