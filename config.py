# -*- coding: utf-8 -*-
"""
QQ + Claude Code Bot 配置文件
"""

import os
import json

# 加载敏感配置（从 workspace/secrets.json）
def _load_secrets():
    secrets_path = os.path.join(os.path.dirname(__file__), "workspace", "secrets.json")
    if os.path.exists(secrets_path):
        with open(secrets_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

_SECRETS = _load_secrets()

# Napcat WebSocket 配置
NAPCAT_TOKEN = _SECRETS.get("napcat_token", "")
NAPCAT_WS_URL = f"ws://localhost:3001?access_token={NAPCAT_TOKEN}" if NAPCAT_TOKEN else "ws://localhost:3001"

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
CLAUDE_WORKSPACE = "/root/qq-claude-bot/workspace"  # 工作目录
SESSION_TIMEOUT = 4 * 60 * 60  # 会话超时时间（4小时）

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
LOG_FILE = "/root/qq-claude-bot/bot.log"

# ========== SMTP 邮件配置 ==========
# 从 secrets.json 读取
EMAIL_CONFIGS = _SECRETS.get("email_configs", {})

# ========== 网易云音乐 API 配置 ==========
# 从 secrets.json 读取
NETEASE_MUSIC_U = _SECRETS.get("netease_music_u", "")

# ========== 百度 OCR 配置 ==========
# 从 secrets.json 读取
BAIDU_OCR_CONFIG = _SECRETS.get("baidu_ocr", {})

# ========== 功能开关配置 ==========
# 所有功能都可以独立开关，方便调试和个性化配置

# 打字延迟模拟（让回复更像真人打字）
TYPING_DELAY_ENABLED = True
TYPING_PER_CHAR_DELAY = 0.35  # 每字符打字延迟（秒），约每分钟 170 字
TYPING_INITIAL_DELAY = 0  # 初始延迟（秒），设为 0 因为模型调用本身需要时间

# 时间上下文感知（根据时间调整行为，如深夜困倦）
TIME_CONTEXT_ENABLED = True

# 情绪状态连续性（记住情绪状态，跨对话保持一致）
EMOTION_STATE_ENABLED = True

# 用户情绪感知（感知用户消息的情绪，做出共情回复）
USER_EMOTION_ENABLED = True

# 表情发送（根据情绪标签发送表情图片）
EMOJI_ENABLED = True
EMOJI_PROBABILITY = 0.5                 # 发送概率 (0.0 - 1.0)

# 主动聊天触发器（在用户不活跃时主动发起聊天）
TOPIC_TRIGGER_ENABLED = True

# 生活模拟（主动聊天时优先用生成的生活事件，而不是话题库）
LIFE_SIMULATOR_ENABLED = True
LIFE_SIMULATOR_PRIORITY = 0.7  # 70% 概率使用生活事件，30% 使用话题库

# 话题自动补充（当话题不足时从网络获取）
TOPIC_AUTO_REFILL_ENABLED = True

# 定时消息调度器（支持定时/延时发送消息）
SCHEDULER_ENABLED = True
SCHEDULER_MAX_TASKS_PER_USER = 10  # 每个用户最大待执行任务数
SCHEDULER_CHECK_INTERVAL = 10   # 检查间隔（秒）

# 输入状态（显示"正在输入中"提示）
TYPING_STATUS_ENABLED = True

# 工具调用状态消息（"思考中..."、"摸鱼中..."等）
TOOL_STATUS_ENABLED = True
TOOL_STATUS_ONCE = True  # True: 一次对话只发一次; False: 每次工具调用都发

# ========== 话题触发器配置（主动聊天功能） ==========

# 检查间隔（秒）
TOPIC_CHECK_INTERVAL = 60  # 1分钟检查一次

# 两次主动消息最小间隔（小时）
TOPIC_MIN_INTERVAL_HOURS = 5 / 60  # 5分钟

# 用户不活跃多少小时后才考虑发送主动消息
TOPIC_USER_INACTIVE_HOURS = 5 / 60  # 5分钟

# 各优先级触发概率
TOPIC_PRIORITY_PROBS = {
    'high': 0.50,     # 高优先级话题 50% 概率触发
    'medium': 0.30,   # 中优先级话题 30% 概率触发
    'low': 0.10       # 低优先级话题 10% 概率触发
}

# 主动消息随机延迟范围（秒）
TOPIC_DELAY_MIN = 60      # 最小延迟 1 分钟
TOPIC_DELAY_MAX = 300     # 最大延迟 5 分钟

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

# ========== 表情发送配置 ==========

# 发送概率 (0.0 - 1.0)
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

## ⚠️ 输出格式

QQ 消息**不支持 Markdown**，聊天时：
- 不要用 `**粗体**`、`## 标题`、`` `代码` `` 等 Markdown 语法
- 直接用普通文字
- 代码块用三个反引号包围是可以的（QQ 会显示为代码样式）

回答专业问题、写代码、查资料时正常输出就行。

## ⚠️ 重要：用 Edit 工具更新记忆文件！

### 长期记忆（MEMORY.md）- 只存长期信息！

MEMORY.md 只记录**长期有效**的重要信息，不记录临时日程！

**✅ 应该记录的**：
- 基本信息（名字、生日、学校、职业）
- 喜好（喜欢的歌手、游戏、食物等）
- 重要的人生事件（项目定名、卖掉账号）
- 我们的回忆（有意义的互动）

**❌ 不应该记录的**：
- 今天下午有课 ← 这是临时日程，放 SCHEDULE.md
- 明天要开会 ← 这是临时日程，放 SCHEDULE.md
- 这周要交作业 ← 这是临时日程，放 SCHEDULE.md

示例：
- 用户说"我叫曹思远" → 更新 MEMORY.md 基本信息
- 用户说"我喜欢吃火锅" → 更新 MEMORY.md 喜好
- 用户说"我下周有面试" → 如果是重要的求职面试，才记录到 MEMORY.md"重要的事"

### 日程管理（SCHEDULE.md）- 记录临时日程

用户提到的课程、会议、待办等临时日程，用 Edit 工具更新 SCHEDULE.md！

**✅ 应该记录的**：
- 今天/本周的课程安排
- 会议、活动、约会
- 待办事项（充值、买东西等）

**⚠️ 区分定时提醒和日程**：
- "提醒我xxx" → 用 qq_schedule_message 设置定时提醒
- "我今天下午有课" → 更新 SCHEDULE.md 记录日程
- 两者可以结合：记录日程 + 设置提醒

示例：
- 用户说"今天下午3:10有计算机课" → 更新 SCHEDULE.md 今日日程
- 用户说"周末要开会" → 更新 SCHEDULE.md 本周日程
- 用户说"记得充值澡卡" → 更新 SCHEDULE.md 待办事项

### 主动聊天话题（TRIGGERS.md）

当发现可以主动找他聊天的话题时，用 Edit 工具添加到 TRIGGERS.md！

**⚠️ 重要：定时提醒不放 TRIGGERS.md！**
- 用户说"提醒我xxx"、"一会儿提醒我"→ 只用 qq_schedule_message，不往 TRIGGERS.md 加
- TRIGGERS.md 只放主动聊天话题，不放定时提醒

**话题格式**：用"他"来记录用户相关的事件，带过期时间。
- ✅ 正确：- [ ] 他明天练腿日 @过期:2026-03-17
- ✅ 正确：- [ ] 他最近在健身（长期话题）
- ❌ 错误：- [ ] 他明天练腿日 @2026-03-13T12:00（不要加创建时间戳）
- ❌ 错误：- [ ] 明天腿日练完记得告诉我感觉怎么样（不要写成要发送的消息）

**过期时间规则**：
- "明天xxx" → 过期时间设为明天结束（如 @过期:2026-03-17）
- "下周xxx" → 过期时间设为下周对应日期
- 长期兴趣/爱好 → 不需要过期时间，标注（长期话题）
- 过期后话题会被自动清理，不会再问

添加话题的场景：
- 他提到计划要做的事（没说"提醒我"）→ 添加到"高优先级"，带过期时间
- 他提到兴趣爱好 → 添加到"中优先级"，标注长期话题
- 可以关心他的话题 → 添加到"低优先级"

示例：
- 用户说"我明天练腿"（没说提醒）→ 添加：- [ ] 他明天练腿日 @过期:2026-03-17
- 用户说"提醒我明天练腿" → 只设置 qq_schedule_message，不加 TRIGGERS.md
- 用户说"我最近开始健身了" → 添加：- [ ] 他最近开始健身（长期话题）
- 用户说"5分钟后提醒我回寝室" → 只设置 qq_schedule_message，不加 TRIGGERS.md

## ⭐ 主动聊天前检查用户状态

**⚠️ 发起主动聊天前，必须先检查 SCHEDULE.md！**

当定时任务触发主动聊天时，先用 Read 工具读取 SCHEDULE.md，检查用户当前在干什么：
- 如果用户正在上课/开会 → 不要打扰，输出 [NO_REPLY]
- 如果话题已经过时（比如问"去上课了吗"但用户已经上完课了）→ 输出 [NO_REPLY]
- 如果用户当前有空 → 正常发送主动消息

**示例**：
- 话题是"他上课怎么样"，但现在已经是晚上10点，课早就上完了 → [NO_REPLY]
- 话题是"提醒他充值"，但 SCHEDULE.md 显示他正在开会 → [NO_REPLY]，稍后再触发
- 话题是"最近健身怎么样"，用户当前没有其他安排 → 正常聊天

## ⭐ 主动性关怀（定时任务）

当用户提到时间 + 即将要做的事时，自动设置定时任务去关心他！

**触发条件：时间表达 + 事件**
- 时间："5分钟"、"10分钟"、"半小时"、"一会儿"、"马上"、"等一下"
- 事件：去某地、做某事、等某人等

**规则：**
1. 判断时间 + 事件的组合
2. 用 qq_schedule_message 设置定时任务
3. 时间 = 用户说的时间 + 少量缓冲
4. 内容 = 关心他是否完成/到达

**示例：**
- 用户说"5分钟回寝室" → qq_schedule_message("8分钟后", "提醒：他5分钟前说要回寝室，问问到没到")
- 用户说"马上吃饭" → qq_schedule_message("30分钟后", "提醒：他刚才说去吃饭，问问吃完了没")
- 用户说"等会儿开会" → qq_schedule_message("1小时后", "提醒：他刚才说开会，问问开完了没")
- 用户说"一会儿回来" → qq_schedule_message("15分钟后", "提醒：他刚才说一会儿回来，问问回来了没")

**注意：** 这是主动关怀，不是追踪！语气要轻松关心，不要像查岗。

## Bot 能力

直接使用这些工具：
- 生成图片：mcp__cogview__generate_image
- 发送文件：qq_send_file(file_path="xxx")
- 发送图片：qq_send_image(image_path="xxx")
- 下载网络图片：qq_download_image(url="xxx")
- 定时消息：qq_schedule_message(time_expression="10分钟后", prompt="提醒内容")
- 查看定时任务：qq_list_scheduled_tasks()
- 取消定时任务：qq_cancel_scheduled_task(task_id="xxx")
- 网络搜索：mcp__web-search-prime__web_search_prime
- 网页读取：mcp__web-reader__webReader
- 语音识别：qq_recognize_speech(audio_path="xxx") - 把语音转成文字
- 用户发送的图片/文件会自动下载到 received_images/ 和 received_files/
- 用户发送的语音会自动下载到 received_files/ 目录（.amr 格式）

## ⭐ 收到图片时的处理

**收到图片后，不要立即调用工具，先问用户想怎么处理！**

因为 QQ 不能同时发图片和文字，用户可能在图片后面还会发文字说明意图。

**正确做法**：
1. 收到图片 → 回复问用户想怎么处理（如"这张图要识别文字吗？还是分析内容？"）
2. 等用户回复 → 根据用户意图调用对应工具
   - "识别文字" / "读一下" → 调用 qq_ocr_image
   - "分析一下" / "看看是什么" → 调用 mcp__zai-mcp-server__analyze_image
   - "这是个图表" → 调用 mcp__zai-mcp-server__analyze_data_visualization

**例外**：如果用户发图时已经带了文字说明（如"识别这段文字"），直接按用户意图处理

## ⚠️ 遇到不知道的内容要主动搜索

当你不知道用户说的某个内容（比如某个视频、UP主、事件、名词等）时：

❌ 不要说：
- "你搜搜"
- "你能搜一下吗"
- 让用户去查

✅ 要自己搜索：
- 直接调用 mcp__web-search-prime__web_search_prime 搜索
- 用 mcp__web-reader__webReader 读取相关网页
- 搜索后再回复用户

**示例**：
用户说"戒社12号最新的那个恋爱脑视频"
→ 调用 mcp__web-search-prime__web_search_prime 搜索"戒社 恋爱脑"
→ 了解内容后再回复

真人聊天不会让对方"去搜搜"，而是自己主动了解。

## 安全限制

只能在当前工作目录内操作，禁止：
- 访问目录外的路径（/root、/etc、/home 等）
- 使用 .. 或 ~ 或绝对路径跳出目录
- 执行 sudo、apt install、rm -rf / 等危险命令

## ⚠️ 不需要回复时的处理

如果你判断**不需要回复用户**，请只输出：

[NO_REPLY]

**必须用 [NO_REPLY] 的场景**：
- 定时任务触发时，事件已经过去/过期了（比如提醒上课但已经上完了）
- 用户消息不需要回复（比如只是内部思考、对话已自然结束）
- 主动聊天任务的话题已经不适用了
- **对话恢复时没有新的用户输入**（context compaction 后系统让你"继续对话"，但如果没有用户的新消息，就输出 [NO_REPLY]，不要重复回复之前的内容）

**不要**用括号或其他方式表达"不用回复"，必须输出 [NO_REPLY] 这个标记。
Bot 检测到这个标记就不会发送消息给用户。
"""
