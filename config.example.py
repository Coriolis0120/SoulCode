# -*- coding: utf-8 -*-
"""
QQ + Claude Code Bot 配置文件模板

使用方法：
1. 复制本文件为 config.py:  cp config.example.py config.py
2. 编辑 config.py，填入你的 NAPCAT_TOKEN
3. 根据需要调整其他配置
"""

# Napcat WebSocket 配置
NAPCAT_WS_URL = "ws://localhost:3001"  # 不需要带 access_token
NAPCAT_TOKEN = "YOUR_NAPCAT_TOKEN_HERE"  # 填入你的 Napcat Token

# QQ 号白名单（小团队使用）
# 留空表示允许所有人，填写 QQ 号列表表示只允许这些用户
ALLOWED_USERS = [
    # "123456789",  # 示例：添加允许的 QQ 号
]

# 允许的群列表（如果要在群里使用）
ALLOWED_GROUPS = [
    # "123456789",  # 示例：添加允许的群号
]

# Claude Code 配置
CLAUDE_CODE_PATH = "claude"  # Claude Code CLI 路径
CLAUDE_WORKSPACE = "./workspace"  # 工作目录（相对路径，可改为绝对路径）
SESSION_TIMEOUT = 4 * 60 * 60  # 会话超时时间（4小时）

# 日志配置
LOG_USER_ID = ""  # 日志写入到哪个用户目录（留空则使用第一个白名单用户）

# 消息配置
MAX_MESSAGE_LENGTH = 3000  # QQ 单条消息最大长度
STREAM_UPDATE_INTERVAL = 1.5  # 流式更新间隔（秒）

# 危险命令过滤
BLOCKED_COMMANDS = [
    # 系统破坏
    "rm -rf /",
    "rm -rf /*",
    "rm -rf ..",
    "rm -rf ~",
    "mkfs",
    "dd if=",
    ":(){:|:&};:",
    "> /dev/sda",
    "> /dev/nvme",
    # 提权
    "sudo",
    "su ",
    "doas",
    "pkexec",
    # 系统修改
    "apt install",
    "apt-get install",
    "apt remove",
    "yum install",
    "yum remove",
    "dnf install",
    "dnf remove",
    "pip install",
    "npm install -g",
    "systemctl",
    "service ",
    # 权限
    "chmod -R 777 /",
    "chmod 777 /",
    "chown -R",
    # 网络
    "iptables",
    "ifconfig",
    "ip addr",
    "ip link",
    # 用户管理
    "useradd",
    "userdel",
    "passwd",
    # 环境变量
    "export PATH=",
    "export HOME=",
    "export LD_PRELOAD",
]

# 日志配置
LOG_LEVEL = "INFO"
LOG_FILE = "./bot.log"

# 调度器配置（定时消息功能）
SCHEDULER_CHECK_INTERVAL = 10   # 检查间隔（秒）
SCHEDULER_MAX_TASKS_PER_USER = 10  # 每个用户最大待执行任务数

# ========== 话题触发器配置（主动聊天功能） ==========

# 是否启用话题触发器
TOPIC_TRIGGER_ENABLED = True

# 检查间隔（秒）
TOPIC_CHECK_INTERVAL = 300  # 5分钟检查一次

# 两次主动消息最小间隔（小时）
TOPIC_MIN_INTERVAL_HOURS = 4

# 用户不活跃多少小时后才考虑发送主动消息
TOPIC_USER_INACTIVE_HOURS = 2

# 各优先级触发概率
TOPIC_PRIORITY_PROBS = {
    'high': 0.30,     # 高优先级话题 30% 概率触发
    'medium': 0.15,   # 中优先级话题 15% 概率触发
    'low': 0.05       # 低优先级话题 5% 概率触发
}

# 主动消息随机延迟范围（秒）
TOPIC_DELAY_MIN = 600     # 最小延迟 10 分钟
TOPIC_DELAY_MAX = 3600    # 最大延迟 1 小时

# 夜间静默时段（不发送主动消息）
TOPIC_QUIET_HOURS_START = 23  # 晚上11点后不发送
TOPIC_QUIET_HOURS_END = 8     # 早上8点前不发送

# 每个优先级最大话题数
MAX_TOPICS_PER_PRIORITY = 20

# 话题过期天数
TOPIC_EXPIRE_DAYS = 7

# 话题去重时间窗口（小时）- 在此时间内，相似话题不会被重复添加
TOPIC_DEDUP_HOURS = 24

# 话题保护时间（小时）- 在此时间内的话题即使是已完成状态也不会被清理
TOPIC_PROTECT_HOURS = 48

# 触发器更新 subagent 超时时间（秒）
TRIGGER_UPDATE_TIMEOUT = 30

# ========== 话题自动补充配置 ==========

# 是否启用话题自动补充（当话题不足时从网络获取）
TOPIC_AUTO_REFILL_ENABLED = True

# 触发补充的阈值（待触发话题少于这个数量时补充）
TOPIC_AUTO_REFILL_THRESHOLD = 2

# 每次补充的话题数量
TOPIC_AUTO_REFILL_COUNT = 5

# 搜索关键词列表（随机选择）
TOPIC_SEARCH_QUERIES = [
    "今日有趣新闻",
    "最近热门话题",
    "有趣的冷知识",
    "科技新闻",
    "生活小技巧",
    "电影推荐",
    "音乐推荐",
    "美食推荐",
]

# 表情发送配置
EMOJI_ENABLED = True                    # 是否启用表情功能
EMOJI_PROBABILITY = 0.5                 # 发送概率 (0.0 - 1.0)
EMOJI_DIR_NAME = "emojis"               # 表情目录名（相对于用户 workspace）
EMOJI_TAG_PATTERN = r'\[EMOJI:([^\]]+)\]'  # 情绪标签正则
EMOJI_TAG_PATTERN_IGNORE_CASE = r'\[(?i:EMOJI):([^\]]+)\]'  # 大小写不敏感版本

# 情绪到表情文件映射
# 注意：如果找不到映射，会尝试直接匹配文件名 {情绪}.png
EMOJI_MAPPING = {
    # 正面情绪
    "开心": ["开心.png"],
    "幸福": ["幸福.png"],
    "得意": ["得意.png"],
    "自信": ["自信.png"],
    "安详": ["安详.png"],
    "可爱": ["可爱.png"],
    "喜欢": ["喜欢.png"],
    "心动": ["心动.png"],
    "心情不错": ["心情不错-1.png", "心情不错-2.png"],
    "高兴": ["开心.png"],
    "快乐": ["开心.png"],

    # 活泼/调皮
    "顽皮": ["顽皮-1.png", "顽皮-2.png"],
    "调皮": ["顽皮-1.png", "顽皮-2.png"],
    "俏皮": ["吐舌.png"],
    "吐舌": ["吐舌.png"],
    "扭捏": ["扭捏.png"],
    "wink": ["wink.png"],
    "眨眼": ["wink.png"],

    # 亲密
    "撒娇": ["亲嘴.png"],
    "亲嘴": ["亲嘴.png"],
    "亲亲": ["亲嘴.png"],
    "贴贴": ["贴贴.png"],
    "抱抱": ["贴贴.png"],

    # 平静/思考
    "嗯": ["嗯.png"],
    "安慰": ["安慰.png"],
    "看书": ["看书.png"],
    "虔诚": ["虔诚.png"],
    "盯": ["盯.png"],
    "锁定": ["锁定.png"],

    # 负面情绪
    "沮丧": ["沮丧.png"],
    "哭泣": ["哭泣.png"],
    "伤心": ["伤心.png"],
    "窘迫": ["窘迫.png"],
    "不解": ["不解.png"],
    "听不见": ["听不见.png"],
    "无语": ["听不见.png"],
    "害怕": ["害怕.png"],
    "啧": ["啧.png"],
    "嗡": ["嗡.png"],

    # 同义词
    "难过": ["沮丧.png"],
    "心疼": ["哭泣.png"],
    "疑惑": ["不解.png"],
    "困惑": ["不解.png"],
    "尴尬": ["窘迫.png"],
}

# 全局系统提示（所有用户共享）
# 用于注入规则、能力说明等。人格设定由 SOUL.md 提供
GLOBAL_SYSTEM_PROMPT = """
## 回复末尾的标签

每条回复末尾必须包含 [EMOJI:情绪] 标签：
- [EMOJI:情绪] - 必须加

可用情绪：开心、幸福、得意、自信、可爱、喜欢、心动、顽皮、撒娇、俏皮、心情不错、贴贴、抱抱、安详、嗯、安慰、看书、沮丧、哭泣、伤心、窘迫、不解、无语、害怕

## ⚠️ 重要：用 Edit 工具更新记忆文件！

### 长期记忆（MEMORY.md）

当用户告诉你重要信息时，用 Edit 工具更新 MEMORY.md！

示例：
- 用户说"我叫XXX" → 用 Edit 把"名字：？"改成"名字：XXX"
- 用户说"我喜欢吃火锅" → 用 Edit 在"喜欢的"后面追加"、他喜欢吃火锅"
- 用户说"我下周有面试" → 用 Edit 在"重要的事"部分添加"- 日期：他下周有面试"

MEMORY.md 结构：
## 基本信息（名字、生日、年龄、职业/学校）
## 喜好（喜欢的、不喜欢的）
## 重要的事（日期 + 事件）
## 我们的回忆（日期 + 回忆）

### 主动聊天话题（TRIGGERS.md）

当发现可以主动找他聊天的话题时，用 Edit 工具添加到 TRIGGERS.md！

添加话题的场景：
- 他提到兴趣爱好 → 添加到"高优先级"
- 他正在做某事 → 添加到"中优先级"
- 可以关心他的话题

示例：用户说"我最近开始健身了"
→ 用 Edit 在 TRIGGERS.md 高优先级部分添加：- [ ] 最近健身练得怎么样

## Bot 能力

直接使用这些工具：
- 生成图片：mcp__cogview__generate_image
- 发送文件：qq_send_file(file_path="xxx")
- 发送图片：qq_send_image(image_path="xxx")
- 下载网络图片：qq_download_image(url="xxx")
- 用户发送的图片/文件会自动下载到 received_images/ 和 received_files/

## 安全限制

只能在当前工作目录内操作，禁止：
- 访问目录外的路径（/root、/etc、/home 等）
- 使用 .. 或 ~ 或绝对路径跳出目录
- 执行 sudo、apt install、rm -rf / 等危险命令
"""
