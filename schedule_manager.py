# -*- coding: utf-8 -*-
"""
SCHEDULE.md 文件管理器 - 管理用户的日程安排
"""

import os
import re
from datetime import datetime, timedelta
from typing import List, Optional
from dataclasses import dataclass, field


@dataclass
class ScheduleItem:
    """日程项"""
    content: str
    date: Optional[str] = None  # 格式: YYYY-MM-DD
    time: Optional[str] = None  # 格式: HH:MM
    done: bool = False
    item_type: str = "todo"  # today, week, fixed, todo


@dataclass
class ScheduleData:
    """日程数据"""
    today_items: List[ScheduleItem] = field(default_factory=list)
    week_items: List[ScheduleItem] = field(default_factory=list)
    fixed_items: List[ScheduleItem] = field(default_factory=list)
    todo_items: List[ScheduleItem] = field(default_factory=list)
    last_updated: Optional[datetime] = None


class ScheduleManager:
    """SCHEDULE.md 文件管理器"""

    def __init__(self, working_dir: str):
        self.working_dir = working_dir
        self.schedule_file = os.path.join(working_dir, "SCHEDULE.md")

    def read_schedule(self) -> ScheduleData:
        """读取并解析 SCHEDULE.md"""
        if not os.path.exists(self.schedule_file):
            return ScheduleData()
        try:
            with open(self.schedule_file, 'r', encoding='utf-8') as f:
                content = f.read()
            return self._parse(content)
        except Exception as e:
            print(f"⚠️ 读取 SCHEDULE.md 失败: {e}")
            return ScheduleData()

    def _parse(self, content: str) -> ScheduleData:
        """解析 SCHEDULE.md 内容"""
        schedule = ScheduleData()
        today = datetime.now().date()

        # 解析各部分 - 只匹配到下一个 ## 之前
        section_pattern = r'##\s*(今日日程|本周日程|固定日程|待办事项)\s*\n(.*?)(?=\n##\s|\Z)'

        for match in re.finditer(section_pattern, content, re.DOTALL):
            section_name = match.group(1)
            section_content = match.group(2).strip()

            # 跳过注释部分
            if section_content.startswith('<!--'):
                continue

            item_type = {
                '今日日程': 'today',
                '本周日程': 'week',
                '固定日程': 'fixed',
                '待办事项': 'todo'
            }.get(section_name, 'todo')

            # 解析列表项
            for line in section_content.split('\n'):
                line = line.strip()
                if not line or not line.startswith(('- ', '* ')):
                    continue

                # 跳过元数据行（如 last_updated:）
                if line.startswith('- last_updated:') or line.startswith('* last_updated:'):
                    continue

                # 移除列表标记
                line = re.sub(r'^[-\*]\s*', '', line).strip()

                # 检查是否已完成
                done = line.startswith('[x]') or line.startswith('[X]')
                if done:
                    line = line[3:].strip()
                elif line.startswith('[ ]'):
                    line = line[3:].strip()

                if line:
                    # 尝试解析时间，并从 content 中移除时间前缀
                    time_match = re.match(r'^(\d{1,2}:\d{2})\s+', line)
                    time_str = None
                    if time_match:
                        time_str = time_match.group(1)
                        line = line[len(time_match.group(0)):].strip()

                    item = ScheduleItem(
                        content=line,
                        time=time_str,
                        done=done,
                        item_type=item_type
                    )

                    if item_type == 'today':
                        schedule.today_items.append(item)
                    elif item_type == 'week':
                        schedule.week_items.append(item)
                    elif item_type == 'fixed':
                        schedule.fixed_items.append(item)
                    elif item_type == 'todo':
                        schedule.todo_items.append(item)

        # 解析元数据
        updated_match = re.search(r'last_updated:\s*(.+)', content)
        if updated_match:
            try:
                time_str = updated_match.group(1).strip()
                if time_str:
                    schedule.last_updated = datetime.fromisoformat(time_str)
            except Exception:
                pass

        return schedule

    def add_today_item(self, content: str, time_str: str = None) -> bool:
        """添加今日日程"""
        schedule = self.read_schedule()

        # 检查是否已存在
        for item in schedule.today_items:
            if content in item.content or item.content in content:
                print(f"⚠️ 今日日程已存在: {content[:30]}...")
                return False

        item = ScheduleItem(
            content=content,
            time=time_str,
            item_type='today'
        )
        schedule.today_items.append(item)
        schedule.last_updated = datetime.now()
        self._write_schedule(schedule)
        print(f"✅ 已添加今日日程: {content[:30]}...")
        return True

    def add_todo_item(self, content: str) -> bool:
        """添加待办事项"""
        schedule = self.read_schedule()

        # 检查是否已存在
        for item in schedule.todo_items:
            if content in item.content or item.content in content:
                print(f"⚠️ 待办事项已存在: {content[:30]}...")
                return False

        item = ScheduleItem(
            content=content,
            item_type='todo'
        )
        schedule.todo_items.append(item)
        schedule.last_updated = datetime.now()
        self._write_schedule(schedule)
        print(f"✅ 已添加待办事项: {content[:30]}...")
        return True

    def mark_todo_done(self, content: str) -> bool:
        """标记待办事项为已完成"""
        schedule = self.read_schedule()
        for item in schedule.todo_items:
            if content in item.content or item.content in content:
                item.done = True
                schedule.last_updated = datetime.now()
                self._write_schedule(schedule)
                return True
        return False

    def remove_todo(self, content: str) -> bool:
        """删除待办事项"""
        schedule = self.read_schedule()
        original_count = len(schedule.todo_items)
        schedule.todo_items = [t for t in schedule.todo_items
                               if content not in t.content and t.content not in content]
        if len(schedule.todo_items) < original_count:
            schedule.last_updated = datetime.now()
            self._write_schedule(schedule)
            return True
        return False

    def get_current_activity(self) -> Optional[str]:
        """
        获取用户当前正在做的事
        根据当前时间判断用户可能在上课/开会等
        """
        schedule = self.read_schedule()
        now = datetime.now()
        current_time = now.strftime('%H:%M')

        # 检查今日日程
        for item in schedule.today_items:
            if item.done:
                continue
            if item.time:
                # 简单判断：如果日程有时间，检查是否正在进行
                # 假设课程/会议持续 1-2 小时
                try:
                    item_hour, item_min = map(int, item.time.split(':'))
                    current_hour, current_min = map(int, current_time.split(':'))

                    item_minutes = item_hour * 60 + item_min
                    current_minutes = current_hour * 60 + current_min

                    # 如果当前时间在日程开始后 2 小时内，认为正在进行
                    if 0 <= current_minutes - item_minutes <= 120:
                        return item.content
                except Exception:
                    pass

        return None

    def cleanup_today_items(self):
        """清理今日日程（每天结束时调用）"""
        schedule = self.read_schedule()
        # 清空今日日程
        schedule.today_items = []
        schedule.last_updated = datetime.now()
        self._write_schedule(schedule)
        print("🧹 已清理今日日程")

    def _write_schedule(self, schedule: ScheduleData):
        """写入 SCHEDULE.md"""
        content = self._serialize(schedule)
        os.makedirs(os.path.dirname(self.schedule_file), exist_ok=True)
        with open(self.schedule_file, 'w', encoding='utf-8') as f:
            f.write(content)

    def _serialize(self, schedule: ScheduleData) -> str:
        """序列化为 Markdown 格式"""
        today = datetime.now().strftime('%Y-%m-%d')
        weekday_names = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        weekday = weekday_names[datetime.now().weekday()]

        lines = [f"# 日程安排（{today} {weekday}）\n"]
        lines.append("记录用户的课程、会议、待办等日程安排。\n")

        # 今日日程
        lines.append("## 今日日程\n")
        if schedule.today_items:
            for item in schedule.today_items:
                status = 'x' if item.done else ' '
                time_prefix = f"{item.time} " if item.time else ""
                lines.append(f"- [{status}] {time_prefix}{item.content}")
        else:
            lines.append("*暂无日程*")
        lines.append("")

        # 本周日程
        lines.append("## 本周日程\n")
        if schedule.week_items:
            for item in schedule.week_items:
                status = 'x' if item.done else ' '
                lines.append(f"- [{status}] {item.content}")
        else:
            lines.append("*暂无日程*")
        lines.append("")

        # 固定日程
        lines.append("## 固定日程\n")
        if schedule.fixed_items:
            for item in schedule.fixed_items:
                lines.append(f"- {item.content}")
        else:
            lines.append("*暂无固定日程*")
        lines.append("")

        # 待办事项
        lines.append("## 待办事项\n")
        if schedule.todo_items:
            for item in schedule.todo_items:
                status = 'x' if item.done else ' '
                lines.append(f"- [{status}] {item.content}")
        else:
            lines.append("*暂无待办*")
        lines.append("")

        # 元数据
        lines.append("## 元数据\n")
        updated_str = schedule.last_updated.isoformat() if schedule.last_updated else datetime.now().isoformat()
        lines.append(f"- last_updated: {updated_str}")
        lines.append("")

        return '\n'.join(lines)


# 测试代码
if __name__ == "__main__":
    import tempfile
    import shutil

    test_dir = tempfile.mkdtemp()
    print(f"测试目录: {test_dir}")
    try:
        manager = ScheduleManager(test_dir)

        # 测试添加日程
        manager.add_today_item("计算机组织与体系结构", "15:10")
        manager.add_today_item("晚上例会", "22:00")
        manager.add_todo_item("充值澡卡")

        # 读取并打印
        schedule = manager.read_schedule()
        print(f"\n今日日程 ({len(schedule.today_items)} 个):")
        for item in schedule.today_items:
            status = "✓" if item.done else "○"
            time_prefix = f"[{item.time}] " if item.time else ""
            print(f"  {status} {time_prefix}{item.content}")

        print(f"\n待办事项 ({len(schedule.todo_items)} 个):")
        for item in schedule.todo_items:
            status = "✓" if item.done else "○"
            print(f"  {status} {item.content}")

        # 打印文件内容
        print(f"\n文件内容:")
        with open(manager.schedule_file, 'r', encoding='utf-8') as f:
            print(f.read())

        # 测试获取当前活动
        current = manager.get_current_activity()
        print(f"当前活动: {current}")

    finally:
        shutil.rmtree(test_dir)
        print("\n测试完成，已清理临时目录")
