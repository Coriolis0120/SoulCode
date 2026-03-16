# -*- coding: utf-8 -*-
"""
用户级别配置管理器

每个用户维护自己的 CONFIG.json 文件，存储在 workspace/user_{qq}/ 目录下。
配置优先级：用户配置 > 全局默认
"""

import json
import os
from pathlib import Path
from typing import Any, Optional, Dict
from datetime import datetime
import threading

from config_schema import GLOBAL_KEY_MAP, DISPLAY_NAMES, validate_value


class UserConfigManager:
    """用户配置管理器"""

    # 从 schema 导入映射（不再重复定义）
    CONFIG_KEY_MAPPING = GLOBAL_KEY_MAP
    CONFIG_DISPLAY_NAMES = DISPLAY_NAMES

    def __init__(self, workspace_base: str):
        """
        初始化用户配置管理器

        Args:
            workspace_base: workspace 基础路径，如 /root/qq-claude-bot/workspace
        """
        self.workspace_base = Path(workspace_base)
        self._cache: Dict[str, Dict] = {}  # user_id -> config dict
        self._lock = threading.Lock()

    def _get_config_path(self, user_id: str) -> Path:
        """获取用户配置文件路径"""
        return self.workspace_base / f"user_{user_id}" / "CONFIG.json"

    def _load_config(self, user_id: str) -> Dict:
        """
        加载用户配置（带缓存）

        Args:
            user_id: 用户 ID

        Returns:
            用户配置字典
        """
        with self._lock:
            if user_id in self._cache:
                return self._cache[user_id]

            config_path = self._get_config_path(user_id)
            config = {}

            if config_path.exists():
                try:
                    with open(config_path, 'r', encoding='utf-8') as f:
                        config = json.load(f)
                except (json.JSONDecodeError, IOError):
                    config = {}

            self._cache[user_id] = config
            return config

    def _save_config(self, user_id: str, config: Dict) -> None:
        """
        保存用户配置到文件

        Args:
            user_id: 用户 ID
            config: 配置字典
        """
        config_path = self._get_config_path(user_id)

        # 确保目录存在
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # 添加更新时间
        config["updated_at"] = datetime.now().isoformat()

        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(config, f, ensure_ascii=False, indent=2)

        # 更新缓存
        with self._lock:
            self._cache[user_id] = config

    def get(self, user_id: str, key: str, default: Any = None) -> Any:
        """
        获取用户配置值

        优先级：用户配置 > 全局默认 > 参数默认值

        Args:
            user_id: 用户 ID
            key: 配置键（小写格式）
            default: 默认值

        Returns:
            配置值
        """
        # 先查用户配置
        config = self._load_config(user_id)
        if key in config:
            return config[key]

        # 再查全局默认
        global_key = self.CONFIG_KEY_MAPPING.get(key)
        if global_key:
            import config as bot_config
            return getattr(bot_config, global_key, default)

        return default

    def set(self, user_id: str, key: str, value: Any) -> bool:
        """
        设置用户配置值

        Args:
            user_id: 用户 ID
            key: 配置键（小写格式）
            value: 配置值

        Returns:
            是否设置成功（验证失败返回 False）
        """
        # 验证配置值
        is_valid, converted = validate_value(key, value)
        if not is_valid:
            return False

        config = self._load_config(user_id)
        config[key] = converted
        self._save_config(user_id, config)
        return True

    def reset(self, user_id: str, key: str) -> Any:
        """
        重置用户配置为全局默认

        Args:
            user_id: 用户 ID
            key: 配置键（小写格式）

        Returns:
            重置后的值（全局默认值）
        """
        config = self._load_config(user_id)
        if key in config:
            del config[key]
            self._save_config(user_id, config)

        # 返回全局默认值
        global_key = self.CONFIG_KEY_MAPPING.get(key)
        if global_key:
            import config as bot_config
            return getattr(bot_config, global_key, None)

        return None

    def get_all(self, user_id: str) -> Dict[str, Any]:
        """
        获取用户所有配置（包含默认值）

        Args:
            user_id: 用户 ID

        Returns:
            完整配置字典
        """
        result = {}

        # 先加载全局默认值
        for user_key, global_key in self.CONFIG_KEY_MAPPING.items():
            import config as bot_config
            result[user_key] = getattr(bot_config, global_key, None)

        # 再用用户配置覆盖
        config = self._load_config(user_id)
        result.update(config)

        return result

    def get_status_text(self, user_id: str) -> str:
        """
        获取用户配置状态文本（用于 /config 命令）

        Args:
            user_id: 用户 ID

        Returns:
            格式化的状态文本
        """
        config = self.get_all(user_id)
        lines = ["⚙️ 功能开关状态\n"]

        for key, display_name in self.CONFIG_DISPLAY_NAMES.items():
            value = config.get(key)
            if value is None:
                status = "未设置"
            elif isinstance(value, bool):
                status = "✅ 开启" if value else "❌ 关闭"
            else:
                status = str(value)

            # 检查是否是用户自定义的（非全局默认）
            user_config = self._load_config(user_id)
            is_custom = key in user_config
            marker = " *" if is_custom else ""

            lines.append(f"{display_name}: {status}{marker}")

        lines.append("\n* 标记表示用户自定义设置")
        lines.append("\n💡 发送 /config help 查看详细帮助")

        return "\n".join(lines)

    def invalidate_cache(self, user_id: str = None) -> None:
        """
        使缓存失效

        Args:
            user_id: 用户 ID，如果为 None 则清除所有缓存
        """
        with self._lock:
            if user_id:
                self._cache.pop(user_id, None)
            else:
                self._cache.clear()


# 全局单例
_manager: Optional[UserConfigManager] = None


def get_user_config_manager(workspace_base: str = None) -> UserConfigManager:
    """
    获取用户配置管理器单例

    Args:
        workspace_base: workspace 基础路径（首次调用时需要）

    Returns:
        UserConfigManager 实例
    """
    global _manager
    if _manager is None:
        if workspace_base is None:
            from config import CLAUDE_WORKSPACE
            workspace_base = CLAUDE_WORKSPACE
        _manager = UserConfigManager(workspace_base)
    return _manager


def get_user_config(user_id: str, key: str, default: Any = None) -> Any:
    """
    快捷函数：获取用户配置值

    Args:
        user_id: 用户 ID
        key: 配置键
        default: 默认值

    Returns:
        配置值
    """
    return get_user_config_manager().get(user_id, key, default)


def set_user_config(user_id: str, key: str, value: Any) -> None:
    """
    快捷函数：设置用户配置值

    Args:
        user_id: 用户 ID
        key: 配置键
        value: 配置值
    """
    get_user_config_manager().set(user_id, key, value)
