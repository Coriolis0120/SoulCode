# QQ Claude Code Bot

通过 QQ 消息远程调用 Claude Code，实现移动端代码开发能力。

## ✨ 功能特性

- 💬 **远程编程** - 通过 QQ 消息让 Claude 帮你写代码、调试、重构
- 🖼️ **图片生成** - 使用智谱 AI CogView 生成图片
- 📁 **文件传输** - 发送/接收文件和图片
- ⏰ **定时消息** - 设置延时/定时提醒
- 💝 **个性化** - 每个用户独立的 SOUL（人格）、MEMORY（记忆）、TRIGGERS（话题）
- 😊 **表情互动** - 根据情绪自动发送表情包

## 🏗️ 架构

```
QQ 用户 → Napcat(QQ协议) → WebSocket → Bot → Claude Code CLI
```

## 📦 安装

### 1. 安装依赖

```bash
pip install websockets httpx mcp
```

### 2. 安装 Claude Code CLI

```bash
npm install -g @anthropic-ai/claude-code
```

### 3. 安装 Napcat

参考 [Napcat 文档](https://github.com/NapNeko/NapCatQQ) 安装并配置。

### 4. 配置 Bot

```bash
# 复制配置模板
cp config.example.py config.py

# 编辑配置，填入你的 Token
vim config.py
```

需要修改的配置项：
- `NAPCAT_TOKEN` - Napcat 的 access_token
- `ALLOWED_USERS` - 白名单 QQ 号（留空允许所有人）
- `ALLOWED_GROUPS` - 白名单群号（可选）

### 5. 配置 API Keys（重要！）

本 Bot 依赖多个外部 API，需要自行配置：

#### Claude API

Bot 使用 Claude Code CLI，需要配置 Anthropic API Key：

```bash
# 登录 Claude Code（会引导你配置 API Key）
claude

# 或手动设置环境变量
export ANTHROPIC_API_KEY="your-api-key-here"
```

#### MCP 服务配置

在 `~/.claude.json` 中配置 MCP 服务器：

```json
{
  "mcpServers": {
    "cogview": {
      "command": "python",
      "args": ["/path/to/cogview-mcp/server.py"],
      "env": {
        "ZHIPU_API_KEY": "你的智谱AI_API_Key"
      }
    },
    "web-search-prime": {
      "command": "python",
      "args": ["/path/to/web-search-prime/server.py"]
    },
    "zai-mcp-server": {
      "command": "python",
      "args": ["/path/to/zai-mcp-server/server.py"],
      "env": {
        "OPENAI_API_KEY": "你的OpenAI_API_Key"
      }
    }
  }
}
```

| MCP 服务 | 用途 | 需要的 API Key |
|----------|------|----------------|
| `cogview` | 图片生成 | 智谱 AI API Key（[获取地址](https://open.bigmodel.cn/)） |
| `web-search-prime` | 网络搜索 | 无（或配置搜索 API） |
| `zai-mcp-server` | 图片/视频分析 | OpenAI API Key（可选） |
| `web-reader` | 网页读取 | 无 |

> 💡 **提示**：如果不配置这些 MCP 服务，Bot 仍可正常对话和写代码，但图片生成、网络搜索等功能将不可用。

## 🚀 运行

```bash
# 前台运行（调试用）
PYTHONUNBUFFERED=1 python3 simple_bot.py

# 后台运行
PYTHONUNBUFFERED=1 nohup python3 simple_bot.py > /dev/null 2>&1 &

# 停止
pkill -f simple_bot.py
```

## 📖 使用说明

### QQ 命令

| 命令 | 说明 |
|------|------|
| `/reset` | 重置会话，开始新对话 |
| `/help` | 显示帮助信息 |
| `/status` | 查看当前会话状态 |
| `/soul` | 查看专属人格设定 |

### 自然语言功能

直接发送消息即可：

- **写代码**：「帮我写一个 Python 爬虫」
- **调试**：「这段代码报错了，帮我看看」
- **生成图片**：「生成一只可爱的小猫」
- **定时提醒**：「10分钟后提醒我喝水」
- **发送文件**：「把刚才生成的代码发给我」

## 📁 项目结构

```
qq-claude-bot/
├── simple_bot.py        # 主程序
├── claude_wrapper.py    # Claude Code 封装
├── config.example.py    # 配置模板
├── config.py            # 实际配置（不提交）
├── qq_mcp_server.py     # MCP Server
├── session_manager.py   # 会话管理
├── scheduler.py         # 定时任务
├── topic_trigger.py     # 主动聊天
└── workspace/           # 用户数据
    └── user_{qq}/
        ├── SOUL.md      # 人格设定
        ├── MEMORY.md    # 长期记忆
        └── TRIGGERS.md  # 话题触发器
```

## 🔧 MCP 工具

Bot 提供以下 MCP 工具供 Claude 调用：

| 工具 | 说明 |
|------|------|
| `qq_send_file` | 发送文件 |
| `qq_send_image` | 发送图片 |
| `qq_send_message` | 发送消息 |
| `qq_download_image` | 下载网络图片并发送 |
| `qq_schedule_message` | 设置定时消息 |
| `qq_list_scheduled_tasks` | 查看定时任务 |
| `qq_cancel_scheduled_task` | 取消定时任务 |

## 🎨 图片生成

使用智谱 AI CogView 生成图片：

- 默认使用 `cogview-4` 模型（60亿参数，支持中英文文字生成）
- 也支持 `cogview-3-plus`（高质量）和 `cogview-3-flash`（快速）

## ⚙️ 高级配置

### 白名单

在 `config.py` 中设置：

```python
ALLOWED_USERS = [
    "123456789",  # QQ 号
    "987654321",
]

ALLOWED_GROUPS = [
    "123456789",  # 群号
]
```

### 个性化人格

编辑 `workspace/user_{qq}/SOUL.md` 定义专属人格：

```markdown
# 人格设定

- 名字：小助手
- 性格：温柔体贴，偶尔调皮
- 说话风格：简短，使用颜文字
```

### 长期记忆

Bot 会自动记录重要信息到 `workspace/user_{qq}/MEMORY.md`。

## 🔒 安全

- 敏感命令过滤（sudo、rm -rf、apt install 等）
- 用户数据隔离（每个用户独立工作目录）
- 文件操作限制在 workspace 内

## 📝 开发

```bash
# 克隆仓库
git clone https://github.com/your-username/qq-claude-bot.git
cd qq-claude-bot

# 复制配置
cp config.example.py config.py

# 编辑 config.py 填入 Token
```

## 📄 License

MIT License
