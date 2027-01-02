# hermes-xkit

Hermes Agent 原生插件：免登录读 X（Twitter）——帖子、评论、账号动态、
关键词搜索、趋势热榜。不用 X 账号、不用 cookie、不用 API key，
不花订阅池。

底层复用 [muse-xkit](https://github.com/Jonnyhlkw/muse-xkit) v3.0.1
（MIT）+ 7 项本地补丁（见 `python/NOTICE`），用 Hermes 自带 Python
以子进程运行打包的 `python/scripts/xkit.py`，**不下载 uv/Python**，
零第三方依赖。工具口径与 dsh-xkit 0.3.2 逐项对齐（15 工具同名同参数
同说明、统一信封、60k 上限、队列/独占、环境白名单、media 双上限）。

## 安装

```sh
hermes plugins install foxplay2024/hermes-xkit --enable
```

或在 Hermes Desktop 的 Capabilities → Plugins 里 Install from Git，
深链：`hermes://plugin/install?repo=foxplay2024/hermes-xkit&enable=1`
（永远先弹确认，不自动装）。

注意双开关：Python 半边（工具/后端）认 `plugins.enabled`，
Desktop 半边（侧栏/配置页）在 Capabilities → Plugins 里单独 opt-in，
默认都关。新版 shell 可能整包开关，以你版本实测为准。
覆盖安装/更新后设置保留（设置在 config.yaml、数据在 plugin-data，
都在插件目录外）；卸载（remove）会删设置、保留数据目录。

版本兼容：`requires_hermes: ">=0.23.6"`（只写下限、不钉死单版，
最新版与旧版都能跑；旧版缺的宿主接口走特性探测降级，Python 半边
照常）。

| Hermes 版本 | 状态 |
|---|---|
| v1.0.7（stable） | ✅ 隔离容器实测：validate/doctor/enable、handler 真调、dashboard |
| v1.0.6 | ✅ 隔离容器实测（同上） |
| v0.23.6 | ✅ 隔离容器实测（同上；桌面配置页未真机验） |
| v0.23.6 之前 | ⚠️ 未实测：插件 API 形态不同，不保证能装 |
| v1.0.7 之后 | 推测可跑（只写下限 + kwargs 过滤/接口探测降级），未实测 |

## 工具一览

| 工具 | 干什么 |
|---|---|
| `xkit_status` | 通道健康矩阵 + 运行时状态 |
| `xkit_read` / `xkit_comments` / `xkit_thread` | 读帖子 / 评论 / 整串 |
| `xkit_scrape` / `xkit_user` / `xkit_follow_list` | 扒账号帖子 / 资料 / 粉丝关注 |
| `xkit_search` / `xkit_search_users` | 搜帖子 / 搜账号 |
| `xkit_batch` | 批量读帖（链接数组） |
| `xkit_media` | 帖子/账号的图片视频链接（下载需配置开启） |
| `xkit_trends` / `xkit_hot` / `xkit_watch` | X 趋势 / 中文热榜（15 平台）/ 关键词涨速 |
| `xkit_cn` | 热榜话题逐个搜 X / 多平台选题池 |

返回统一信封 JSON 字符串 `{ok, command, channel, elapsedMs, truncated,
data, text, warnings, error}`：scrape/search 的 posts 在 `data` 顶层；
其余命令正文在 `text`，结构化字段在 `data`。失败看 `error.code`：
`bad_input` 参数错、`channels_down` 免费通道当前拿不到（稍后重试，
不等于内容不存在）、`busy` 队列忙、`timeout` 超时、`env_missing`
运行时问题、`bad_output` 输出异常。

随包 skill `hermes-xkit:xkit` 给模型工具路由与安全规矩，
用 `skill_view("hermes-xkit:xkit")` 显式加载。

## 配置页

侧栏入口 / Settings → Plugins 里的「𝕏 hermes-xkit」页
（与 dsh-xkit 0.3.2 设置栏目逐项对齐）：

- 顶部状态 chips：Python 版本、curl 是否可用、出口档位、下载源；
- **出网代理**：填 http/https/socks5 地址（留空直连），「测试连接」
  显示出口国家与延迟（后端 curl 测试，凭据走 stdin 不进进程参数）；
  账号密码只存本机、界面脱敏显示。「Clash 默认端口」/
  「v2rayN 默认端口」预设按钮只把 `socks5://127.0.0.1:7890` /
  `socks5://127.0.0.1:10808` 填入输入框（不自动保存/测试，填后可改，
  确认后点「保存设置」）。国内直连时搜索通道容易超时，配代理可明显改善；
- **下载地区**：自动判断 / 国内镜像 / 国外官方（Hermes 自带 Python、
  本插件不下载运行时，此项保留与 dsh-xkit 一致的设置口径）；
- **允许直连搜索**开关；
- **媒体下载**：允许开关、存放位置（默认 `~/Downloads/hermes-xkit`，
  可选择文件夹）、已用/上限进度、最多文件数（默认 20，1–500）与
  最多占用空间（默认 200MB，10MB–5GB）双上限谁先到谁生效；
  「在文件管理器中打开」「清理已下载」（只删插件自己下载登记的
  文件，你自己的文件不动，删前两步确认）。
  换位置旧文件不自动搬；上限调小到比已用少不删文件、只暂停新下载；
- 保存即生效，不用重启；「恢复默认」清掉保存值回落默认。

同一份设置也可在 Settings → Plugins 的自动表单或
`hermes plugins config hermes-xkit` 终端编辑器里改
（存 `plugins.entries.hermes-xkit.settings`）。
模型没有改设置的工具，也不能指定媒体存放路径。
后端（Python 半边）没启用时配置页会明确报错提示先启用，不会白屏。

### 与样图的差异（Hermes 官方限制）

- 侧栏形态：classic 界面是侧栏文字行；redesign（默认）界面里插件
  入口是 60px 图标栏按钮，label 只作 tooltip；
- 图标只能用 VS Code codicon（本插件用 `mention`），不能用 𝕏 字形/
  自定义图（𝕏 只出现在页面标题文字里）；
- 位置由 `order: 16` 在插件行内排序，不能保证紧挨「插件目录」；
- 另注册了命令面板「打开 hermes-xkit」与 Settings 页同组件入口兜底。

## 配置项

| 项 | 默认 | 说明 |
|---|---|---|
| `proxyUrl` | 空 | 出网代理（http/https/socks5/socks5h）；空则透传宿主 `HTTPS_PROXY` 等标准变量。配了代理但机器没有 curl 时测试连接明确报错，不会静默直连 |
| `downloadRegion` | `auto` | `auto` / `cn` / `global`（保留口径，见上） |
| `searchDirect` | `allow` | 「允许直连搜索」开关；`forbid` 时无 Tor 不许直连搜索服务（更隐私，成功率可能降）。只影响搜索类工具 |
| `allowMediaDownload` | `false` | 允许 `xkit_media` 下载（双上限、独占队列、count 按剩余钳制、下载中字节刹车） |
| `mediaDir` | 空 | 媒体存放位置，空 = `~/Downloads/hermes-xkit`；设置页可改，模型不能指定；不许根目录/家目录/系统目录 |
| `mediaMaxFiles` | `20` | 最多文件数（1–500） |
| `mediaMaxMB` | `200` | 最多占用 MB（10–5120） |
| `rsshubUrl` | 空 | 自建 RSSHub 地址（scrape 兜底） |
| `searxngUrl` | 空 | 本地 SearXNG 地址（搜索通道之一） |
| `torProxy` | 空 | Tor SOCKS 地址，如 `127.0.0.1:9050` |

可选 API key（Tavily/Exa/Keenable，免 key 也能用，配了只提限额）：
在设置表单的 secret 项里填（存凭据通道 `.env` 的
`XKIT_TAVILY_API_KEY` / `XKIT_EXA_API_KEY` / `XKIT_KEENABLE_API_KEY`，
不进 config.yaml）。不要写进仓库或聊天。

## 隐私与边界

- **搜索词外发**：只有搜索类工具 `xkit_search` / `xkit_search_users` /
  `xkit_watch` / `xkit_cn` 会把搜索词发往 Nitter 公开实例、DuckDuckGo、
  Startpage、Tavily、You.com、Exa（及你配置的本地 SearXNG）。
  索引类通道非实时。无 Tor 且未配代理时部分通道直连，出口 IP 会
  暴露给上述服务，返回 warnings 会明示；关「允许直连搜索」开关
  （`searchDirect: forbid`）可禁止直连。敏感词不要搜。
- 读帖/整串/批量请求 FxEmbed，失败落 X syndication 公开通道，再不行回退 vxTwitter（只把帖子 id 发给 api.vxtwitter.com 公开端点）与 X oEmbed（只把帖子 URL 发给 publish.x.com，正文可能截断并标注）；搜索词不外发给这两腿，XKIT_VXTWITTER=0 / XKIT_OEMBED=0 可关；评论/扒账号/资料/粉丝关注/媒体只请求 FxEmbed
  （scrape 另有可选自建 RSSHub 兜底），`xkit_trends` 请求榜单页、
  `xkit_hot` 请求 newsnow：这些非搜索工具不走搜索腿、不涉及 Tor 与
  直连搜索开关。`xkit_status` 用固定探针词试探各通道，不发送用户搜索词。
- 子进程环境是白名单构造，不继承 Hermes 的环境变量（标准代理变量与
  你配置的 key 是窄例外）；已登录的 Grok CLI 不会被调用（恒定禁用
  `XKIT_GROK=0`），不会花订阅池；SearXNG 不自启
  （`XKIT_SEARXNG_AUTOSTART=0`）；上游付费搜索腿（aimlapi）恒定
  不启用，相关环境变量永不透传，不花钱。
- 代理凭据只存本机、界面脱敏、测试连接凭据走 curl stdin，
  不进进程参数/日志/返回。
- 媒体下载默认关；开启后模型只能下到设置页文件夹，有文件数/容量
  双上限与清单登记，清理只删插件自己下载的文件。

## 数据目录与卸载

运行时数据在 Hermes 的 plugin-data（`$HERMES_HOME/plugin-data/hermes-xkit/`）：
状态文件（trends 快照/watch 基线）、媒体清单、隔离的 home/tmp。
媒体下载默认在 `~/Downloads/hermes-xkit`。
`hermes plugins remove hermes-xkit` 删插件与设置，数据目录保留，
彻底清理手动删它即可。

## 故障排查

- **工具没出现**：插件默认不启用，`hermes plugins enable hermes-xkit`
  后新会话加载；`hermes plugins doctor hermes-xkit` 看注册是否通过。
- **配置页报错**：Desktop 半边开了但 Python 半边没启用时后端端点
  不可用，按页面提示启用后刷新。
- **搜索腿全 DOWN 且 warnings 提 curl**：机器没装 curl，搜索通道
  依赖它。装 curl 后重试；`xkit_status` 的 `data.curlAvailable` 可确认。
- **`channels_down`**：免费通道抽风（常见）。先 `xkit_status` 看哪条
  腿挂了，稍后重试；搜索失败不等于没内容。
- **搜索结果旧**：索引通道非实时，属正常口径，warnings 已标注。

## 开发

```sh
python3 -m unittest discover -s tests -v   # 零依赖单测
hermes plugins validate .                  # 清单/注册校验
hermes plugins doctor hermes-xkit          # 真发现+注册
```

设计说明见 `docs/`。上游 muse-xkit 的许可与本地补丁说明见
`python/LICENSE` 与 `python/NOTICE`。
