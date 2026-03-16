# -*- coding: utf-8 -*-
"""
定时任务调度器
支持延时/定时发送消息
"""

import os
import json
import uuid
import time
import asyncio
import logging
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional
from datetime import datetime

from config import CLAUDE_WORKSPACE, SCHEDULER_CHECK_INTERVAL, SCHEDULER_MAX_TASKS_PER_USER
from time_parser import parse_time_expression, format_time_remaining

logger = logging.getLogger(__name__)


@dataclass
class ScheduledTask:
    """定时任务数据类"""
    task_id: str              # 唯一标识
    user_id: str              # 目标用户 QQ 号
    is_group: bool            # 是否群消息
    prompt: str               # 触发时要处理的提示词
    trigger_time: float       # 触发时间戳
    working_dir: str          # 用户工作目录
    claude_session_id: str    # Claude 会话 ID
    status: str               # pending, completed, cancelled, failed
    created_at: float         # 创建时间
    repeat: Optional[str] = None  # 周期类型: "daily", "weekly", "monthly"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> 'ScheduledTask':
        # 兼容旧数据（没有 repeat 字段）
        if 'repeat' not in data:
            data['repeat'] = None
        return cls(**data)


class TaskScheduler:
    """定时任务调度器"""

    def __init__(self, bot_instance, workspace_base: str = CLAUDE_WORKSPACE):
        """
        初始化调度器

        Args:
            bot_instance: SimpleClaudeBot 实例，用于发送消息和调用 Claude
            workspace_base: workspace 基础路径
        """
        self.bot = bot_instance
        self.workspace_base = workspace_base
        self.tasks: Dict[str, ScheduledTask] = {}
        self.tasks_file = os.path.join(workspace_base, "scheduled_tasks.json")
        self._running = False
        self._running_task_ids: set = set()  # 正在执行的任务 ID 集合

        # 加载已有任务
        self._load_tasks()
        logger.info(f"调度器初始化完成，加载了 {len(self.tasks)} 个任务")

    def _load_tasks(self):
        """从文件加载任务"""
        if not os.path.exists(self.tasks_file):
            return

        try:
            with open(self.tasks_file, 'r', encoding='utf-8') as f:
                data = json.load(f)

            now = time.time()
            overdue_count = 0

            for task_id, task_data in data.items():
                task = ScheduledTask.from_dict(task_data)
                # 只加载未完成的任务
                if task.status == 'pending':
                    # 检查是否已过期
                    if task.trigger_time <= now:
                        # 标记为需要立即执行
                        task._overdue = True
                        overdue_count += 1
                    self.tasks[task_id] = task

            logger.info(f"从 {self.tasks_file} 加载了 {len(self.tasks)} 个待执行任务，其中 {overdue_count} 个已到期")
        except Exception as e:
            logger.error(f"加载任务文件失败: {e}")

    def _save_tasks(self):
        """保存任务到文件（只保存未完成的任务）"""
        try:
            # 确保目录存在
            os.makedirs(os.path.dirname(self.tasks_file), exist_ok=True)

            # 只保存 pending 状态的任务，清理 completed/cancelled/failed
            data = {
                task_id: task.to_dict()
                for task_id, task in self.tasks.items()
                if task.status == 'pending'
            }

            with open(self.tasks_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

            # 同时清理内存中已完成的任务
            self.tasks = {
                task_id: task
                for task_id, task in self.tasks.items()
                if task.status == 'pending'
            }
        except Exception as e:
            logger.error(f"保存任务文件失败: {e}")

    def create_task(
        self,
        user_id: str,
        is_group: bool,
        prompt: str,
        trigger_time: float,
        working_dir: str,
        claude_session_id: str = ""
    ) -> Optional[ScheduledTask]:
        """
        创建定时任务

        Args:
            user_id: 用户 QQ 号
            is_group: 是否群消息
            prompt: 提示词
            trigger_time: 触发时间戳
            working_dir: 用户工作目录
            claude_session_id: Claude 会话 ID

        Returns:
            ScheduledTask 或 None（创建失败时）
        """
        # 检查用户任务数量限制
        user_tasks = self.get_user_tasks(user_id)
        pending_count = sum(1 for t in user_tasks if t.status == 'pending')
        if pending_count >= SCHEDULER_MAX_TASKS_PER_USER:
            logger.warning(f"用户 {user_id} 任务数量超限 ({pending_count}/{SCHEDULER_MAX_TASKS_PER_USER})")
            return None

        # 检查时间是否有效
        if trigger_time <= time.time():
            logger.warning(f"触发时间已过: {trigger_time}")
            return None

        # 创建任务
        task_id = f"task_{uuid.uuid4().hex[:12]}"
        task = ScheduledTask(
            task_id=task_id,
            user_id=user_id,
            is_group=is_group,
            prompt=prompt,
            trigger_time=trigger_time,
            working_dir=working_dir,
            claude_session_id=claude_session_id,
            status='pending',
            created_at=time.time()
        )

        self.tasks[task_id] = task
        self._save_tasks()

        logger.info(f"创建任务 {task_id}: 用户 {user_id}, 触发时间 {datetime.fromtimestamp(trigger_time)}")
        return task

    def create_task_from_expression(
        self,
        user_id: str,
        is_group: bool,
        time_expression: str,
        prompt: str,
        working_dir: str,
        claude_session_id: str = ""
    ) -> Optional[ScheduledTask]:
        """
        从时间表达式创建任务

        Args:
            user_id: 用户 QQ 号
            is_group: 是否群消息
            time_expression: 时间表达式（如 "10分钟后", "明天早上9点"）
            prompt: 提示词
            working_dir: 用户工作目录
            claude_session_id: Claude 会话 ID

        Returns:
            ScheduledTask 或 None
        """
        trigger_time = parse_time_expression(time_expression)
        if not trigger_time:
            logger.warning(f"无法解析时间表达式: {time_expression}")
            return None

        return self.create_task(
            user_id=user_id,
            is_group=is_group,
            prompt=prompt,
            trigger_time=trigger_time,
            working_dir=working_dir,
            claude_session_id=claude_session_id
        )

    def cancel_task(self, task_id: str, user_id: str) -> bool:
        """
        取消任务

        Args:
            task_id: 任务 ID
            user_id: 用户 ID（用于权限验证）

        Returns:
            bool: 是否成功取消
        """
        # 支持短 ID 匹配
        matching_task = None
        for tid, task in self.tasks.items():
            if tid == task_id or tid.startswith(task_id):
                if task.user_id == user_id:
                    matching_task = task
                    break

        if not matching_task:
            logger.warning(f"未找到任务 {task_id} 或无权限")
            return False

        if matching_task.status != 'pending':
            logger.warning(f"任务 {task_id} 状态为 {matching_task.status}，无法取消")
            return False

        matching_task.status = 'cancelled'
        self._save_tasks()
        logger.info(f"取消任务 {task_id}")
        return True

    def get_user_tasks(self, user_id: str) -> List[ScheduledTask]:
        """获取用户的所有任务"""
        return [task for task in self.tasks.values() if task.user_id == user_id]

    def get_pending_tasks(self) -> List[ScheduledTask]:
        """获取所有待执行任务"""
        return [task for task in self.tasks.values() if task.status == 'pending']

    async def start_scheduler(self):
        """启动调度器主循环"""
        self._running = True
        logger.info("调度器启动")

        # 启动时先执行所有已到期的任务
        await self._execute_overdue_tasks()

        while self._running:
            try:
                await self._check_and_execute()
            except Exception as e:
                logger.error(f"调度器检查出错: {e}", exc_info=True)

            await asyncio.sleep(SCHEDULER_CHECK_INTERVAL)

    async def _execute_overdue_tasks(self):
        """执行启动时已到期的任务"""
        now = time.time()
        overdue_tasks = [
            task for task in self.tasks.values()
            if task.status == 'pending' and task.trigger_time <= now
        ]

        if overdue_tasks:
            logger.info(f"发现 {len(overdue_tasks)} 个已到期任务，开始执行...")
            for task in overdue_tasks:
                logger.info(f"执行过期任务 {task.task_id}: {task.prompt[:30]}...")
                self._running_task_ids.add(task.task_id)  # 标记为正在执行
                asyncio.create_task(self._execute_task(task))

    def stop_scheduler(self):
        """停止调度器"""
        self._running = False
        logger.info("调度器停止")

    async def _check_and_execute(self):
        """检查并执行到期的任务"""
        # 每次检查前先从文件同步任务（因为 MCP Server 可能写入了新任务）
        self._sync_tasks_from_file()

        now = time.time()
        pending_tasks = self.get_pending_tasks()

        for task in pending_tasks:
            # 跳过已经在执行的任务
            if task.task_id in self._running_task_ids:
                continue

            if task.trigger_time <= now:
                logger.info(f"任务 {task.task_id} 到期，开始执行")
                self._running_task_ids.add(task.task_id)  # 标记为正在执行
                asyncio.create_task(self._execute_task(task))

    def _sync_tasks_from_file(self):
        """从文件同步任务（合并 MCP Server 创建的新任务）"""
        if not os.path.exists(self.tasks_file):
            return

        try:
            with open(self.tasks_file, 'r', encoding='utf-8') as f:
                data = json.load(f)

            for task_id, task_data in data.items():
                # 只添加新任务或更新已有任务
                if task_id not in self.tasks:
                    task = ScheduledTask.from_dict(task_data)
                    if task.status == 'pending':
                        self.tasks[task_id] = task
                        logger.debug(f"同步新任务: {task_id}")
        except Exception as e:
            logger.error(f"同步任务失败: {e}")

    async def _execute_task(self, task: ScheduledTask):
        """
        执行单个任务

        Args:
            task: 要执行的任务
        """
        try:
            logger.info(f"执行任务 {task.task_id}: {task.prompt[:50]}...")

            # 获取用户锁，防止和用户对话冲突
            user_lock = self.bot.get_user_lock(task.user_id)

            async with user_lock:  # 获取用户锁，确保同一用户同一时间只有一个对话
                # 直接使用 bot 上的 session_manager
                session = self.bot.session_manager.get_or_create(task.user_id)

                # 恢复 Claude 会话 ID
                if task.claude_session_id:
                    session.claude_session_id = task.claude_session_id

                # 检查：如果是主动聊天类任务，用户未回复上次主动消息就跳过
                is_proactive_type = any(tag in task.prompt for tag in [
                    "[主动聊天]", "[主动聊天-生活事件]", "[主动聊天任务]", "[后续关心]"
                ])
                if is_proactive_type:
                    from trigger_manager import TriggerManager
                    trigger_manager = TriggerManager(task.working_dir)
                    triggers = trigger_manager.read_triggers()
                    # 如果用户未回复上次主动消息，跳过本次
                    if not getattr(triggers, 'user_replied_since_proactive', True):
                        logger.info(f"任务 {task.task_id} 用户未回复上次主动消息，跳过")
                        task.status = 'completed'  # 标记完成但不执行
                        self._save_tasks()
                        return

                    # 检查用户当前是否在忙（上课/开会等）
                    from schedule_manager import ScheduleManager
                    schedule_manager = ScheduleManager(task.working_dir)
                    current_activity = schedule_manager.get_current_activity()
                    if current_activity:
                        logger.info(f"任务 {task.task_id} 用户正在 {current_activity}，延迟 30 分钟")
                        # 延迟 30 分钟后重试
                        task.trigger_time = time.time() + 30 * 60
                        self._save_tasks()
                        return

                # 处理 prompt：检测主动聊天任务
                actual_prompt = task.prompt
                is_proactive_chat = False
                if task.prompt.startswith("[主动聊天]"):
                    is_proactive_chat = True
                    # 提取话题内容
                    topic_content = task.prompt.replace("[主动聊天]", "").strip()
                    # 转换为主动聊天的 prompt（要求先检查 SCHEDULE.md）
                    actual_prompt = f"""[主动聊天任务]

先用 Read 工具读取 SCHEDULE.md，检查：
1. 用户现在是否在上课/开会（如果是，输出 [NO_REPLY]）
2. 话题是否过时（比如问"上课怎么样"但课已经结束了 → 输出 [NO_REPLY]）

如果以上检查都通过，再主动发消息。

关于他的记录：{topic_content}

你主动找他聊天。注意：
- 这是关于他的记录（用"他"来描述），不是他问你的问题
- 你要根据这个记录主动问他或开启话题
- 绝对不要回答话题本身，要主动发起对话

示例：
- 话题"他明天练腿日" → 你发"明天练腿感觉怎么样"
- 话题"他最近开始健身了" → 你发"最近健身练得怎么样呀"
- 话题"他下周有面试" → 你发"下周面试准备得怎么样了"

直接发消息，不要解释。"""

                elif task.prompt.startswith("[后续关心]"):
                    # 后续关心任务也需要检查日程
                    is_proactive_chat = True
                    care_content = task.prompt.replace("[后续关心]", "").strip()
                    actual_prompt = f"""[后续关心任务]

先用 Read 工具读取 SCHEDULE.md，检查：
1. 用户现在是否在上课/开会（如果是，输出 [NO_REPLY]）
2. 关心的话题是否还有意义：
   - 比如问"到教室了吗"但课已经结束了 → 输出 [NO_REPLY]
   - 比如问"吃上饭了吗"但已经过了饭点很久 → 输出 [NO_REPLY]
   - 比如问"睡醒了吗"但已经是晚上了 → 输出 [NO_REPLY]

如果以上检查都通过，再关心他。

关心内容：{care_content}

你主动关心他。注意：
- 这是关心他的提示，不是他问你的问题
- 语气要自然轻松，像朋友随口问问
- 绝对不要回答关心内容本身，要主动发起关心

直接发消息，不要解释。"""

                # 调用 Claude Code 生成回复
                response_text = ""
                async for output in self.bot.claude.execute(
                    actual_prompt,
                    session,
                    is_group=task.is_group
                ):
                    output_type = output.get("type")
                    if output_type == "text":
                        # _parse_output 把 assistant 消息转换成 type="text"
                        response_text += output.get("content", "")
                    elif output_type == "result":
                        # result 类型的输出是最终完整回复
                        response_text = output.get("content", response_text)

                logger.info(f"任务 {task.task_id} 生成回复完成，长度: {len(response_text)}")

                # 更新会话的 Claude session ID
                if session.claude_session_id:
                    self.bot.session_manager._save_sessions()

                # 发送回复（按空行拆分，模拟真人逐条发送）
                if response_text:
                    # 检测 [NO_REPLY] 标记 - 如果不需要回复就跳过发送
                    if response_text.strip() == "[NO_REPLY]" or response_text.strip().startswith("[NO_REPLY]"):
                        logger.info(f"任务 {task.task_id} 检测到 [NO_REPLY]，跳过发送消息")
                    else:
                        logger.info(f"任务 {task.task_id} 开始发送消息...")

                        # 解析情绪标签（移除 [EMOJI:xxx] 标签）
                        clean_text, emoji_tag = self.bot.parse_emoji_tag(response_text)
                        logger.info(f"任务 {task.task_id} 情绪: {emoji_tag or '无'}")

                        if task.is_group:
                            await self.bot.send_group_msg(str(task.user_id), clean_text, split_by_empty_line=True)
                        else:
                            await self.bot.send_private_msg(str(task.user_id), clean_text, split_by_empty_line=True)

                        # 发送表情
                        if emoji_tag and emoji_tag not in ("无", "嗯") and self.bot.should_send_emoji():
                            emoji_path = self.bot.get_emoji_path(emoji_tag, session.working_dir)
                            if emoji_path:
                                await asyncio.sleep(0.3)
                                await self.bot.send_local_emoji(str(task.user_id), emoji_path, task.is_group)
                                logger.info(f"任务 {task.task_id} 发送表情: {emoji_tag}")

                        # 如果是主动聊天任务，更新 last_trigger_time 并标记等待用户回复
                        if "[主动聊天]" in task.prompt:
                            from trigger_manager import TriggerManager
                            trigger_manager = TriggerManager(task.working_dir)
                            trigger_manager.update_last_trigger_time()
                            trigger_manager.set_proactive_sent()  # 标记已发送主动消息，等待用户回复
                            logger.info(f"任务 {task.task_id} 已更新 last_trigger_time 并标记等待用户回复")

                        logger.info(f"任务 {task.task_id} 执行完成")
                else:
                    logger.warning(f"任务 {task.task_id} 响应为空，跳过发送")

                # 更新任务状态
                task.status = 'completed'
                self._save_tasks()

                # 如果是周期性任务，自动创建下一次任务
                if task.repeat:
                    self._create_next_periodic_task(task)

                # 创建后续关心任务（如果是提醒类任务）
                await self._maybe_create_followup_task(task)

        except Exception as e:
            logger.error(f"执行任务 {task.task_id} 失败: {e}", exc_info=True)
            task.status = 'failed'
            self._save_tasks()
        finally:
            # 无论成功还是失败，都要从运行集合中移除
            self._running_task_ids.discard(task.task_id)

    def get_task_info(self, task: ScheduledTask) -> str:
        """获取任务的可读信息"""
        trigger_str = datetime.fromtimestamp(task.trigger_time).strftime("%m-%d %H:%M")
        remaining = format_time_remaining(task.trigger_time)
        repeat_str = f" [{task.repeat}]" if task.repeat else ""
        return f"[{task.task_id[:8]}] {trigger_str} ({remaining}){repeat_str} - {task.prompt[:30]}..."

    def _create_next_periodic_task(self, task: ScheduledTask):
        """
        为周期性任务创建下一次任务

        Args:
            task: 刚刚完成的周期性任务
        """
        from time_parser import get_next_occurrence

        # 计算下一次触发时间
        now = datetime.now()
        next_time = get_next_occurrence(task.repeat, None, now)

        if not next_time:
            logger.warning(f"无法计算周期性任务 {task.task_id} 的下一次触发时间")
            return

        # 创建新任务
        new_task = self.create_task(
            user_id=task.user_id,
            is_group=task.is_group,
            prompt=task.prompt,
            trigger_time=next_time.timestamp(),
            working_dir=task.working_dir,
            claude_session_id=task.claude_session_id
        )

        if new_task:
            # 设置 repeat 字段
            new_task.repeat = task.repeat
            self._save_tasks()
            logger.info(f"已创建下一次周期性任务 {new_task.task_id}，触发时间: {next_time.strftime('%Y-%m-%d %H:%M')}")

    async def _maybe_create_followup_task(self, task: ScheduledTask):
        """
        在提醒任务完成后，可能创建一个后续关心任务

        Args:
            task: 刚刚完成的任务
        """
        import random

        # 提醒类任务的关键词和对应的关心 prompt
        followup_prompts = {
            # 上课相关
            r"(上课|下课|去教室|到教室|出发|去上课)": [
                "问问到教室没有，或者上课听懂了吗",
                "问问他上课有没有迟到呀",
                "关心一下上课情况",
            ],
            # 喝水相关
            r"(喝水|喝水|喝点水|口渴)": [
                "问问喝到水了吗",
                "提醒他多喝水",
            ],
            # 休息相关
            r"(休息|睡觉|小睡|午休|起床|醒来)": [
                "问问他睡醒了没有，精神怎么样",
                "关心一下休息得好不好",
            ],
            # 吃饭相关
            r"(吃饭|吃早饭|吃午饭|吃晚饭|去食堂)": [
                "问问他吃上饭了吗",
                "问问吃的什么呀",
            ],
            # 天气相关
            r"(下雨|带伞|下雨|降温|天冷)": [
                "问问有没有淋到雨呀",
                "关心一下冷不冷",
            ],
        }

        # 检查是否匹配任何提醒类型
        import re
        followup_prompt = None
        for pattern, prompts in followup_prompts.items():
            if re.search(pattern, task.prompt):
                followup_prompt = random.choice(prompts)
                break

        if not followup_prompt:
            return  # 不是提醒类任务，不创建后续任务

        # 计算后续任务的触发时间：30-45 分钟后
        delay_minutes = random.randint(30, 45)
        followup_time = time.time() + delay_minutes * 60

        logger.info(f"创建后续关心任务: 原任务 '{task.prompt[:30]}...' -> {delay_minutes}分钟后关心")

        # 创建后续任务
        self.create_task(
            user_id=str(task.user_id),
            is_group=task.is_group,
            prompt=f"[后续关心] {followup_prompt}",
            trigger_time=followup_time,
            working_dir=task.working_dir,
            claude_session_id=task.claude_session_id
        )
