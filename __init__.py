"""hermes-xkit：免登录读 X（Twitter）的 Hermes 原生插件。

统一包：Python 半边（本文件 + core.py，14 个 xkit_* 工具）+
desktop/plugin.js（侧栏/配置页）+ dashboard/plugin_api.py（后端端点）。
底层打包 muse-xkit v3.0.1 + 7 项本地补丁（见 python/NOTICE），
用 Hermes 自带 Python 以子进程运行，不下载 uv/Python。
"""
from __future__ import annotations

import inspect
import os
from pathlib import Path

try:  # 命名空间相对导入（Hermes 插件加载）
    from . import core
except Exception:  # 直接以脚本/单测方式加载
    import core  # type: ignore

PLUGIN_ROOT = Path(__file__).resolve().parent


def _data_dir():
    try:
        from plugins.plugin_storage import plugin_data_dir
        return str(plugin_data_dir(core.PLUGIN_ID))
    except Exception:
        return core.resolve_data_dir()


def _filtered_call(fn, kwargs):
    """inspect.signature 过滤 kwargs，兼容新旧宿主签名。"""
    try:
        params = inspect.signature(fn).parameters
        if not any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
            kwargs = {k: v for k, v in kwargs.items() if k in params}
    except (TypeError, ValueError):
        pass
    return fn(**kwargs)


def _secret(name):
    try:
        from agent.secret_scope import get_secret
        return get_secret(name) or ""
    except Exception:
        return ""


def register(ctx):
    def raw_settings():
        raw = {}
        for key, default in core.DEFAULTS.items():
            if key.endswith("ApiKey"):
                continue  # secret 项只走凭据通道，不读 settings（防掩码占位进 env）
            try:
                value = ctx.get_config(key, default=default)
            except TypeError:
                try:
                    value = ctx.get_config(key)
                except Exception:
                    value = default
            except Exception:
                value = default
            if value is not None:
                raw[key] = value
        return raw

    def config_provider():
        cfg, _warnings = core.effective_config(raw_settings())
        return cfg

    _cfg, warnings = core.effective_config(raw_settings())

    def api_keys():
        return {
            "tavily": _secret("XKIT_TAVILY_API_KEY"),
            "exa": _secret("XKIT_EXA_API_KEY"),
            "keenable": _secret("XKIT_KEENABLE_API_KEY"),
        }

    data_dir = _data_dir()
    try:
        os.makedirs(data_dir, exist_ok=True)
    except OSError:
        pass
    runtime = core.XkitRuntime(
        config_provider=config_provider,
        data_dir=data_dir,
        plugin_root=str(PLUGIN_ROOT),
        config_warnings=warnings,
        api_keys_provider=api_keys,
    )

    for tool in core.TOOLS:
        def make_handler(t):
            def handler(args=None, **kwargs):
                if isinstance(args, str):  # 旧宿主可能传 JSON 字符串
                    try:
                        import json as _json
                        args = _json.loads(args)
                    except Exception:
                        args = {}
                return runtime.handle(t.name, args if isinstance(args, dict) else {})
            return handler
        try:
            _filtered_call(ctx.register_tool, {
                "name": tool.name,
                "toolset": core.PLUGIN_ID,
                "schema": tool.schema(),
                "handler": make_handler(tool),
                "description": tool.description,
                "is_async": False,
            })
        except Exception:
            # 单个工具注册失败不拖垮整个插件（fail-soft）
            continue

    try:
        skill_md = PLUGIN_ROOT / "skills" / "xkit" / "SKILL.md"
        if skill_md.is_file() and hasattr(ctx, "register_skill"):
            try:
                ctx.register_skill("xkit", skill_md)
            except TypeError:
                _filtered_call(ctx.register_skill,
                               {"name": "xkit", "path": str(skill_md)})
    except Exception:
        pass
    return runtime
