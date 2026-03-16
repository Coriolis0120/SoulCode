"""
回复延迟模块

模拟人类回复消息的自然延迟，让bot更像真人。
人类不会秒回，需要时间思考和打字。

分条延迟设计：
- 初始延迟：第一条消息发送前等待（模拟看到消息+思考）
- 分条延迟： 每条消息之间等待（模拟打字时间）
"""

import random
import re
from dataclasses import dataclass
from typing import Optional, List

# 导入配置
try:
    import config
except ImportError:
    config = None


@dataclass
class DelayConfig:
    """
    延迟配置

    参考数据（人类打字速度）：
    - 英文平均：40 WPM ≈ 每字符 0.3 秒
    - 中文拼音平均：60-90 字/分钟 ≈ 每字 0.67-1 秒
    - 手机打字：约 36 WPM，更慢

    模拟手机发消息的打字延迟，取适中值。
    """
    enabled: bool = True
    # 初始延迟（第一条消息发送前）
    initial_min: float = 1.5      # 最小初始延迟
    initial_max: float = 4.0      # 最大初始延迟
    # 分条延迟（每条消息之间）
    per_message_min: float = 1.0   # 最小分条延迟（秒）
    per_message_max: float = 5.0   # 最大分条延迟（秒）
    per_char_delay: float = 0.12   # 每字符打字延迟（秒）≈ 每分钟 500 字
    # 消息长度影响
    long_message_threshold: int = 50   # 长消息阈值（超过此长度算长消息）
    long_message_extra: float = 0.5    # 长消息额外延迟


def get_delay_config() -> DelayConfig:
    """从 config.py 获取延迟配置（全局默认）"""
    if config is None:
        return DelayConfig()

    # 读取初始延迟配置（如果设为 0 则禁用初始延迟）
    initial_delay = getattr(config, 'TYPING_INITIAL_DELAY', 0)

    return DelayConfig(
        enabled=getattr(config, 'TYPING_DELAY_ENABLED', True),
        initial_min=initial_delay,
        initial_max=initial_delay,
        per_message_min=getattr(config, 'TYPING_MIN_DELAY', 1.0),
        per_message_max=getattr(config, 'TYPING_MAX_DELAY', 5.0),
        per_char_delay=getattr(config, 'TYPING_PER_CHAR_DELAY', 0.12),
    )


def get_user_delay_config(user_id: str, user_config_manager=None) -> DelayConfig:
    """
    获取用户级别的延迟配置

    Args:
        user_id: 用户 ID
        user_config_manager: 用户配置管理器（可选，如果不提供则使用全局配置）

    Returns:
        DelayConfig 实例
    """
    if user_config_manager is None:
        return get_delay_config()

    # 获取用户配置
    enabled = user_config_manager.get(user_id, "typing_delay_enabled", True)

    # 其他参数使用全局默认
    base_config = get_delay_config()

    return DelayConfig(
        enabled=enabled,
        initial_min=base_config.initial_min,
        initial_max=base_config.initial_max,
        per_message_min=base_config.per_message_min,
        per_message_max=base_config.per_message_max,
        per_char_delay=base_config.per_char_delay,
    )


# 默认配置（从 config.py 读取）
DEFAULT_CONFIG = get_delay_config()


def calculate_initial_delay(total_length: int, config: DelayConfig = None) -> float:
    """
    计算初始延迟（第一条消息发送前）

    Args:
        total_length: 所有消息总长度
        config: 延迟配置

    Returns:
        初始延迟（秒）
    """
    if config is None:
        config = DEFAULT_CONFIG

    if not config.enabled:
        return 0.0

    # 基础延迟：随机在范围内
    base_delay = random.uniform(config.initial_min, config.initial_max)

    # 长回复额外延迟
    if total_length > config.long_message_threshold:
        extra = min(config.long_message_extra,
                        (total_length - config.long_message_threshold) * 0.02)
        base_delay += extra

    # 添加随机波动
    final_delay = base_delay * random.uniform(0.9, 1.1)

    return round(final_delay, 2)


def calculate_per_message_delay(message: str, config: DelayConfig = None) -> float:
    """
    计算每条消息之间的延迟

    Args:
        message: 单条消息内容
        config: 延迟配置

    Returns:
        分条延迟（秒）
    """
    if config is None:
        config = DEFAULT_CONFIG

    if not config.enabled:
        return 0.0

    # 根据消息长度计算打字时间
    char_count = len(message)
    typing_delay = char_count * config.per_char_delay

    # 限制在合理范围内
    delay = max(config.per_message_min, min(config.per_message_max, typing_delay))

    # 添加随机波动
    delay *= random.uniform(0.8, 1.2)

    return round(delay, 2)


def get_delay_info(messages: List[str], config: DelayConfig = None) -> dict:
    """
    获取延迟信息（用于日志）

    Args:
        messages: 消息列表
        config: 延迟配置

    Returns:
        包含初始延迟和分条延迟的信息
    """
    if config is None:
        config = DEFAULT_CONFIG

    if not config.enabled:
        return {"initial": 0, "per_message": []}

    total_length = sum(len(m) for m in messages)
    initial = calculate_initial_delay(total_length, config)
    per_message = [calculate_per_message_delay(m, config) for m in messages]

    return {
        "initial": initial,
        "per_message": per_message
    }


# ========== 便捷函数 ==========

def get_initial_delay(total_length: int) -> float:
    """便捷函数：获取初始延迟"""
    return calculate_initial_delay(total_length)


