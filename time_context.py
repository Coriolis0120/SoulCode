# -*- coding: utf-8 -*-
"""
时间上下文模块

根据当前时间调整 bot 的行为，让 bot 更像真人：
- 不同时间段有不同的状态描述
- 调整延迟参数（深夜反应更慢）
- 影响回复风格
"""

import random
from datetime import datetime
from dataclasses import dataclass
from typing import Optional, Tuple

# 导入配置
try:
    import config
    TIME_CONTEXT_ENABLED = getattr(config, 'TIME_CONTEXT_ENABLED', True)
except ImportError:
    config = None
    TIME_CONTEXT_ENABLED = True


def is_time_context_enabled() -> bool:
    """检查时间上下文功能是否启用（全局默认）"""
    global TIME_CONTEXT_ENABLED
    if config is not None:
        TIME_CONTEXT_ENABLED = getattr(config, 'TIME_CONTEXT_ENABLED', True)
    return TIME_CONTEXT_ENABLED


def is_user_time_context_enabled(user_id: str = None, user_config_manager=None) -> bool:
    """
    检查用户级别的时间上下文功能是否启用

    Args:
        user_id: 用户 ID（可选）
        user_config_manager: 用户配置管理器（可选）

    Returns:
        是否启用
    """
    if user_id is None or user_config_manager is None:
        return is_time_context_enabled()

    return user_config_manager.get(user_id, "time_context_enabled", True)


@dataclass
class TimeContext:
    """时间上下文信息"""
    # 时间段信息
    period: str           # 时间段名称（如"深夜"、"早上"）
    period_desc: str      # 时间段描述（用于注入系统提示词）

    # 延迟调整因子
    delay_factor: float   # 延迟乘数（1.0 = 正常，>1 = 更慢）

    # 行为调整
    energy_level: float   # 精力水平 (0.0 - 1.0)
    chattiness: float     # 健谈程度 (0.0 - 1.0)

    # 特殊状态
    is_sleepy: bool       # 是否困倦
    should_short_reply: bool  # 是否应该简短回复


class TimeContextAnalyzer:
    """时间上下文分析器"""

    # 时间段定义 (开始小时, 结束小时, TimeContext)
    TIME_PERIODS = [
        # 深夜：0-6点
        (0, 6, TimeContext(
            period="深夜",
            period_desc="现在是深夜了，你有点困，说话会比较简短，反应也有点慢。如果太晚了可能会想睡觉。",
            delay_factor=1.8,
            energy_level=0.3,
            chattiness=0.3,
            is_sleepy=True,
            should_short_reply=True
        )),
        # 早上：6-9点
        (6, 9, TimeContext(
            period="早上",
            period_desc="早上好，刚醒不久，还有点迷糊。说话会比较慵懒可爱。",
            delay_factor=1.3,
            energy_level=0.5,
            chattiness=0.6,
            is_sleepy=False,
            should_short_reply=False
        )),
        # 上午：9-12点
        (9, 12, TimeContext(
            period="上午",
            period_desc="上午了，清醒正常的状态。",
            delay_factor=1.0,
            energy_level=0.8,
            chattiness=0.7,
            is_sleepy=False,
            should_short_reply=False
        )),
        # 中午：12-14点
        (12, 14, TimeContext(
            period="中午",
            period_desc="中午了，可能在吃饭或者准备午休。",
            delay_factor=1.2,
            energy_level=0.6,
            chattiness=0.5,
            is_sleepy=False,
            should_short_reply=False
        )),
        # 下午：14-18点
        (14, 18, TimeContext(
            period="下午",
            period_desc="下午了，清醒正常的状态。",
            delay_factor=1.0,
            energy_level=0.8,
            chattiness=0.7,
            is_sleepy=False,
            should_short_reply=False
        )),
        # 傍晚：18-21点
        (18, 21, TimeContext(
            period="傍晚",
            period_desc="傍晚了，可能在吃饭或者放松中。",
            delay_factor=1.1,
            energy_level=0.7,
            chattiness=0.7,
            is_sleepy=False,
            should_short_reply=False
        )),
        # 晚上：21-24点
        (21, 24, TimeContext(
            period="晚上",
            period_desc="晚上了，比较放松和活跃的状态，可以多聊聊天。",
            delay_factor=0.9,
            energy_level=0.9,
            chattiness=0.9,
            is_sleepy=False,
            should_short_reply=False
        )),
    ]

    def __init__(self, timezone_offset: int = 8):
        """
        Args:
            timezone_offset: 时区偏移（默认东八区 +8）
        """
        self.timezone_offset = timezone_offset

    def get_current_hour(self) -> int:
        """获取当前小时（本地时间）"""
        utc_now = datetime.utcnow()
        local_hour = (utc_now.hour + self.timezone_offset) % 24
        return local_hour

    def get_context(self, hour: Optional[int] = None) -> TimeContext:
        """
        获取指定时间（或当前时间）的上下文

        Args:
            hour: 小时数（0-23），None 表示当前时间

        Returns:
            TimeContext
        """
        if hour is None:
            hour = self.get_current_hour()

        for start, end, context in self.TIME_PERIODS:
            if start <= hour < end:
                return context

        # 默认返回正常状态
        return TimeContext(
            period="未知",
            period_desc="",
            delay_factor=1.0,
            energy_level=0.7,
            chattiness=0.7,
            is_sleepy=False,
            should_short_reply=False
        )

    def get_system_prompt_addition(self, hour: Optional[int] = None) -> str:
        """
        获取要注入系统提示词的时间上下文

        Args:
            hour: 小时数，None 表示当前时间

        Returns:
            要追加到系统提示词的文本
        """
        # 检查功能是否启用
        if not TIME_CONTEXT_ENABLED:
            return ""

        context = self.get_context(hour)

        if not context.period_desc:
            return ""

        return f"\n\n## 当前时间状态\n\n{context.period_desc}"

    def adjust_delay(self, base_delay: float, hour: Optional[int] = None) -> float:
        """
        调整延迟时间

        Args:
            base_delay: 基础延迟
            hour: 小时数

        Returns:
            调整后的延迟
        """
        # 如果功能未启用，返回原始延迟
        if not is_time_context_enabled():
            return base_delay

        context = self.get_context(hour)

        # 应用延迟因子
        adjusted = base_delay * context.delay_factor

        # 添加随机波动（困倦时波动更大）
        if context.is_sleepy:
            fluctuation = random.uniform(0.8, 1.5)
        else:
            fluctuation = random.uniform(0.9, 1.2)

        return adjusted * fluctuation

    def should_reply_at_all(self, hour: Optional[int] = None) -> Tuple[bool, Optional[str]]:
        """
        深夜时判断是否应该回复（可能会太困不回）

        Args:
            hour: 小时数

        Returns:
            (是否回复, 不回复时的原因)
        """
        context = self.get_context(hour)

        # 非困倦时间，总是回复
        if not context.is_sleepy:
            return True, None

        # 深夜困倦时，有概率简短回复或不回复
        # 精力水平越低，不回的概率越高
        if random.random() > context.energy_level:
            reasons = [
                "太困了，明天回...",
                "睡着了（",
                "困死了先睡了",
            ]
            return False, random.choice(reasons)

        return True, None


# 模块级单例
_analyzer: Optional[TimeContextAnalyzer] = None


def get_analyzer() -> TimeContextAnalyzer:
    """获取时间上下文分析器单例"""
    global _analyzer
    if _analyzer is None:
        _analyzer = TimeContextAnalyzer()
    return _analyzer


def get_time_context(hour: Optional[int] = None) -> TimeContext:
    """便捷函数：获取时间上下文"""
    return get_analyzer().get_context(hour)


def get_time_prompt_addition(hour: Optional[int] = None) -> str:
    """便捷函数：获取系统提示词追加内容"""
    # 如果功能未启用，返回空字符串
    if not is_time_context_enabled():
        return ""
    return get_analyzer().get_system_prompt_addition(hour)


def adjust_delay(base_delay: float, hour: Optional[int] = None) -> float:
    """便捷函数：调整延迟"""
    return get_analyzer().adjust_delay(base_delay, hour)


# 测试代码
if __name__ == "__main__":
    print("=== 时间上下文测试 ===\n")

    analyzer = TimeContextAnalyzer()

    # 测试每个时间段
    test_hours = [0, 2, 5, 7, 9, 12, 15, 18, 21, 23]

    for hour in test_hours:
        context = analyzer.get_context(hour)
        print(f"{hour:02d}:00 - {context.period}")
        print(f"  描述: {context.period_desc[:30]}...")
        print(f"  延迟因子: {context.delay_factor}x")
        print(f"  精力: {context.energy_level}, 健谈: {context.chattiness}")
        print(f"  困倦: {context.is_sleepy}")
        print()

    # 测试延迟调整
    print("=== 延迟调整测试 ===")
    base = 3.0
    for hour in [3, 10, 22]:
        adjusted = analyzer.adjust_delay(base, hour)
        print(f"{hour}:00 - {base}s -> {adjusted:.2f}s")
