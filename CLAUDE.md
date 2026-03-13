# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

QQ Claude Code Bot - 通过 QQ 消息远程调用 Claude Code，实现移动端代码开发能力。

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
├── simple_bot.py        # QQ Bot 主程序（主要使用）
├── claude_wrapper.py    # Claude Code CLI 封装
├── session_manager.py   # 会话管理
├── scheduler.py         # 定时任务调度器
├── time_parser.py       # 自然语言时间解析
├── trigger_manager.py   # 话题触发器管理
├── topic_trigger.py     # 主动聊天触发器
├── topic_searcher.py    # 话题搜索器（可独立运行）
├── reply_delay.py       # 回复延迟模拟（模拟真人打字）
├── time_context.py      # 时间上下文感知（根据时间调整行为）
├── emotion_state.py     # 情绪状态连续性（跨对话保持情绪）
├── config.py            # 配置文件（含系统提示词、表情映射、功能开关）
├── qq_mcp_server.py     # MCP Server（QQ 工具）
├── bot.py               # 基于 ncatbot 的替代实现（备用）
├── test_*.py            # 测试文件
├── CLAUDE.md            # 本文件
└── workspace/           # 用户工作目录
    ├── sessions.json    # 会话持久化
    ├── scheduled_tasks.json  # 定时任务持久化
    └── user_{qq}/       # 每个用户的独立空间
        ├── SOUL.md      # 专属人格设定
        ├── MEMORY.md    # 长期记忆
        ├── TRIGGERS.md  # 话题触发器记录
        ├── bot.log      # Bot 日志（可被 Bot 自己读取）
        ├── emojis/      # 用户表情包
        ├── images/      # 生成的图片
        ├── received_images/  # 接收的图片
        └── received_files/   # 接收的文件
```

## 常用命令

```bash
# 启动 Bot（前台运行，方便调试）
PYTHONUNBUFFERED=1 python3 simple_bot.py

# 后台运行（日志自动写入 workspace/user_{qq}/bot.log）
PYTHONUNBUFFERED=1 nohup python3 simple_bot.py > /dev/null 2>&1 &

# 停止 Bot
pkill -f simple_bot.py

# 查看实时日志（根据 LOG_USER_ID 配置）
tail -f workspace/user_3518852911/bot.log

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
| `config.py` | 配置：Napcat 地址、白名单、系统提示词、功能开关、表情映射、话题触发器配置 |
| `qq_mcp_server.py` | MCP Server：提供 qq_send_file、qq_send_image、qq_send_message、qq_download_image、qq_schedule_message 等工具（通过环境变量获取用户信息） |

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
3. 根据概率 `EMOJI_PROBABILITY` 决定是否发送
4. 从 `EMOJI_MAPPING` 查找对应表情文件，或直接匹配 `{情绪}.png`
5. 使用 base64 编码发送到 QQ

**配置项（config.py）：**
```python
EMOJI_ENABLED = True                    # 是否启用
EMOJI_PROBABILITY = 0.4                 # 发送概率 (0.0 - 1.0)
EMOJI_DIR_NAME = "emojis"               # 表情目录名（相对于用户 workspace）
EMOJI_TAG_PATTERN = r'\[EMOJI:([^\]]+)\]'  # 标签正则

EMOJI_MAPPING = {
    "开心": ["开心.png"],
    "心动": ["心动.png"],
    "贴贴": ["贴贴.png"],
    "高兴": ["开心.png"],  # 同义词映射
    # ... 更多映射
}
```

**表情文件位置：** `workspace/user_{qq}/emojis/`

### 用户接收文件/图片

当用户发送图片或文件时，Bot 会：
- 下载到 `workspace/user_{qq}/received_images/` 或 `received_files/`
- 在消息中附加文件路径信息
- Claude 使用 Read 工具读取文件，或用图片分析工具处理图片

### 用户专属文件

每个用户工作目录下有三个特殊文件：
- `SOUL.md` - 专属人格设定，定义 Claude 的性格、说话风格
- `MEMORY.md` - 长期记忆，记录关于用户的重要信息
- `TRIGGERS.md` - 话题触发器，存储主动聊天话题

这三个文件会在每次对话时自动注入到系统提示中。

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

**并发控制：**
- 使用 `_running_task_ids` 集合防止同一任务重复执行
- 使用用户级锁 `_user_locks` 防止定时任务与对话冲突
- 如果定时任务触发时用户正在对话，任务会等待对话完成后执行

**配置项（config.py）：**
```python
SCHEDULER_CHECK_INTERVAL = 10   # 检查间隔（秒）
SCHEDULER_MAX_TASKS_PER_USER = 10  # 每用户最大待执行任务数
```

### 主动聊天机制（话题触发器）

Bot 支持在用户不活跃时主动发起聊天，基于话题触发器实现：

**工作流程：**
1. `TopicTrigger` 每 5 分钟检查所有用户（`TOPIC_CHECK_INTERVAL`）
2. 检查用户是否满足触发条件：距上次主动消息超过阈值、用户不活跃、非静默时段
3. 从 TRIGGERS.md 按优先级概率选择话题
4. 随机延迟 10-60 分钟后发送
5. 调用 Claude 生成消息并发送

**话题补充机制：**
- 当话题不足时（< `TOPIC_AUTO_REFILL_THRESHOLD`），自动调用 Claude 搜索网络补充
- 也可手动运行 `python3 topic_searcher.py` 批量补充

**TRIGGERS.md 格式：**
```markdown
### 高优先级（30%概率）
- [ ] 话题1
- [x] 已完成话题

### 中优先级（15%概率）
- [ ] 话题2

### 低优先级（5%概率）
- [ ] 话题3
```

**配置项（config.py）：**
```python
TOPIC_TRIGGER_ENABLED = True           # 是否启用
TOPIC_CHECK_INTERVAL = 300            # 检查间隔（秒）
TOPIC_MIN_INTERVAL_HOURS = 4          # 两次主动消息最小间隔（小时）
TOPIC_USER_INACTIVE_HOURS = 2         # 用户不活跃阈值（小时）
TOPIC_QUIET_HOURS_START = 23          # 静默时段开始（时）
TOPIC_QUIET_HOURS_END = 8             # 静默时段结束（时）
TOPIC_AUTO_REFILL_ENABLED = True      # 是否自动补充话题
TOPIC_AUTO_REFILL_THRESHOLD = 2       # 触发补充的话题数阈值
```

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
- `topic` / `trigger` / `主动聊天` - 主动聊天触发器
- `refill` / `补充` - 话题自动补充
- `scheduler` / `定时` - 定时消息调度器

示例：
- `/config typing off` - 关闭打字延迟
- `/config 表情 on` - 开启表情发送

## 配置

编辑 `config.py`：
- `NAPCAT_WS_URL` / `NAPCAT_TOKEN` - Napcat WebSocket 地址和令牌
- `ALLOWED_USERS` - 白名单 QQ 号列表（空列表允许所有用户）
- `ALLOWED_GROUPS` - 白名单群号列表
- `GLOBAL_SYSTEM_PROMPT` - 全局系统提示词（注入人格、输出格式规则、沙箱限制、表情规则）
- `BLOCKED_COMMANDS` - 危险命令过滤列表（sudo、rm -rf、apt install 等）
- `EMOJI_*` - 表情发送相关配置

## MCP 工具

### 内置 MCP 工具（通过 qq_mcp_server.py）

Bot 提供 MCP 工具供 Claude 调用：

| 工具 | 说明 |
|------|------|
| `qq_send_file` | 发送文件到 QQ（仅限工作目录内） |
| `qq_send_image` | 发送本地图片到 QQ |
| `qq_send_message` | 发送额外文本消息 |
| `qq_download_image` | 从 URL 下载图片并发送到 QQ |
| `qq_schedule_message` | 设置定时消息，支持中文时间表达式 |
| `qq_list_scheduled_tasks` | 查看当前用户的定时任务列表 |
| `qq_cancel_scheduled_task` | 取消定时任务 |

这些工具通过环境变量获取当前用户 ID 和工作目录，无需手动传递：
- `QQ_USER_ID` - 当前用户 QQ 号
- `QQ_IS_GROUP` - 是否为群消息
- `QQ_WORKSPACE` - 用户工作目录路径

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

## 依赖

```
websockets>=12.0  # WebSocket 连接
httpx             # HTTP 客户端（下载图片、发送 base64）
mcp               # MCP Server 框架
```

安装依赖：
```bash
pip install websockets httpx mcp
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

### 定时任务重复执行

已通过 `_running_task_ids` 集合修复，如果仍有问题：
1. 检查日志中是否有 "任务 xxx 到期，开始执行" 重复出现
2. 检查 `workspace/scheduled_tasks.json` 中是否有重复任务

## 2025-03-13 更新日志

### 记忆更新机制改用 sub-agent

**问题**：之前使用 `[MEMORY:类型:内容]` 标签让 AI 输出，但 AI 经常不加标签，导致记忆不更新。

**解决方案**：每次对话结束后，启动 sub-agent 自动更新 MEMORY.md：

```python
# 在 simple_bot.py 中
asyncio.create_task(self._update_memory_with_subagent(
    session.working_dir,
    message,      # 用户消息
    full_response # AI 回复
))
```

**sub-agent 工作流程**：
1. 接收对话记录（用户消息 + AI 回复）
2. 读取 MEMORY.md
3. 判断是否有重要信息需要记录
4. 用 Edit 工具更新对应部分（基本信息、喜好、重要事件、回忆）
5. 没有重要信息则什么都不做

**配置**：
- 使用全局锁 `_memory_update_lock` 防止并发更新
- 超时时间：30 秒

### 话题记录改为 AI 直接编辑

**问题**：`[TOPIC:优先级:话题]` 标签也经常不被 AI 输出。

**解决方案**：系统提示词引导 AI 发现话题时直接用 Edit 工具更新 TRIGGERS.md：

```
### 主动聊天话题（TRIGGERS.md）

当发现可以主动找他聊天的话题时，用 Edit 工具添加到 TRIGGERS.md！

示例：用户说"我最近开始健身了"
→ 用 Edit 在 TRIGGERS.md 高优先级部分添加：- [ ] 最近健身练得怎么样
```

### 标签简化

**删除的代码**：
- `TRIGGER_TAG_PATTERN` - TOPIC 标签正则
- `MEMORY_TAG_PATTERN` - MEMORY 标签正则
- 标签解析方法
- `_update_memory()` - 记忆更新方法（~150 行）
- 相关辅助方法

**保留的标签**：
- `[EMOJI:情绪]` - 仍然使用标签方式，用于发送表情图片

### MCP 文件发送修复

**问题**：`qq_send_file` 返回心跳包/meta_event，而非 API 响应，导致判断发送失败。

**解决方案**：在 WebSocket 响应中循环等待，直到收到匹配 `echo` 的真正响应：

```python
await ws.send(json.dumps(payload))

# 等待响应（跳过心跳包等事件）
while True:
    response = await asyncio.wait_for(ws.recv(), timeout=60)
    result = json.loads(response)
    # 检查是否是我们的 API 响应（有 echo 字段且匹配）
    if result.get("echo") == "mcp_send_file":
        return result
    # 跳过心跳包、meta_event 等
```

### 日志位置改进

**问题**：日志写入到 `/tmp/bot.log`，Bot 无法读取自己的日志。

**解决方案**：日志写入到用户目录 `workspace/user_{qq}/bot.log`：

```python
# config.py
LOG_USER_ID = "3518852911"  # 日志写入到哪个用户目录

# simple_bot.py
class TeeOutput:
    """同时输出到终端和文件"""
    def write(self, message):
        self.terminal.write(message)
        self.log.write(message)
        self.log.flush()
```

Bot 现在可以用 Read 工具读取自己的日志文件。

### 系统提示词精简

**删除**：
- 人格设定部分（已由 SOUL.md 提供）
- 冗余的 TOPIC/MEMORY 标签说明

**保留**：
- Bot 能力说明
- 安全限制
- EMOJI 标签规则
- 记忆/话题编辑指引（引导用 Edit 工具）
