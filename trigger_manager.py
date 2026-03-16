# -*- coding: utf-8 -*-
"""
TRIGGERS.md 文件管理器 - 管理用户的话题触发器
"""

import os
import re
from datetime import datetime, timedelta
from typing import List, Optional
from dataclasses import dataclass, field


@dataclass
class TopicItem:
    """话题项"""
    priority: str  # high, medium, low
    content: str
    done: bool = False
    created_at: datetime = field(default_factory=datetime.now)
    expire_date: Optional[datetime] = None  # 过期日期（可选）


@dataclass
class TriggerData:
    """触发器数据"""
    topics: List[TopicItem] = field(default_factory=list)
    last_trigger_time: Optional[datetime] = None
    min_interval_hours: int = 4
    # 主动聊天回复追踪
    last_proactive_sent_time: Optional[datetime] = None  # 上次发送主动消息的时间
    user_replied_since_proactive: bool = True  # 用户是否在上次主动消息后回复过（默认True允许首次触发）


class TriggerManager:
    """TRIGGERS.md 文件管理器"""

    def __init__(self, working_dir: str):
        self.working_dir = working_dir
        self.triggers_file = os.path.join(working_dir, "TRIGGERS.md")

    def read_triggers(self) -> TriggerData:
        """读取并解析 TRIGGERS.md"""
        if not os.path.exists(self.triggers_file):
            return TriggerData()
        try:
            with open(self.triggers_file, 'r', encoding='utf-8') as f:
                content = f.read()
            return self._parse(content)
        except Exception as e:
            print(f"⚠️ 读取 TRIGGERS.md 失败: {e}")
            return TriggerData()
    def _parse(self, content: str) -> TriggerData:
        """解析 TRIGGERS.md 内容"""
        triggers = TriggerData()
        # 解析话题（按优先级分组)
        # 格式: ### 高优先级（30%概率) 下的 - [ ] 话题内容 @时间戳 或 - [x] 话题内容
        priority_map = {'高': 'high', '中': 'medium', '低': 'low'}
        topic_pattern = r'###\s*([高中低])优先级.*?\n((?:-\s*\[[ x]\].+\n?)+)'
        for match in re.finditer(topic_pattern, content, re.DOTALL):
            priority_cn = match.group(1)
            priority = priority_map.get(priority_cn, 'medium')
            topic_lines = match.group(2)
            for line in topic_lines.strip().split('\n'):
                # 解析格式: - [ ] 话题内容 @过期:YYYY-MM-DD @时间戳
                # 提取过期时间
                expire_match = re.search(r'@过期:(\d{4}-\d{2}-\d{2})', line)
                expire_date = None
                if expire_match:
                    try:
                        expire_date = datetime.strptime(expire_match.group(1), '%Y-%m-%d')
                    except ValueError:
                        pass
                # 提取创建时间戳
                all_timestamps = re.findall(r'@(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?)', line)
                # 移除所有标记得到纯内容
                topic_content = re.sub(r'\s*@\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?', '', line).strip()
                topic_content = re.sub(r'\s*@过期:\d{4}-\d{2}-\d{2}', '', topic_content).strip()
                # 提取状态
                item_match = re.match(r'-\s*\[([ x])\]\s*(.+)$', topic_content)
                if item_match:
                    done = item_match.group(1) == 'x'
                    topic_content = item_match.group(2).strip()
                    # 取最后一个时间戳
                    timestamp_str = all_timestamps[-1] if all_timestamps else None
                    # 解析时间戳
                    if timestamp_str:
                        try:
                            created_at = datetime.fromisoformat(timestamp_str)
                        except ValueError:
                            created_at = datetime.now()
                    else:
                        created_at = datetime.now()
                    if topic_content:
                        triggers.topics.append(TopicItem(
                            priority=priority,
                            content=topic_content,
                            done=done,
                            created_at=created_at,
                            expire_date=expire_date
                        ))
        # 解析元数据
        last_time_match = re.search(r'last_trigger_time:\s*(.+)', content)
        if last_time_match:
            try:
                time_str = last_time_match.group(1).strip()
                if time_str and time_str != "无":
                    triggers.last_trigger_time = datetime.fromisoformat(time_str)
            except Exception:
                pass
        interval_match = re.search(r'min_interval_hours:\s*(\d+)', content)
        if interval_match:
            triggers.min_interval_hours = int(interval_match.group(1))

        # 解析主动聊天回复追踪
        proactive_time_match = re.search(r'last_proactive_sent_time:\s*(.+)', content)
        if proactive_time_match:
            try:
                time_str = proactive_time_match.group(1).strip()
                if time_str and time_str != "无":
                    triggers.last_proactive_sent_time = datetime.fromisoformat(time_str)
            except Exception:
                pass
        replied_match = re.search(r'user_replied_since_proactive:\s*(\w+)', content)
        if replied_match:
            triggers.user_replied_since_proactive = replied_match.group(1).lower() == 'true'

        return triggers
    def add_topic(self, priority: str, content: str, check_recent_hours: int = None) -> bool:
        """
        添加新话题（支持时间窗口去重）
        Args:
            priority: 优先级 (high/medium/low)
            content: 话题内容
            check_recent_hours: 如果指定，则只在时间窗口内检查重复；
                超出时间窗口的，不检查重复（允许复活旧话题)
        Returns:
            bool: 是否成功添加
        """
        triggers = self.read_triggers()
        for topic in triggers.topics:
            # 检查内容相似性
            if topic.content == content or topic.content in content or content in topic.content:
                if check_recent_hours is not None:
                    # 如果指定了 check_recent_hours，只检查时间窗口内的
                    time_diff = datetime.now() - topic.created_at
                    if time_diff < timedelta(hours=check_recent_hours):
                        print(f"⚠️ {check_recent_hours}小时内有相似话题: {content[:30]}...")
                        return False
                else:
                    print(f"⚠️ 话题已存在: {content[:30]}...")
                    return False
        # 添加新话题
        triggers.topics.append(TopicItem(
            priority=priority,
            content=content,
            created_at=datetime.now()
        ))
        self._write_triggers(triggers)
        print(f"✅ 话题已添加: [{priority}] {content[:30]}...")
        return True
    def mark_topic_done(self, content: str) -> bool:
        """标记话题为已完成"""
        triggers = self.read_triggers()
        for topic in triggers.topics:
            if topic.content == content:
                topic.done = True
                self._write_triggers(triggers)
                return True
        return False
    def remove_topic(self, content: str) -> bool:
        """删除话题"""
        triggers = self.read_triggers()
        original_count = len(triggers.topics)
        triggers.topics = [t for t in triggers.topics if t.content != content]
        if len(triggers.topics) < original_count:
            self._write_triggers(triggers)
            return True
        return False
    def update_last_trigger_time(self):
        """更新上次触发时间"""
        triggers = self.read_triggers()
        triggers.last_trigger_time = datetime.now()
        self._write_triggers(triggers)

    def set_proactive_sent(self):
        """记录发送了主动消息"""
        triggers = self.read_triggers()
        triggers.last_proactive_sent_time = datetime.now()
        triggers.user_replied_since_proactive = False  # 等待用户回复
        self._write_triggers(triggers)
        print(f"📝 已记录主动消息发送，等待用户回复")

    def set_user_replied(self):
        """记录用户回复了（在主动消息之后）"""
        triggers = self.read_triggers()
        if not triggers.user_replied_since_proactive:
            triggers.user_replied_since_proactive = True
            self._write_triggers(triggers)
            print(f"📝 已记录用户回复")

    def get_pending_topics(self) -> List[TopicItem]:
        """获取未完成的话题"""
        triggers = self.read_triggers()
        return [t for t in triggers.topics if not t.done]
    def cleanup_old_topics(self, max_days: int = 7, protect_recent_hours: int = 24):
        """
        清理过期话题
        Args:
            max_days: 最大保留天数
            protect_recent_hours: 保护最近 N 小时的话题（即使是已完成状态也不清理）
        """
        triggers = self.read_triggers()
        cutoff = datetime.now() - timedelta(days=max_days)
        recent_cutoff = datetime.now() - timedelta(hours=protect_recent_hours)
        today = datetime.now().date()
        original_count = len(triggers.topics)
        new_topics = []
        for t in triggers.topics:
            is_recent = t.created_at > recent_cutoff
            is_expired_by_time = t.created_at <= cutoff
            # 检查是否过了过期日期
            is_past_expire_date = False
            if t.expire_date:
                is_past_expire_date = t.expire_date.date() < today
            # 保留条件：最近创建的 且 未过过期日期 且 (未完成或未过期)
            if is_recent and not is_past_expire_date and (not t.done or not is_expired_by_time):
                new_topics.append(t)
        triggers.topics = new_topics
        if len(triggers.topics) < original_count:
            self._write_triggers(triggers)
            print(f"🧹 清理了 {original_count - len(triggers.topics)} 个过期话题")
    def has_recent_topic(self, content: str, hours: int) -> bool:
        """
        检查最近 N 小时内是否有相似话题（用于去重判断）
        Args:
            content: 话题内容
            hours: 时间窗口（小时）
        Returns:
            bool: 是否存在相似话题
        """
        triggers = self.read_triggers()
        cutoff = datetime.now() - timedelta(hours=hours)
        for topic in triggers.topics:
            # 检查内容相似性
            if topic.content == content or topic.content in content or content in topic.content:
                # 检查是否在时间窗口内
                if topic.created_at > cutoff:
                    return True
        return False
    def get_all_topics_content(self) -> str:
        """
        获取所有话题的格式化字符串，供 subagent 检查重复
        Returns:
            str: 格式化的话题列表，包含时间戳
        """
        triggers = self.read_triggers()
        if not triggers.topics:
            return "暂无话题"
        lines = []
        for t in triggers.topics:
            status = "[x]" if t.done else "[ ]"
            time_str = t.created_at.strftime('%m-%d %H:%M')
            lines.append(f"- {status} [{t.priority}] {t.content} ({time_str})")
        return '\n'.join(lines)
    def _write_triggers(self, triggers: TriggerData):
        """写入 TRIGGERS.md"""
        content = self._serialize(triggers)
        # 确保目录存在
        os.makedirs(os.path.dirname(self.triggers_file), exist_ok=True)
        with open(self.triggers_file, 'w', encoding='utf-8') as f:
            f.write(content)
    def _serialize(self, triggers: TriggerData) -> str:
        """序列化为 Markdown 格式"""
        lines = ["# 主动聊天触发器\n"]
        lines.append("这些是从对话中提取的、可能触发主动聊天的话题。\n")
        lines.append("Bot 会在合适时机随机选择话题主动发起聊天。\n")
        # 按优先级分组
        priority_names = {'high': '高', 'medium': '中', 'low': '低'}
        priority_probs = {'high': '30%', 'medium': '15%', 'low': '5%'}
        for priority in ['high', 'medium', 'low']:
            cn_name = priority_names[priority]
            prob = priority_probs[priority]
            lines.append(f"\n### {cn_name}优先级（{prob}概率）\n")
            priority_topics = [t for t in triggers.topics if t.priority == priority]
            if priority_topics:
                for t in priority_topics:
                    status = 'x' if t.done else ' '
                    timestamp = t.created_at.strftime('@%Y-%m-%dT%H:%M:%S')
                    expire_str = f"@过期:{t.expire_date.strftime('%Y-%m-%d')} " if t.expire_date else ""
                    lines.append(f"- [{status}] {t.content} {expire_str}{timestamp}")
            else:
                lines.append("*暂无话题*")
            lines.append("")
        # 元数据
        lines.append("## 元数据\n")
        last_time = triggers.last_trigger_time
        last_time_str = last_time.isoformat() if last_time else "无"
        lines.append(f"- last_trigger_time: {last_time_str}")
        lines.append(f"- min_interval_hours: {triggers.min_interval_hours}")
        # 主动聊天回复追踪
        proactive_time = triggers.last_proactive_sent_time
        proactive_time_str = proactive_time.isoformat() if proactive_time else "无"
        lines.append(f"- last_proactive_sent_time: {proactive_time_str}")
        lines.append(f"- user_replied_since_proactive: {triggers.user_replied_since_proactive}")
        lines.append("")
        return '\n'.join(lines)
# 测试代码
if __name__ == "__main__":
    # 测试 TriggerManager
    import tempfile
    import shutil
    # 创建临时目录
    test_dir = tempfile.mkdtemp()
    print(f"测试目录: {test_dir}")
    try:
        manager = TriggerManager(test_dir)
        # 测试添加话题
        manager.add_topic('high', '他喜欢听孙燕姿的《第一天》')
        manager.add_topic('medium', '他最近在学 Rust')
        manager.add_topic('low', '分享一首歌')
        # 读取并打印
        triggers = manager.read_triggers()
        print(f"\n话题列表 ({len(triggers.topics)} 个):")
        for t in triggers.topics:
            status = "✓" if t.done else "○"
            time_str = t.created_at.strftime('%m-%d %H:%M')
            print(f"  [{t.priority}] {status} {t.content} ({time_str})")
        # 测试标记完成
        manager.mark_topic_done('他喜欢听孙燕姿的《第一天》')
        # 测试更新触发时间
        manager.update_last_trigger_time()
        # 打印文件内容
        print(f"\n文件内容:")
        with open(manager.triggers_file, 'r', encoding='utf-8') as f:
            print(f.read())
    finally:
        # 清理
        shutil.rmtree(test_dir)
        print("\n测试完成，已清理临时目录")
