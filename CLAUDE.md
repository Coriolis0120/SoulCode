# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

QQ Claude Code Bot - 通过 QQ 消息远程调用 Claude Code，实现移动端代码开发能力和 AI 伴侣功能。

## 核心架构

```
QQ 用户 → Napcat(QQ协议) → WebSocket → simple_bot.py → claude_wrapper.py → Claude Code CLI
```

数据流：
1. `simple_bot.py` 通过 WebSocket 连接 Napcat，接收 QQ 消息
2. `session_manager.py` 管理用户会话（每个用户独立工作目录 `workspace/user_{qq号}/`）
3. `claude_wrapper.py` 调用 Claude Code CLI 子进程，解析 NDJSON 输出
4. 响应通过 WebSocket 发回 QQ（支持文本、图片、文件、表情）

## 项目结构

```
qq-claude-bot/
├── simple_bot.py           # QQ Bot 主程序（主要使用）
├── claude_wrapper.py       # Claude Code CLI 封装
├── session_manager.py      # 会话管理
├── scheduler.py            # 定时任务调度器
├── time_parser.py          # 自然语言时间解析
├── trigger_manager.py      # 话题触发器管理
├── topic_trigger.py        # 主动聊天触发器
├── topic_searcher.py       # 话题搜索器（可独立运行）
├── reply_delay.py          # 回复延迟模拟（模拟真人打字）
├── time_context.py         # 时间上下文感知（根据时间调整行为）
├── emotion_state.py        # 情绪状态连续性（跨对话保持情绪）
├── emotion_analyzer.py     # 情绪分析器（关键词/颜文字识别）
├── life_simulator.py       # 生活模拟器（生成主动聊天话题）
├── schedule_manager.py     # 日程管理（SCHEDULE.md 读写）
├── user_config.py          # 用户级别配置管理
├── config_schema.py        # 配置项 Schema 定义
├── netease_api.py          # 网易云音乐 API 封装
├── auth_browser.py         # 认证浏览器 MCP Server
├── config.py               # 配置文件（含系统提示词、表情映射、功能开关）
├── qq_mcp_server.py        # MCP Server（QQ 工具）
├── bot.py                  # 基于 ncatbot 的替代实现（备用）
├── test_*.py               # 测试文件
├── CLAUDE.md               # 本文件
└── workspace/              # 用户工作目录
    ├── sessions.json       # 会话持久化
    ├── scheduled_tasks.json # 定时任务持久化
    ├── secrets.json        # 敏感配置（API Key、Token 等）
    ├── _shared/            # 多用户共享资源
    └── user_{qq}/          # 每个用户的独立空间
        ├── SOUL.md         # 专属人格设定
        ├── MEMORY.md       # 长期记忆
        ├── SCHEDULE.md     # 日程安排
        ├── TRIGGERS.md     # 话题触发器记录
        ├── CONFIG.json     # 用户级别配置
        ├── bot.log         # Bot 日志（可被 Bot 自己读取）
        ├── emojis/         # 用户表情包
        ├── images/         # 生成的图片
        ├── received_images/ # 接收的图片
        ├── received_files/ # 接收的文件
        ├── auth_cookies/   # 网站登录态 Cookies
        └── browser_screenshots/ # 浏览器截图
```

## 常用命令

```bash
# 启动 Bot（前台运行，方便调试）
PYTHONUNBUFFERED=1 python3 simple_bot.py

# 后台运行
PYTHONUNBUFFERED=1 nohup python3 simple_bot.py > /dev/null 2>&1 &

# 停止 Bot
pkill -f simple_bot.py

# 查看实时日志
tail -f /root/qq-claude-bot/bot.log

# 查看 Claude Code 日志
tail -f /tmp/claude_wrapper.log

# 手动补充话题（为所有用户）
python3 topic_searcher.py

# 为指定用户补充话题
python3 topic_searcher.py --user 3518852911

# 手动测试 Claude Code（干净环境，避免嵌套检测）
env -i HOME=$HOME PATH="$PATH" claude -p "回复你好" --output-format stream-json --verbose
```

## 关键文件

| 文件 | 职责 |
|------|------|
| `simple_bot.py` | QQ Bot 主程序：WebSocket 连接、消息处理、API 调用、图片/文件/表情发送、/config 命令 |
| `claude_wrapper.py` | Claude Code CLI 封装：子进程调用、NDJSON 解析、危险命令过滤 |
| `session_manager.py` | 会话管理：用户会话、claude_session_id 持久化到 `workspace/sessions.json` |
| `scheduler.py` | 定时任务调度器：支持延时/定时发送消息，任务持久化到 `workspace/scheduled_tasks.json` |
| `time_parser.py` | 自然语言时间解析：支持 "10分钟后"、"明天早上9点" 等中文表达式 |
| `trigger_manager.py` | 话题触发器管理：读写 TRIGGERS.md，管理话题优先级和状态 |
| `topic_trigger.py` | 主动聊天触发器：定期检查是否应该发送主动消息 |
| `topic_searcher.py` | 话题搜索器：从网络搜索话题并补充到 TRIGGERS.md（可独立运行） |
| `reply_delay.py` | 回复延迟模拟：根据消息长度计算打字延迟，让回复更像真人 |
| `time_context.py` | 时间上下文感知：根据时间段调整延迟和行为（深夜困倦等） |
| `emotion_state.py` | 情绪状态连续性：跨对话保持情绪状态，让交互更连贯 |
| `emotion_analyzer.py` | 情绪分析器：关键词匹配、颜文字识别、用户情绪感知 |
| `life_simulator.py` | 生活模拟器：生成符合人格和时间的生活事件作为主动聊天话题 |
| `schedule_manager.py` | 日程管理：SCHEDULE.md 读写、获取用户当前活动 |
| `user_config.py` | 用户配置管理：每个用户独立的 CONFIG.json |
| `config_schema.py` | 配置项 Schema：集中定义所有配置项的元数据 |
| `netease_api.py` | 网易云音乐 API：搜索歌曲、获取歌词 |
| `auth_browser.py` | 认证浏览器 MCP：保存 Cookies、访问登录态页面 |
| `config.py` | 配置：Napcat 地址、白名单、系统提示词、功能开关、表情映射 |
| `qq_mcp_server.py` | MCP Server：提供 QQ 相关工具（发消息、发文件、定时任务、音乐、OCR、语音识别等） |

> 注：`bot.py` 是基于 ncatbot 库的替代实现，当前主要使用 `simple_bot.py`

## 关键技术点

### 嵌套会话检测问题

Claude Code 在检测到自己在 Claude Code 会话中运行时会拒绝工作（退出码 1）。解决方法是使用最小环境变量集：

```python
env = {
    "PATH": os.environ.get("PATH", ""),
    "HOME": os.environ.get("HOME", "/root"),
    "USER": os.environ.get("USER", "root"),
    "PWD": session.working_dir,
    "TERM": "xterm",
    "LANG": "en_US.UTF-8",
}
```

必须移除的环境变量：`CLAUDECODE`、`CLAUDE_CODE_ENTRYPOINT`、`CLAUDE_AGENT_SDK_VERSION`、`CLAUDE_CODE_ENABLE_SDK_FILE_CHECKPOINTING`

### Claude 会话 ID 管理

- 首次调用不使用 `--resume`，Claude Code 会生成新的 session_id
- 从返回的 `system` 或 `result` 消息中提取真实 session_id 并保存到 `Session.claude_session_id`
- 后续调用使用 `--resume {session_id}` 恢复对话
- 会话数据持久化在 `workspace/sessions.json`

### Claude Code 输出格式

使用 `--output-format stream-json --verbose` 时输出 NDJSON：

| 消息类型 | 说明 |
|----------|------|
| `system` | 系统消息，包含 session_id（首次调用时返回） |
| `assistant` | 助手消息，content 数组包含 text/thinking/tool_use |
| `result` | 最终结果，包含完整回复和 session_id |
| `user` | 可能包含工具结果（如 MCP 返回的图片，base64 编码） |

### 文件发送机制

Bot 会自动发送 Claude Code 创建的文件到 QQ：
- 检测 `Write` 工具调用的 `file_path`
- 使用 base64 编码通过 `file` 消息类型发送
- 仅发送用户 workspace 目录内的文件（安全限制）

### 消息合并机制

Bot 会缓冲用户消息（5秒），合并连续发送的多条消息：
- 非命令消息会等待 5 秒，检查是否有后续消息
- 多条消息按换行符合并后一起处理
- 命令消息（以 `/` 开头）立即处理，不等待

### 表情发送机制

Bot 支持根据回复情绪自动发送表情图片：

**工作流程：**
1. Claude 回复末尾附带 `[EMOJI:情绪]` 标签（通过系统提示词引导）
2. Bot 解析标签，从回复中移除标签文本
3. 如果没有标签，`emotion_analyzer.py` 会自动分析文本情绪
4. 根据概率 `EMOJI_PROBABILITY` 决定是否发送
5. 从 `EMOJI_MAPPING` 查找对应表情文件，或直接匹配 `{情绪}.png`
6. 使用 base64 编码发送到 QQ

**配置项（config.py）：**
```python
EMOJI_ENABLED = True                    # 是否启用
EMOJI_PROBABILITY = 0.5                 # 发送概率 (0.0 - 1.0)
EMOJI_DIR_NAME = "emojis"               # 表情目录名（相对于用户 workspace）
EMOJI_TAG_PATTERN = r'\[EMOJI:([^\]]+)\]'  # 标签正则
```

**表情文件位置：** `workspace/user_{qq}/emojis/`

### 用户接收文件/图片

当用户发送图片或文件时，Bot 会：
- 下载到 `workspace/user_{qq}/received_images/` 或 `received_files/`
- 在消息中附加文件路径信息
- Claude 使用 Read 工具读取文件，或用图片分析工具处理图片
- 语音消息下载到 `received_files/`（.amr 格式）

### 用户专属文件

每个用户工作目录下有多个特殊文件：
- `SOUL.md` - 专属人格设定，定义 Claude 的性格、说话风格
- `MEMORY.md` - 长期记忆，记录关于用户的重要信息（基本信息、喜好、重要事件、回忆）
- `SCHEDULE.md` - 日程安排，记录今日日程、本周日程、固定日程、待办事项
- `TRIGGERS.md` - 话题触发器，存储主动聊天话题
- `CONFIG.json` - 用户级别配置，覆盖全局默认配置

这些文件会在每次对话时自动注入到系统提示中。

### 日程管理机制

`ScheduleManager` 管理 SCHEDULE.md 文件：
- 支持今日日程、本周日程、固定日程、待办事项四种类型
- `get_current_activity()` 方法检查用户当前是否在上课/开会
- 主动聊天前会检查 SCHEDULE.md，避免在用户忙碌时打扰

**SCHEDULE.md 格式：**
```markdown
# 日程安排（2026-03-17 周一）

## 今日日程
- [ ] 15:10 计算机组织与体系结构
- [x] 22:00 晚间例会

## 本周日程
- [ ] 周三 项目汇报

## 固定日程
- 每周一 10:00 组会

## 待办事项
- [ ] 充值澡卡
- [x] 已完成的事项

## 元数据
- last_updated: 2026-03-17T14:20:00
```

### 定时消息机制

Bot 支持延时/定时发送消息，实现主动发消息能力：

**工作流程：**
1. Claude 调用 `qq_schedule_message` MCP 工具创建定时任务
2. 任务保存到 `workspace/scheduled_tasks.json`
3. `TaskScheduler` 每 10 秒检查一次到期任务
4. 到期时调用 Claude Code 生成回复并发送

**时间表达式支持：**
- 相对时间："10分钟后"、"1小时后"、"30秒后"、"2天后"
- 绝对时间："明天早上9点"、"下午3点"、"今晚8点"、"明天下午5点半"
- 周期性："每天9点"、"每周一10点"、"每月1号10点"

**并发控制：**
- 使用 `_running_task_ids` 集合防止同一任务重复执行
- 使用用户级锁 `_user_locks` 防止定时任务与对话冲突
- 如果定时任务触发时用户正在对话，任务会等待对话完成后执行

### 主动聊天机制（话题触发器）

Bot 支持在用户不活跃时主动发起聊天，基于话题触发器和生活模拟器实现：

**工作流程：**
1. `TopicTrigger` 定期检查所有用户（`TOPIC_CHECK_INTERVAL`）
2. 检查用户是否满足触发条件：距上次主动消息超过阈值、用户不活跃、非静默时段
3. 优先使用 `LifeSimulator` 生成的生活事件（70% 概率），否则从 TRIGGERS.md 选择话题
4. 检查 SCHEDULE.md，如果用户正在上课/开会则跳过
5. 随机延迟后发送
6. 调用 Claude 生成消息并发送

**生活模拟器：**
- 根据当前时间和人格生成符合场景的生活事件
- 例如：深夜生成"还在熬夜"、中午生成"在吃饭"
- 失败时使用备用事件

**TRIGGERS.md 格式：**
```markdown
### 高优先级（50%概率）
- [ ] 话题1 @过期:2026-03-17
- [x] 已完成话题

### 中优先级（30%概率）
- [ ] 话题2（长期话题）

### 低优先级（10%概率）
- [ ] 话题3
```

**话题补充机制：**
- 当话题不足时（< `TOPIC_AUTO_REFILL_THRESHOLD`），自动调用 Claude 搜索网络补充
- 也可手动运行 `python3 topic_searcher.py` 批量补充

### 情绪分析机制

`EmotionAnalyzer` 提供情绪识别能力：
- **关键词匹配**：检测"开心"、"难过"、"撒娇"等情绪关键词
- **颜文字识别**：识别 `(≧▽≦)`、`(つ´ω`)つ` 等颜文字
- **用户情绪感知**：分析用户消息的情绪，返回极简提示如"【他很开心】"

### 用户配置机制

每个用户可以有独立的配置，存储在 `CONFIG.json`：
- 配置优先级：用户配置 > 全局默认
- 支持的配置项：打字延迟、时间上下文、情绪状态、表情发送、主动聊天、生活模拟等
- 配置项定义集中在 `config_schema.py`

## QQ 用户命令

| 命令 | 说明 |
|------|------|
| `/reset` | 重置会话，开始新对话 |
| `/help` | 显示帮助信息 |
| `/status` | 查看当前会话状态 |
| `/soul` | 查看专属人格设定 |
| `/config` | 查看所有功能开关状态 |
| `/config <功能> on/off` | 开启/关闭指定功能 |

### /config 功能开关

支持的功能名称（可用别名）：
- `typing` / `delay` / `打字` - 打字延迟模拟
- `time` / `时间` - 时间上下文感知
- `emotion` / `情绪` - 情绪状态连续性
- `emoji` / `表情` - 表情发送
- `emoji_prob` / `表情概率` - 表情发送概率
- `topic` / `trigger` / `主动聊天` - 主动聊天触发器
- `refill` / `补充` - 话题自动补充
- `scheduler` / `定时` - 定时消息调度器
- `life` / `生活` - 生活模拟
- `typing_status` / `输入状态` - 输入状态显示
- `tool_status` / `工具状态` - 工具状态消息

示例：
- `/config typing off` - 关闭打字延迟
- `/config 表情 on` - 开启表情发送
- `/config emoji_prob 0.8` - 设置表情发送概率为 80%

## 配置

编辑 `config.py`：
- `NAPCAT_WS_URL` / `NAPCAT_TOKEN` - Napcat WebSocket 地址和令牌
- `ALLOWED_USERS` - 白名单 QQ 号列表（空列表允许所有用户）
- `ALLOWED_GROUPS` - 白名单群号列表
- `GLOBAL_SYSTEM_PROMPT` - 全局系统提示词
- `BLOCKED_COMMANDS` - 危险命令过滤列表
- `EMOJI_*` - 表情发送相关配置
- `EMAIL_CONFIGS` - SMTP 邮件配置（从 secrets.json 读取）
- `NETEASE_MUSIC_U` - 网易云音乐登录 Cookie（从 secrets.json 读取）
- `BAIDU_OCR_CONFIG` - 百度 OCR 配置（从 secrets.json 读取）

敏感配置存储在 `workspace/secrets.json`：
```json
{
  "napcat_token": "xxx",
  "email_configs": {...},
  "netease_music_u": "xxx",
  "baidu_ocr": {"api_key": "xxx", "secret_key": "xxx"}
}
```

## MCP 工具

### 内置 MCP 工具（通过 qq_mcp_server.py）

| 工具 | 说明 |
|------|------|
| `qq_send_file` | 发送文件到 QQ（仅限工作目录内） |
| `qq_send_image` | 发送本地图片到 QQ |
| `qq_send_message` | 发送额外文本消息 |
| `qq_download_image` | 从 URL 下载图片并发送到 QQ |
| `qq_generate_qrcode` | 生成二维码并发送到 QQ |
| `qq_schedule_message` | 设置定时消息，支持中文时间表达式和周期性任务 |
| `qq_list_scheduled_tasks` | 查看当前用户的定时任务列表 |
| `qq_cancel_scheduled_task` | 取消定时任务 |
| `qq_send_email` | 发送邮件 |
| `netease_search_song` | 搜索网易云音乐歌曲 |
| `netease_get_lyric` | 获取歌曲歌词 |
| `netease_get_song_url` | 获取歌曲播放链接 |
| `qq_ocr_image` | 图片文字识别（使用百度 OCR） |
| `qq_recognize_speech` | 语音转文字（使用智谱 GLM-ASR） |
| `qq_get_config` | 查看 Bot 配置状态 |
| `qq_set_config` | 修改 Bot 配置 |

这些工具通过环境变量获取当前用户 ID 和工作目录，无需手动传递：
- `QQ_USER_ID` - 当前用户 QQ 号
- `QQ_IS_GROUP` - 是否为群消息
- `QQ_WORKSPACE` - 用户工作目录路径

### 认证浏览器 MCP（auth_browser.py）

| 工具 | 说明 |
|------|------|
| `auth_browser_save_cookies` | 保存网站 Cookies |
| `auth_browser_fetch` | 使用 Cookies 访问登录态页面 |
| `auth_browser_login` | 自动登录网站并保存 Cookies |
| `auth_browser_list_sites` | 列出已保存 Cookies 的网站 |
| `auth_browser_delete_cookies` | 删除网站 Cookies |

### 外部 MCP 工具

Bot 还配置了以下外部 MCP 工具（配置在 `~/.claude.json`）：

| 工具 | 说明 |
|------|------|
| `mcp__cogview__generate_image` | 智谱 AI CogView 图片生成 |
| `mcp__web-reader__webReader` | 网页内容读取 |
| `mcp__web-search-prime__web_search_prime` | 网络搜索 |
| `mcp__zai-mcp-server__*` | 图片/视频分析工具集 |

## 图片生成（CogView MCP）

Bot 支持通过智谱 AI CogView 生成图片：
- MCP 服务器配置在 `~/.claude.json` 中
- 用户说 "生成一只小猫的图片" 即可触发
- 生成的图片通过 base64 编码发送到 QQ，同时保存到用户的 `workspace/user_{qq}/images/` 目录

**可用模型：**

| 模型 | 特点 |
|------|------|
| `cogview-4` | 最新模型，60亿参数，支持中英文文字生成（默认） |
| `cogview-3-plus` | 高质量图像生成，效果接近 MidJourney V6 |
| `cogview-3-flash` | 快速图像生成，适合创意产业 |

默认使用 `cogview-4`，配置在 `/root/cogview-mcp/server.py` 中修改。

## 网易云音乐

Bot 支持网易云音乐相关功能：
- 搜索歌曲：`netease_search_song`
- 获取歌词：`netease_get_lyric`
- 获取歌曲链接：`netease_get_song_url`

需要配置 `NETEASE_MUSIC_U` Cookie（在 secrets.json 中）才能使用登录态功能。

## 依赖

```
websockets>=12.0  # WebSocket 连接
httpx             # HTTP 客户端（下载图片、发送 base64、API 调用）
mcp               # MCP Server 框架
playwright        # 浏览器自动化（auth_browser.py 使用）
requests          # HTTP 请求（百度 OCR 使用）
```

安装依赖：
```bash
pip install websockets httpx mcp playwright requests
playwright install chromium  # 安装浏览器
```

## 常见问题排查

### Bot 没有响应

1. 检查 Bot 是否运行：`ps aux | grep simple_bot`
2. 检查 WebSocket 连接：查看日志是否有 "WebSocket 连接成功"
3. 检查 Napcat 是否运行：`curl http://localhost:3001`

### 表情没有发送

1. 检查 `EMOJI_ENABLED` 是否为 `True`
2. 检查 `EMOJI_PROBABILITY` 概率设置
3. 确认表情文件存在于 `workspace/user_{qq}/emojis/` 目录
4. 确认系统提示词中的 "可用情绪" 列表包含该情绪

### Claude Code 拒绝工作

1. 确认没有嵌套运行（在 Claude Code 会话中调用）
2. 检查环境变量是否正确过滤

### 多个 Bot 实例运行

```bash
# 查看所有实例
ps aux | grep simple_bot
# 停止所有实例
pkill -f simple_bot.py
```

### 定时任务未执行

1. 检查调度器是否启动：日志中应有 "调度器启动"
2. 检查任务文件：`cat workspace/scheduled_tasks.json`
3. 检查任务状态是否为 `pending`
4. 检查触发时间是否已到
5. 如果 Bot 重启，待执行任务会自动恢复

### 主动聊天没有触发

1. 检查 `TOPIC_TRIGGER_ENABLED` 是否为 `True`
2. 检查用户是否在静默时段（23:00-08:00）
3. 检查 TRIGGERS.md 是否有待触发话题
4. 检查用户是否正在对话（对话中不会触发）
5. 检查 SCHEDULE.md 是否显示用户在忙碌

### OCR/语音识别失败

1. 检查 `BAIDU_OCR_CONFIG` 是否配置正确
2. 检查百度 OCR API 是否有配额
3. 语音识别使用智谱 GLM-ASR，与图片生成共用 API Key

## 架构设计原则

### 配置项集中管理

所有用户可配置项的元数据集中在 `config_schema.py` 定义：
- 配置键名、显示名称、别名、类型、默认值、验证函数
- 消除 `config.py`、`user_config.py`、`simple_bot.py` 中的重复定义
- 新增配置项只需在 `CONFIG_SCHEMA` 中添加一条记录

### 敏感信息分离

敏感配置（Token、API Key、Cookie 等）存储在 `workspace/secrets.json`：
- 不提交到 Git（已加入 .gitignore）
- 运行时通过 `_load_secrets()` 加载
- 提供 `secrets.json.example` 作为模板

### 用户隔离

每个用户有独立的工作目录：
- 会话、记忆、配置、文件完全隔离
- MCP 工具通过环境变量获取用户信息，自动路由到正确目录
