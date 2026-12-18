"""hermes-xkit 后端端点：/api/plugins/hermes-xkit/{status,test,save,...}

配置读写与 Python 半边同一落点：config.yaml 的
plugins.entries.hermes-xkit.settings（ctx.get/set_config 同一 writer）。
代理明文永不回显；测试连接经后端 curl、凭据走 stdin 不进 argv/日志。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

_PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(_PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(_PLUGIN_ROOT))
try:
    from .. import core  # type: ignore
except Exception:
    import core  # type: ignore


class ConfigYamlStore:
    """plugins.entries.hermes-xkit.settings 的读写（宿主 writer 优先）。"""

    def __init__(self, config_path=None, env=None, home=None):
        env = env if env is not None else os.environ
        if config_path:
            self.path = Path(config_path)
        elif env.get("HERMES_HOME") and os.path.isabs(env["HERMES_HOME"]):
            self.path = Path(env["HERMES_HOME"]) / "config.yaml"
        else:
            base = Path(home) if home else Path.home()
            self.path = base / ".hermes" / "config.yaml"

    def _load_all(self):
        try:
            from hermes_cli.config import load_config_readonly
            data = load_config_readonly()
            if isinstance(data, dict):
                return data
        except Exception:
            pass
        try:
            import yaml  # Hermes 环境自带；零依赖单测走注入 store
            if self.path.is_file():
                data = yaml.safe_load(self.path.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else {}
        except Exception:
            pass
        return {}

    def get_all(self):
        data = self._load_all()
        try:
            settings = data["plugins"]["entries"][core.PLUGIN_ID]["settings"]
            return dict(settings) if isinstance(settings, dict) else {}
        except Exception:
            return {}

    def _write_all(self, data):
        # 宿主 writer 候选（不同版本命名不同，逐个探测，签名不符跳过）
        try:
            import hermes_cli.config as hc
            for name in ("save_config", "write_config", "update_config"):
                fn = getattr(hc, name, None)
                if callable(fn):
                    try:
                        fn(data)
                        return
                    except TypeError:
                        continue
        except Exception:
            pass
        import yaml
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".yaml.tmp")
        tmp.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
                       encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)  # config.yaml 可能含代理密码
        except OSError:
            pass
        os.replace(tmp, self.path)

    def save(self, patch):
        # 宿主 writer 优先：与 ctx.set_config 同一落点/锁/校验
        try:
            from hermes_cli.plugins_state import save_plugin_setting
            for key in core.SETTINGS_KEYS:
                if key in patch:
                    save_plugin_setting(core.PLUGIN_ID, (key,), patch[key])
            return self.get_all()
        except Exception:
            pass  # 旧版无此 writer / 签名不符：回退 yaml 直写
        data = self._load_all()
        plugins = data.setdefault("plugins", {})
        entries = plugins.setdefault("entries", {})
        entry = entries.setdefault(core.PLUGIN_ID, {})
        settings = entry.setdefault("settings", {})
        for key in core.SETTINGS_KEYS:
            if key in patch:
                settings[key] = patch[key]
        self._write_all(data)
        return self.get_all()

    def reset(self):
        try:
            from hermes_cli.plugins_state import save_plugin_setting
            for key in core.SETTINGS_KEYS:
                save_plugin_setting(core.PLUGIN_ID, (key,), core.DEFAULTS[key])
            return self.get_all()
        except Exception:
            pass
        data = self._load_all()
        try:
            settings = data["plugins"]["entries"][core.PLUGIN_ID]["settings"]
            for key in core.SETTINGS_KEYS:
                settings.pop(key, None)
        except Exception:
            pass
        self._write_all(data)
        return self.get_all()


def _effective(store, home=None):
    return core.effective_config(store.get_all(), home=home)


def handle(method, path, body=None, store=None, data_dir=None, env=None,
           home=None, spawn=None, test_runner=None):
    """纯逻辑入口（单测直调）；返回 (status, payload)。"""
    store = store or ConfigYamlStore(env=env, home=home)
    data_dir = data_dir or core.resolve_data_dir(env=env, home=home)
    body = body if isinstance(body, dict) else {}
    path = "/" + str(path or "").strip("/")
    try:
        cfg, _warnings = _effective(store, home)
        if method == "GET" and path in ("/status", "/settings", "/"):
            return 200, core.status_payload(cfg, data_dir, env=env)
        if method != "POST":
            return 404, {"ok": False, "error": "not found"}
        if path in ("/save", "/settings/save"):
            patch, errors = core.normalize_settings_input(body, cfg, home=home)
            if errors:
                return 400, {"ok": False, "error": "；".join(errors)}
            store.save(patch)
            cfg, _ = _effective(store, home)
            return 200, core.status_payload(cfg, data_dir, env=env)
        if path in ("/reset", "/settings/reset"):
            store.reset()
            cfg, _ = _effective(store, home)
            return 200, core.status_payload(cfg, data_dir, env=env)
        if path in ("/test", "/test-proxy", "/settings/test-proxy"):
            proxy = body.get("proxyUrl")
            proxy = proxy.strip() if isinstance(proxy, str) else ""
            if proxy == "__unchanged__":
                proxy = cfg.get("proxyUrl") or ""
            _patch, errors = core.normalize_settings_input({"proxyUrl": proxy}, {}, home=home)
            if errors:
                return 400, {"ok": False, "error": "；".join(errors)}
            return 200, core.test_proxy(proxy, env=env, runner=test_runner)
        if path in ("/open-folder", "/settings/open-folder"):
            check = core.validate_media_dir(cfg["mediaDir"], home=home)
            if not check["ok"]:
                return 400, {"ok": False, "error": check["reason"]}
            os.makedirs(cfg["mediaDir"], exist_ok=True)
            command, args = core.open_folder_command(cfg["mediaDir"])
            if spawn is not None:
                spawn(command, args)
            else:
                subprocess.Popen([command] + args, shell=False,
                                 stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL,
                                 start_new_session=(sys.platform != "win32"))
            return 200, {"ok": True, "dir": cfg["mediaDir"]}
        if path in ("/cleanup", "/settings/cleanup"):
            if body.get("confirm") is not True:
                return 400, {"ok": False, "error": "清理需要确认"}
            result = core.cleanup_downloads(data_dir, cfg["mediaDir"])
            payload = core.status_payload(cfg, data_dir, env=env)
            payload["cleanup"] = result
            return 200, payload
        if path in ("/pick-folder", "/settings/pick-folder"):
            return 200, {"ok": False, "kind": "none",
                         "error": "宿主没有目录选择服务，请手动填写路径"}
        return 404, {"ok": False, "error": "not found"}
    except Exception as exc:
        return 500, {"ok": False, "error": core.redact_sensitive(str(exc))}


def csrf_ok(content_type):
    """写操作 CSRF 闸：只认 application/json。

    dsh-xkit 用自定义 CSRF 头；Hermes ctx.rest 不给设自定义头，
    改用 content-type 闸——跨站简单请求（form/text-plain）设不了
    application/json，带这个头的跨站 fetch 必触发 CORS 预检。
    宿主会话鉴权（未登录 401）在此之上。"""
    return str(content_type or "").split(";")[0].strip().lower() \
        == "application/json"


# FastAPI 路由（Hermes dashboard 宿主导入；无 FastAPI 时仅保留逻辑函数）
try:
    from fastapi import APIRouter, Request
    from fastapi.responses import JSONResponse

    router = APIRouter()

    async def _dispatch(request, path):
        body = {}
        if request.method == "POST":
            if not csrf_ok(request.headers.get("content-type")):
                return JSONResponse({"ok": False, "error": "缺少必要的请求头"},
                                    status_code=403,
                                    headers={"cache-control": "no-store"})
            raw = await request.body()
            if len(raw) > 64 * 1024:
                return JSONResponse({"ok": False, "error": "请求体太大"}, status_code=400)
            if raw:
                try:
                    body = json.loads(raw.decode("utf-8"))
                except Exception:
                    return JSONResponse({"ok": False, "error": "请求体不是合法 JSON"},
                                        status_code=400)
        status, payload = handle(request.method, path, body)
        return JSONResponse(payload, status_code=status,
                            headers={"cache-control": "no-store"})

    @router.get("/status")
    async def _status(request: Request):
        return await _dispatch(request, "/status")

    @router.get("/settings")
    async def _settings(request: Request):
        return await _dispatch(request, "/settings")

    @router.post("/save")
    async def _save(request: Request):
        return await _dispatch(request, "/save")

    @router.post("/settings/save")
    async def _settings_save(request: Request):
        return await _dispatch(request, "/settings/save")

    @router.post("/reset")
    async def _reset(request: Request):
        return await _dispatch(request, "/reset")

    @router.post("/settings/reset")
    async def _settings_reset(request: Request):
        return await _dispatch(request, "/settings/reset")

    @router.post("/test")
    async def _test(request: Request):
        return await _dispatch(request, "/test")

    @router.post("/test-proxy")
    async def _test_proxy(request: Request):
        return await _dispatch(request, "/test-proxy")

    @router.post("/settings/test-proxy")
    async def _settings_test_proxy(request: Request):
        return await _dispatch(request, "/settings/test-proxy")

    @router.post("/open-folder")
    async def _open_folder(request: Request):
        return await _dispatch(request, "/open-folder")

    @router.post("/settings/open-folder")
    async def _settings_open_folder(request: Request):
        return await _dispatch(request, "/settings/open-folder")

    @router.post("/cleanup")
    async def _cleanup(request: Request):
        return await _dispatch(request, "/cleanup")

    @router.post("/settings/cleanup")
    async def _settings_cleanup(request: Request):
        return await _dispatch(request, "/settings/cleanup")

    @router.post("/pick-folder")
    async def _pick_folder(request: Request):
        return await _dispatch(request, "/pick-folder")

    @router.post("/settings/pick-folder")
    async def _settings_pick_folder(request: Request):
        return await _dispatch(request, "/settings/pick-folder")
except Exception:  # pragma: no cover
    router = None
