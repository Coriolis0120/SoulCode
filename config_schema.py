# -*- coding: utf-8 -*-
"""
配置项 Schema 定义

集中定义所有用户可配置项的元数据，一处定义，多处使用。
消除 config.py、user_config.py、simple_bot.py 中的重复定义。
"""

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional


@dataclass
class ConfigField:
    """配置项定义"""
    key: str                            # 配置键名 (如 typing_delay_enabled)
    display_name: str                   # 显示名称 (如 打字延迟模拟)
    aliases: List[str]                  # 别名 (如 ["typing", "delay", "打字"])
    global_key: str                     # 对应的全局配置键 (如 TYPING_DELAY_ENABLED)
    type: type                          # 类型 (bool, float, int, str)
    default: Any                        # 默认值
    validate: Optional[Callable[[Any], bool]] = None  # 验证函数


# ============================================================
# 配置项定义（唯一来源）
# ============================================================

CONFIG_SCHEMA: List[ConfigField] = [
    ConfigField(
        key="typing_delay_enabled",
        display_name="打字延迟模拟",
        aliases=["typing", "delay", "打字"],
        global_key="TYPING_DELAY_ENABLED",
        type=bool,
        default=True,
    ),
    ConfigField(
        key="time_context_enabled",
        display_name="时间上下文感知",
        aliases=["time", "时间"],
        global_key="TIME_CONTEXT_ENABLED",
        type=bool,
        default=True,
    ),
    ConfigField(
        key="emotion_state_enabled",
        display_name="情绪状态连续性",
        aliases=["emotion", "情绪"],
        global_key="EMOTION_STATE_ENABLED",
        type=bool,
        default=True,
    ),
    ConfigField(
        key="emoji_enabled",
        display_name="表情发送",
        aliases=["emoji", "表情"],
        global_key="EMOJI_ENABLED",
        type=bool,
        default=True,
    ),
    ConfigField(
        key="emoji_probability",
        display_name="表情发送概率",
        aliases=["表情概率", "emoji_prob", "prob"],
        global_key="EMOJI_PROBABILITY",
        type=float,
        default=0.4,
        validate=lambda x: 0.0 <= x <= 1.0,
    ),
    ConfigField(
        key="topic_trigger_enabled",
        display_name="主动聊天触发器",
        aliases=["topic", "trigger", "主动聊天"],
        global_key="TOPIC_TRIGGER_ENABLED",
        type=bool,
        default=True,
    ),
    ConfigField(
        key="topic_auto_refill_enabled",
        display_name="话题自动补充",
        aliases=["refill", "补充"],
        global_key="TOPIC_AUTO_REFILL_ENABLED",
        type=bool,
        default=True,
    ),
    ConfigField(
        key="scheduler_enabled",
        display_name="定时消息调度器",
        aliases=["scheduler", "定时"],
        global_key="SCHEDULER_ENABLED",
        type=bool,
        default=True,
    ),
    ConfigField(
        key="typing_status_enabled",
        display_name="输入状态显示",
        aliases=["typing_status", "输入状态"],
        global_key="TYPING_STATUS_ENABLED",
        type=bool,
        default=True,
    ),
    ConfigField(
        key="life_simulator_enabled",
        display_name="生活模拟",
        aliases=["life", "生活"],
        global_key="LIFE_SIMULATOR_ENABLED",
        type=bool,
        default=True,
    ),
    ConfigField(
        key="tool_status_enabled",
        display_name="工具状态消息",
        aliases=["tool_status", "工具状态", "状态消息"],
        global_key="TOOL_STATUS_ENABLED",
        type=bool,
        default=True,
    ),
]


# ============================================================
# 自动生成的映射（供其他模块使用）
# ============================================================

def get_alias_map() -> Dict[str, str]:
    """
    别名 -> 配置键名

    用于 /config 命令解析用户输入
    """
    return {alias: f.key for f in CONFIG_SCHEMA for alias in f.aliases}


def get_display_names() -> Dict[str, str]:
    """
    配置键名 -> 显示名称

    用于显示配置状态
    """
    return {f.key: f.display_name for f in CONFIG_SCHEMA}


def get_global_key_map() -> Dict[str, str]:
    """
    用户配置键名 -> 全局配置键名

    用于从 config.py 读取默认值
    """
    return {f.key: f.global_key for f in CONFIG_SCHEMA}


def get_defaults() -> Dict[str, Any]:
    """
    配置键名 -> 默认值
    """
    return {f.key: f.default for f in CONFIG_SCHEMA}


def get_all_keys() -> List[str]:
    """
    所有配置键名列表
    """
    return [f.key for f in CONFIG_SCHEMA]


def get_field(key: str) -> Optional[ConfigField]:
    """
    根据键名获取配置项定义
    """
    for f in CONFIG_SCHEMA:
        if f.key == key:
            return f
    return None


def validate_value(key: str, value: Any) -> tuple[bool, Any]:
    """
    验证配置值

    Returns:
        (is_valid, converted_value)
    """
    field = get_field(key)
    if not field:
        return False, value

    # 类型转换
    try:
        converted = field.type(value)
    except (ValueError, TypeError):
        return False, value

    # 验证
    if field.validate and not field.validate(converted):
        return False, converted

    return True, converted


# ============================================================
# 预生成的映射（直接导入使用）
# ============================================================

ALIAS_MAP = get_alias_map()
DISPLAY_NAMES = get_display_names()
GLOBAL_KEY_MAP = get_global_key_map()
DEFAULTS = get_defaults()
ALL_KEYS = get_all_keys()
