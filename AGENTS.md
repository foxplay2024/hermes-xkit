# AGENTS.md — hermes-xkit 项目规矩

把 muse-xkit 做成 Hermes 原生插件（统一包），免登录读 X。
工具口径与 dsh-xkit 0.3.2 逐项对齐；底层 xkit.py 与 dsh-xkit
打包文件同一份（sha256 一致），升级上游时两边同步重放补丁。

## 文档规矩

- 项目 md 文档一律放 `docs/`，按中文类别子文件夹归类；没有合适文件夹就新建。
- 根目录只保留 `README.md` 与 `AGENTS.md`。

## 开发规矩

- 提交信息必须是中文。
- 写完代码跑单测（`python3 -m unittest discover -s tests`）；
  交付前在隔离容器跑 `hermes plugins validate/doctor` + 独立 QA。
- Python 语法按 3.11 写、零第三方依赖（dashboard 的 FastAPI/yaml
  是 Hermes 宿主自带，缺失时优雅降级）。
- 切片审查重点：①模型被诱导下载/读文件被配额与无路径参数挡住；
  ②已有环境变量/已登录 CLI 不被顺手用上；③连点 watch/trends
  状态不损坏；④没装 curl 错误说清。
- 安全硬线：子进程环境白名单；黑名单变量（XKIT_*_CMD /
  XKIT_EXA_MCP_URL / aimlapi 三变量）永不设置；XKIT_GROK=0、
  XKIT_SEARXNG_AUTOSTART=0 恒定；代理凭据不进 argv/日志/返回；
  密钥不进仓库/日志/返回。
- directSearchWarning 按意图口径四条件实现，不要照搬
  dsh-xkit runtime.js:288 的恒真 bug。
- 升级 muse-xkit 时重放 python/NOTICE 里的补丁并更新 NOTICE；
  工具说明改动同步 skill 与 README。
