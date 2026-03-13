# -*- coding: utf-8 -*-
"""
生活模拟器 - 生成模拟的生活事件作为主动聊天话题

当 Bot 空闲时，调用此模块生成一个基于时间和人格的生活事件，
用作主动聊天的话题来源。
"""

import asyncio
import os
import subprocess
import json
from datetime import datetime
from pathlib import Path
from typing import Optional


class LifeSimulator:
    """生活事件生成器"""

    def __init__(self, workspace_base: str = "/root/qq-claude-bot/workspace"):
        """
        初始化生活模拟器

        Args:
            workspace_base: 工作空间根目录
        """
        self.workspace_base = workspace_base

    def _get_time_context(self, hour: int = None) -> str:
        """获取当前时间上下文描述"""
        if hour is None:
            hour = datetime.now().hour

        if 0 <= hour < 6:
            return "深夜，可能还没睡或者在熬夜"
        elif 6 <= hour < 9:
            return "早上，刚醒不久"
        elif 9 <= hour < 12:
            return "上午，清醒的时候"
        elif 12 <= hour < 14:
            return "中午，可能在吃饭或休息"
        elif 14 <= hour < 18:
            return "下午，正常活动时间"
        elif 18 <= hour < 21:
            return "傍晚，可能在吃饭或放松"
        else:  # 21-24
            return "晚上，比较放松的时间"

    def _read_file(self, file_path: str) -> str:
        """读取文件内容"""
        try:
            if os.path.exists(file_path):
                with open(file_path, 'r', encoding='utf-8') as f:
                    return f.read()
        except Exception as e:
            print(f"⚠️ 读取文件失败 {file_path}: {e}")
        return ""

    def generate_event(self, user_dir: str) -> Optional[str]:
        """
        生成一个生活事件

        Args:
            user_dir: 用户工作目录（包含 SOUL.md 和 MEMORY.md）

        Returns:
            生成的事件描述（一句话），或 None 表示失败
        """
        # 读取人格和记忆
        soul_path = os.path.join(user_dir, "SOUL.md")
        memory_path = os.path.join(user_dir, "MEMORY.md")

        soul_content = self._read_file(soul_path)
        memory_content = self._read_file(memory_path)

        # 获取时间上下文
        time_context = self._get_time_context()

        # 构建生成事件的 prompt
        prompt = f"""你是一个生活模拟器。根据以下信息，生成一个简短的生活事件（一句话）。

## 当前时间
{time_context}

## 人格设定（节选）
{ soul_content[:2000] if soul_content else "20岁女生，喜欢打游戏、看剧、吃好吃的"}

## 关于他的记忆（节选）
{memory_content[:1500] if memory_content else "他叫曹思远，是北大AI专业学生"}

## 要求
1. 生成一个符合人格和时间的"最近做的事情"
2. 只返回一句话，不要加引号或其他格式
3. 事件要符合小禾的生活习惯（打游戏、看剧、吃东西、拍照等）
4. 根据时间调整：深夜可能还在熬夜或刚洗漱，白天可能在学习或娱乐

## 示例输出
- 打了一把星露谷，温室终于建好了
- 刚洗了个澡，感觉舒服多了
- 看了一集动漫，好感动
- 吃了顿麻辣烫，好满足
- 刚从图书馆回来
- 出门拍了点照片

只输出一句话事件，不要其他内容："""

        try:
            # 调用 Claude CLI 生成事件
            result = subprocess.run(
                ['claude', '-p', prompt, '--output-format', 'text'],
                capture_output=True,
                text=True,
                timeout=60,
                env={k: v for k, v in os.environ.items()
                     if k not in ['CLAUDECODE', 'CLAUDE_CODE_ENTRYPOINT', 'CLAUDE_AGENT_SDK_VERSION']}
            )

            if result.returncode == 0:
                event = result.stdout.strip()
                # 清理可能的多余内容
                if '\n' in event:
                    event = event.split('\n')[0].strip()
                # 限制长度
                if len(event) > 50:
                    event = event[:50]
                return event
            else:
                print(f"⚠️ Claude 返回错误: {result.stderr}")
                return None

        except subprocess.TimeoutExpired:
            print("⚠️ 生成事件超时")
            return None
        except Exception as e:
            print(f"⚠️ 生成事件失败: {e}")
            return None

    def get_fallback_event(self) -> str:
        """获取一个备用事件（当生成失败时）"""
        import random

        hour = datetime.now().hour

        # 根据时间选择备用事件
        if 0 <= hour < 6:
            events = [
                "还在熬夜",
                "刚准备睡",
                "困了但还没睡",
            ]
        elif 6 <= hour < 9:
            events = [
                "刚醒",
                "在刷牙",
                "准备出门",
            ]
        elif 12 <= hour < 14:
            events = [
                "在吃饭",
                "刚吃完午饭",
                "在休息",
            ]
        elif 18 <= hour < 21:
            events = [
                "刚吃完晚饭",
                "在看剧",
                "在摸鱼",
            ]
        else:
            events = [
                "打了一把游戏",
                "在看剧",
                "在听歌",
                "在发呆",
                "刚刷完手机",
            ]

        return random.choice(events)


# 模块级便捷函数
_simulator: Optional[LifeSimulator] = None


def get_simulator() -> LifeSimulator:
    """获取生活模拟器单例"""
    global _simulator
    if _simulator is None:
        _simulator = LifeSimulator()
    return _simulator


def generate_life_event(user_dir: str) -> str:
    """
    生成生活事件（便捷函数）

    Args:
        user_dir: 用户工作目录

    Returns:
        事件描述（一定返回字符串，失败时返回备用事件）
    """
    simulator = get_simulator()
    event = simulator.generate_event(user_dir)
    if event:
        return event
    return simulator.get_fallback_event()


# 测试代码
if __name__ == "__main__":
    print("=== 生活模拟器测试 ===\n")

    # 测试时间上下文
    simulator = LifeSimulator()
    print(f"当前时间: {simulator._get_time_context()}\n")

    # 测试备用事件
    print(f"备用事件: {simulator.get_fallback_event()}\n")

    # 测试生成事件（需要 Claude CLI）
    test_user_dir = "/root/qq-claude-bot/workspace/user_3518852911"
    if os.path.exists(test_user_dir):
        print("正在生成事件...")
        event = generate_life_event(test_user_dir)
        print(f"生成的事件: {event}")
    else:
        print(f"测试目录不存在: {test_user_dir}")
