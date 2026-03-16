# -*- coding: utf-8 -*-
"""
后台话题触发器 - 定期检查并触发主动聊天
"""

import asyncio
import os
import random
import httpx
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, TYPE_CHECKING

from trigger_manager import TriggerManager, TopicItem
from life_simulator import generate_life_event

if TYPE_CHECKING:
    from simple_bot import SimpleClaudeBot
    from scheduler import TaskScheduler

# 导入配置（延迟导入避免循环依赖）
def get_config():
    import config
    return config


class TopicTrigger:
    """兴趣话题触发器"""

    def __init__(self, bot: 'SimpleClaudeBot', workspace_base: str, scheduler: 'TaskScheduler' = None):
        """
        初始化话题触发器

        Args:
            bot: Bot 实例（用于发送消息）
            workspace_base: 工作空间根目录
            scheduler: 任务调度器（用于持久化调度主动消息）
        """
        self.bot = bot
        self.workspace_base = workspace_base
        self.scheduler = scheduler
        self._running = False

        # 追踪正在补充话题的用户（避免并发补充）
        self._refilling_users: set = set()

    def _is_topic_trigger_enabled_for_user(self, user_id: str) -> bool:
        """
        检查用户是否启用了主动聊天功能

        Args:
            user_id: 用户 ID

        Returns:
            是否启用
        """
        # 先检查用户配置
        if hasattr(self.bot, 'user_config_manager'):
            return self.bot.user_config_manager.get(user_id, "topic_trigger_enabled", True)

        # 回退到全局配置
        cfg = get_config()
        return getattr(cfg, 'TOPIC_TRIGGER_ENABLED', True)

    async def start(self):
        """启动检查循环"""
        cfg = get_config()

        # 全局开关：如果全局关闭，整个触发器不启动
        if not getattr(cfg, 'TOPIC_TRIGGER_ENABLED', True):
            print("📭 话题触发器已禁用")
            return

        self._running = True
        check_interval = getattr(cfg, 'TOPIC_CHECK_INTERVAL', 300)

        print(f"🎯 话题触发器已启动，检查间隔: {check_interval}秒")

        while self._running:
            try:
                await asyncio.sleep(check_interval)
                await self._check_all_users()
            except asyncio.CancelledError:
                print("📭 话题触发器已停止")
                break
            except Exception as e:
                print(f"❌ 话题触发器错误: {e}")
                import traceback
                traceback.print_exc()

    def stop(self):
        """停止触发器"""
        self._running = False

    async def _check_all_users(self):
        """检查所有用户的触发条件"""
        workspace_path = Path(self.workspace_base)

        if not workspace_path.exists():
            return

        # 遍历所有用户目录
        for user_dir in workspace_path.glob("user_*"):
            try:
                user_id = user_dir.name.replace("user_", "")
                await self._check_user(user_id, str(user_dir))
            except Exception as e:
                print(f"⚠️ 检查用户 {user_dir.name} 失败: {e}")

    async def _check_user(self, user_id: str, user_dir: str):
        """
        检查某用户是否满足触发条件

        Args:
            user_id: 用户 QQ 号
            user_dir: 用户工作目录
        """
        # 检查用户级别的开关
        if not self._is_topic_trigger_enabled_for_user(user_id):
            return  # 该用户禁用了主动聊天

        cfg = get_config()

        # 检查是否有待发送的任务（检查调度器）
        if self.scheduler:
            user_tasks = self.scheduler.get_user_tasks(user_id)
            pending_proactive = [t for t in user_tasks if t.status == 'pending' and '[主动聊天]' in t.prompt]
            if pending_proactive:
                return  # 已有待发送的主动消息，跳过

        # 读取触发器数据
        trigger_manager = TriggerManager(user_dir)
        triggers = trigger_manager.read_triggers()

        # 检查是否满足触发条件
        if not self._should_trigger(user_id, triggers, user_dir):
            return

        # 决定使用生活事件还是话题库
        use_life_event = False
        life_simulator_enabled = getattr(cfg, 'LIFE_SIMULATOR_ENABLED', True)
        life_simulator_priority = getattr(cfg, 'LIFE_SIMULATOR_PRIORITY', 0.7)

        if life_simulator_enabled and random.random() < life_simulator_priority:
            use_life_event = True
            print(f"🎭 用户 {user_id} 将使用生活事件作为话题")
        else:
            # 检查是否有待触发的话题
            pending_topics = [t for t in triggers.topics if not t.done]

            # 如果话题不足，自动补充
            auto_refill_enabled = getattr(cfg, 'TOPIC_AUTO_REFILL_ENABLED', False)
            refill_threshold = getattr(cfg, 'TOPIC_AUTO_REFILL_THRESHOLD', 2)

            if auto_refill_enabled and len(pending_topics) < refill_threshold:
                print(f"📚 用户 {user_id} 话题不足 ({len(pending_topics)}<{refill_threshold})，开始自动补充...")
                await self._refill_topics(user_id, user_dir, trigger_manager)
                # 重新读取更新后的话题
                triggers = trigger_manager.read_triggers()
                pending_topics = [t for t in triggers.topics if not t.done]

            if not pending_topics:
                # 没有话题，强制使用生活事件
                use_life_event = True
                print(f"🎭 用户 {user_id} 话题库为空，改用生活事件")

        # 随机延迟后发送
        delay_min = getattr(cfg, 'TOPIC_DELAY_MIN', 600)
        delay_max = getattr(cfg, 'TOPIC_DELAY_MAX', 3600)
        delay_minutes = random.randint(delay_min, delay_max) // 60

        if use_life_event:
            print(f"⏰ 将在 {delay_minutes} 分钟后发送主动消息（生活事件）")

            # 使用调度器创建持久化任务
            if self.scheduler:
                # 获取用户会话
                session = self.bot.session_manager.get_or_create(user_id)

                # 创建持久化定时任务
                task = self.scheduler.create_task_from_expression(
                    user_id=user_id,
                    is_group=False,
                    time_expression=f"{delay_minutes}分钟后",
                    prompt=f"[主动聊天-生活事件]",
                    working_dir=user_dir,
                    claude_session_id=session.claude_session_id or ""
                )

                if task:
                    print(f"✅ 已创建持久化任务（生活事件）: {task.task_id[:8]}")
                else:
                    print(f"⚠️ 创建任务失败")
            else:
                # 回退到内存调度（不推荐）
                print(f"⚠️ 调度器未配置，使用内存调度（不持久化）")
                delay_seconds = delay_minutes * 60
                asyncio.create_task(
                    self._delayed_send_life_event(user_id, user_dir, delay_seconds, trigger_manager)
                )
        else:
            # 选择话题
            topic = self._select_topic([t for t in triggers.topics if not t.done])
            if not topic:
                return

            print(f"🎯 用户 {user_id} 触发话题: [{topic.priority}] {topic.content[:30]}...")
            print(f"⏰ 将在 {delay_minutes} 分钟后发送主动消息")

            # 使用调度器创建持久化任务
            if self.scheduler:
                # 获取用户会话
                session = self.bot.session_manager.get_or_create(user_id)

                # 创建持久化定时任务
                task = self.scheduler.create_task_from_expression(
                    user_id=user_id,
                    is_group=False,
                    time_expression=f"{delay_minutes}分钟后",
                    prompt=f"[主动聊天] {topic.content}",
                    working_dir=user_dir,
                    claude_session_id=session.claude_session_id or ""
                )

                if task:
                    print(f"✅ 已创建持久化任务: {task.task_id[:8]}")
                    # 立即标记话题为已完成（任务已持久化，不会再丢失）
                    trigger_manager.mark_topic_done(topic.content)
                else:
                    print(f"⚠️ 创建任务失败")
            else:
                # 回退到内存调度（不推荐）
                print(f"⚠️ 调度器未配置，使用内存调度（不持久化）")
                delay_seconds = delay_minutes * 60
                asyncio.create_task(
                    self._delayed_send(user_id, topic, user_dir, delay_seconds, trigger_manager)
                )

    async def _delayed_send_life_event(
        self,
        user_id: str,
        user_dir: str,
        delay: int,
        trigger_manager: TriggerManager
    ):
        """
        延迟发送生活事件主动消息

        Args:
            user_id: 用户 ID
            user_dir: 用户工作目录
            delay: 延迟秒数
            trigger_manager: 触发器管理器
        """
        try:
            await asyncio.sleep(delay)
            # 使用空话题，_send_proactive_message 会自动使用生活事件
            await self._send_proactive_message(
                user_id, None, user_dir, trigger_manager, use_life_event=True
            )
        except asyncio.CancelledError:
            print(f"🚫 用户 {user_id} 的生活事件主动消息已取消")
        except Exception as e:
            print(f"❌ 发送生活事件主动消息失败: {e}")

    async def _refill_topics(self, user_id: str, user_dir: str, trigger_manager: TriggerManager):
        """
        调用 Claude 搜索话题并补充到 TRIGGERS.md

        Args:
            user_id: 用户 ID
            user_dir: 用户工作目录
            trigger_manager: 触发器管理器
        """
        # 防止并发补充
        if user_id in self._refilling_users:
            print(f"⏳ 用户 {user_id} 正在补充话题，跳过")
            return

        self._refilling_users.add(user_id)

        cfg = get_config()
        refill_count = getattr(cfg, 'TOPIC_AUTO_REFILL_COUNT', 3)

        try:
            print(f"🔍 调用 Claude 搜索话题...")

            # 获取用户会话
            session = self.bot.session_manager.get_or_create(user_id)

            # 构建 prompt，让 Claude 搜索话题并更新 TRIGGERS.md
            # 注意：SOUL.md/MEMORY.md 会在 execute() 中自动注入
            prompt = f"""[话题补充任务]

请帮忙补充 {refill_count} 个有趣的话题到 TRIGGERS.md。

步骤：
1. 用 web_search_prime 搜索最近的热门话题或有趣的事情
2. 结合用户的兴趣（见 MEMORY.md）
3. 挑选 {refill_count} 个合适的、不重复的话题
4. 更新 TRIGGERS.md：
   - 如果文件不存在，用 Write 工具创建，格式如下：
     ```
     # 主动聊天触发器

     ### 高优先级（30%概率）
     - [ ] 话题1

     ### 中优先级（15%概率）
     - [ ] 话题2

     ### 低优先级（5%概率）
     - [ ] 话题3
     ```
   - 如果文件存在，用 Edit 工具添加到对应部分

话题要简洁、自然、适合日常聊天。

完成后简要说明添加了哪些话题。"""

            # 调用 Claude
            from claude_wrapper import ClaudeCodeWrapper
            claude = ClaudeCodeWrapper()

            async for output in claude.execute(prompt, session, is_group=False):
                output_type = output.get('type', '')
                if output_type == 'error':
                    print(f"⚠️ Claude 搜索话题出错，使用备用话题")
                    # 备用：直接添加预设话题
                    self._add_preset_topics(trigger_manager, refill_count)
                    return

            print(f"✅ Claude 已完成话题补充")

        except Exception as e:
            print(f"❌ 补充话题失败: {e}，使用备用话题")
            self._add_preset_topics(trigger_manager, refill_count)
        finally:
            self._refilling_users.discard(user_id)

    def _add_preset_topics(self, trigger_manager: TriggerManager, count: int):
        """添加预设话题（备用方案）"""
        preset_topics = [
            "今天过得怎么样",
            "最近有什么有趣的事",
            "周末有什么安排",
            "最近在忙什么",
            "有什么好吃的推荐",
            "最近学到什么新东西",
            "有什么好电影推荐",
            "最近在听什么歌",
            "有什么好玩的",
            "最近心情怎么样",
        ]

        selected = random.sample(preset_topics, min(count, len(preset_topics)))
        for topic_text in selected:
            priority = random.choices(['high', 'medium', 'low'], weights=[0.2, 0.5, 0.3])[0]
            trigger_manager.add_topic(priority, topic_text)

    def _should_trigger(self, user_id: str, triggers, user_dir: str) -> bool:
        """
        判断是否应该触发

        Args:
            user_id: 用户 ID
            triggers: 触发器数据
            user_dir: 用户工作目录

        Returns:
            bool: 是否应该触发
        """
        cfg = get_config()
        now = datetime.now()

        # 0. 检查是否在等待用户回复（发送主动消息后用户没回复）
        if not getattr(triggers, 'user_replied_since_proactive', True):
            print(f"⏳ 用户 {user_id} 未回复上次主动消息，跳过")
            return False

        # 1. 检查时间间隔（距离上次主动消息）
        min_interval_hours = getattr(cfg, 'TOPIC_MIN_INTERVAL_HOURS', 4)
        if triggers.last_trigger_time:
            elapsed = now - triggers.last_trigger_time
            if elapsed.total_seconds() < min_interval_hours * 3600:
                return False

        # 2. 检查用户是否活跃（用户不活跃时才发送）
        # 读取会话信息，检查最后活跃时间
        session_file = os.path.join(self.workspace_base, "sessions.json")
        if os.path.exists(session_file):
            try:
                import json
                with open(session_file, 'r', encoding='utf-8') as f:
                    sessions = json.load(f)
                user_session = sessions.get(user_id, {})
                last_active = user_session.get('last_active', 0)

                # 用户超过2小时无活跃才考虑触发
                inactive_hours = getattr(cfg, 'TOPIC_USER_INACTIVE_HOURS', 2)
                if last_active and (now.timestamp() - last_active) < inactive_hours * 3600:
                    return False
            except Exception as e:
                print(f"⚠️ 读取会话信息失败: {e}")

        # 3. 检查是否在允许的时间段（夜间不打扰）
        current_hour = now.hour
        quiet_hours_start = getattr(cfg, 'TOPIC_QUIET_HOURS_START', 23)
        quiet_hours_end = getattr(cfg, 'TOPIC_QUIET_HOURS_END', 8)

        if quiet_hours_start <= current_hour or current_hour < quiet_hours_end:
            return False

        return True

    def _select_topic(self, topics: list) -> Optional[TopicItem]:
        """
        按优先级概率随机选择话题

        Args:
            topics: 话题列表

        Returns:
            TopicItem: 选中的话题，或 None
        """
        cfg = get_config()
        priority_probs = getattr(cfg, 'TOPIC_PRIORITY_PROBS', {
            'high': 0.30,
            'medium': 0.15,
            'low': 0.05
        })

        # 按优先级顺序尝试
        for priority in ['high', 'medium', 'low']:
            prob = priority_probs.get(priority, 0.1)
            priority_topics = [t for t in topics if t.priority == priority and not t.done]

            if priority_topics and random.random() < prob:
                return random.choice(priority_topics)

        return None

    async def _delayed_send(
        self,
        user_id: str,
        topic: TopicItem,
        user_dir: str,
        delay: int,
        trigger_manager: TriggerManager
    ):
        """
        延迟发送主动消息

        Args:
            user_id: 用户 ID
            topic: 话题
            user_dir: 用户工作目录
            delay: 延迟秒数
            trigger_manager: 触发器管理器
        """
        try:
            await asyncio.sleep(delay)

            # 再次检查是否仍然满足条件（可能用户已经活跃了）
            # 这里简化处理，直接发送

            await self._send_proactive_message(user_id, topic, user_dir, trigger_manager)

        except asyncio.CancelledError:
            print(f"🚫 用户 {user_id} 的主动消息已取消")
        except Exception as e:
            print(f"❌ 发送主动消息失败: {e}")
            import traceback
            traceback.print_exc()

    async def _send_proactive_message(
        self,
        user_id: str,
        topic: TopicItem,
        user_dir: str,
        trigger_manager: TriggerManager,
        use_life_event: bool = True
    ):
        """
        调用 Claude 生成主动消息并发送

        Args:
            user_id: 用户 ID
            topic: 话题（当 use_life_event=False 时使用）
            user_dir: 用户工作目录
            trigger_manager: 触发器管理器
            use_life_event: 是否使用生活事件（默认 True）
        """
        # 优先使用生活事件
        if use_life_event:
            print(f"🎭 生成生活事件给 {user_id}...")
            life_event = generate_life_event(user_dir)
            print(f"✨ 生活事件: {life_event}")

            prompt = f"""[主动聊天]

你刚才做的事情：{life_event}

根据这件事主动找他聊天，分享你的感受或经历。
语气自然，像女朋友在分享日常。

示例：
- 事件"打了一把星露谷，温室建好了" → "刚才打了把星露谷，终于把温室建好了！"
- 事件"刚洗了个澡" → "刚洗完澡，舒服～"
- 事件"看了一集动漫好感动" → "刚看了一集动漫，好感人..."

直接发消息，不要解释。"""
        else:
            print(f"📤 生成主动消息给 {user_id}: {topic.content[:30]}...")

            prompt = f"""[主动聊天]

关于他的记录：{topic.content}

【你的任务】
把这条关于他的记录，转成一句你要发给他的消息。

【规则】
- 这是关于他的事，不是他在问你问题
- 你要主动问他、关心他、或者开启话题
- 输出就是你要发的消息本身，不要任何解释

【示例】
记录："他明天练腿日" → 输出：明天练腿感觉怎么样呀
记录："他最近开始健身了" → 输出：最近健身练得怎么样
记录："他下周有面试" → 输出：下周面试准备得怎么样了
记录："他喜欢吃火锅" → 输出：突然想吃火锅了要不要一起去

现在根据"{topic.content}"生成消息："""

        try:
            # 获取用户会话
            session = self.bot.session_manager.get_or_create(user_id)

            # 调用 Claude 生成回复
            # 注意：排除 qq_send_* 等发送工具，避免重复发送
            from claude_wrapper import ClaudeCodeWrapper
            claude = ClaudeCodeWrapper()

            # 排除 MCP 发送工具
            excluded_tools = [
                'mcp__qq-bot__qq_send_file',
                'mcp__qq-bot__qq_send_image',
                'mcp__qq-bot__qq_send_message',
                'mcp__qq-bot__qq_download_image',
                'mcp__qq-bot__qq_schedule_message',
            ]

            response_text = ""
            async for output in claude.execute(prompt, session, is_group=False, excluded_tools=excluded_tools):
                output_type = output.get('type', '')
                content = output.get('content', '')

                if output_type == 'text' and content:
                    response_text = content
                elif output_type == 'result' and content:
                    response_text = content
                elif output_type == 'error':
                    print(f"❌ Claude 生成主动消息失败: {content}")
                    return

            if not response_text:
                print("⚠️ Claude 返回空内容，跳过发送")
                return

            # 解析表情标签
            clean_text, emoji_tag = self.bot.parse_emoji_tag(response_text)

            # 清理其他标签（TOPIC、SCHEDULE）
            import re
            clean_text = re.sub(r'\[(?:TOPIC|SCHEDULE):[^\]]+\]', '', clean_text).strip()

            # 发送消息（按空行拆分，模拟真人逐条发送）
            await self.bot.send_private_msg(user_id, clean_text, split_by_empty_line=True)

            # 发送表情（如果有的话，且满足概率）
            if emoji_tag and self.bot.should_send_emoji():
                user_dir = self.bot.session_manager.get_or_create(user_id).working_dir
                emoji_path = self.bot.get_emoji_path(emoji_tag, user_dir)
                if emoji_path:
                    await self.bot.send_local_emoji(user_id, emoji_path, is_group=False)
                    print(f"😊 发送表情: {emoji_tag}")

            # 标记话题为已完成（仅在使用话题库时）
            if not use_life_event and topic:
                trigger_manager.mark_topic_done(topic.content)

            # 更新触发时间
            trigger_manager.update_last_trigger_time()

            # 记录已发送主动消息，等待用户回复
            trigger_manager.set_proactive_sent()

            print(f"✅ 主动消息已发送给 {user_id}")

        except Exception as e:
            print(f"❌ 发送主动消息失败: {e}")
            import traceback
            traceback.print_exc()


# 测试代码
if __name__ == "__main__":
    print("话题触发器模块测试")

    # 模拟测试
    class MockBot:
        def __init__(self):
            self.session_manager = None

        async def send_private_msg(self, user_id, msg):
            print(f"发送给 {user_id}: {msg[:50]}...")

    async def test():
        bot = MockBot()
        trigger = TopicTrigger(bot, "/tmp/test_workspace")

        # 测试选择话题
        from trigger_manager import TopicItem
        topics = [
            TopicItem(priority='high', content='他喜欢听歌'),
            TopicItem(priority='medium', content='他在学 Rust'),
            TopicItem(priority='low', content='分享天气'),
        ]

        selected = trigger._select_topic(topics)
        if selected:
            print(f"选中话题: [{selected.priority}] {selected.content}")
        else:
            print("本次未选中话题")

    asyncio.run(test())
