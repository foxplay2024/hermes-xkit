# QA 报告 0.1.0（2026-12-19）

## 单测

`python3 -m unittest discover -s tests`：30 项全过（零第三方依赖）。
覆盖：工具名/顺序、说明逐字抽查、schema、argv 映射、参数校验、
信封分流/postLimit/60k/错误码、directSearchWarning 四条件、
配置归一化/SSRF/哨兵/脱敏、环境白名单/黑名单、media 目录校验/
清单/配额/清理、队列独占公平/busy、handler 信封、配额阻断、
测试连接凭据 stdin、dashboard save/reset/校验/清理确认、
register kwargs 过滤（旧宿主签名）。

说明逐字核对：与 dsh-xkit 0.3.2 源码导出比对，12 工具说明完全
一致，status（uv 句→Hermes Python）与 media（默认目录名）为
预定宿主词差异；参数名/类型/说明零差异。
xkit.py 与 dsh-xkit 打包文件 sha256 一致
（395c7b1fb999a32dde04df55e55d69ce8535a91f608e6658f84ca157a211e987）。

## VPS 隔离容器冒烟（官方镜像 nousresearch/hermes-agent:stable）

隔离口径：独立容器/网络/命名卷，`--memory=1536m --cpus=1.5
--pids-limit=256 --user 10000:10000 --cap-drop=ALL
--security-opt=no-new-privileges`，不发布端口，不碰现有容器，
无模型 key 进容器。

- Hermes v1.0.7（Python 3.14.9）
- `hermes plugins validate`：全部 ✓（manifest/requires_hermes/
  config schema/loadable/capability probe/declared tools+hooks/
  无冲突/security scan safe/desktop surface），Validation passed
- `hermes plugins enable hermes-xkit`：成功
- `hermes plugins doctor hermes-xkit`：通过，registrations 14 tool(s)
- `hermes plugins show`：enabled，Settings 13 项
- `hermes plugins config hermes-xkit`（无终端打印）：13 项中文标签正确
- `hermes doctor`：Tool Availability 含 `✓ hermes-xkit`
  （exit 1 仅因未 setup/无模型，属预期）
- 直接调 handler（无模型）：注册 14 工具 + skill；
  `xkit_status` ok（21 通道、curl 可用）、`xkit_scrape @poteto`
  ok（2 帖）、`xkit_read` 坏参 bad_input 信封
- dashboard 逻辑直调：GET /status 200、POST /save 写
  plugins.entries settings（宿主 save_plugin_setting writer）、
  POST /reset 回默认；`hermes serve` 回环起后端后
  GET /api/plugins/hermes-xkit/status 返回 401（路由已挂载、
  未带会话鉴权，属预期）
- 清理：容器/卷/网络/镜像/临时文件全删，残留检查无；
  原有 4 容器状态未扰动，磁盘可用回到清理前水平

## 未实测

- Hermes Desktop GUI 真机：侧栏图标栏形态、配置页渲染/交互、
  双开关联动、文件夹选择器（容器无桌面）
- 带模型真调工具（无 key 进 VPS；handler 直调已验）
- Windows/macOS 真机（代码按三平台写，单测含 win32 注入路径）
- 媒体真下载（配额/清单/清理单测 + 独占区逻辑已验，未真下文件）
