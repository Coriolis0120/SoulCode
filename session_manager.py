# -*- coding: utf-8 -*-
"""
会话管理器 - 管理用户的 Claude Code 会话
"""

import os
import json
import uuid
import time
import shutil
from typing import Dict, Optional
from dataclasses import dataclass, asdict
from pathlib import Path


@dataclass
class Session:
    """用户会话"""
    user_id: str
    session_id: str
    created_at: float
    last_active: float
    working_dir: str
    message_count: int = 0
    claude_session_id: str = ""  # Claude Code 的真实会话 ID

    def is_expired(self, timeout: int) -> bool:
        """检查会话是否过期"""
        return time.time() - self.last_active > timeout

    def touch(self):
        """更新最后活跃时间"""
        self.last_active = time.time()
        self.message_count += 1


class SessionManager:
    """会话管理器"""

    # 默认 SOUL.md 内容
    DEFAULT_SOUL = """# 人格设定 (SOUL.md)

此文件定义 AI 的人格和说话风格。你可以根据喜好修改这个文件！

---

## 基本信息

- 名字：？
- 身份：？

## 性格特点

- ？

## 说话风格

- ？
- 回复末尾带有 [EMOJI:情绪] 标签

## 消息格式

聊天时，把想说的话分成多条消息，每条之间用空行隔开。

比如：
```
在呀

怎么了呀
```

不要把所有话挤成一大段。每条消息短一点，像打字发出去的感觉。

回答问题、写代码、查资料的时候正常输出就行，不用拆。

---

**注意**：上面的信息还是默认模板，很多地方填的是"？"。
如果用户还没有设置过人格，在合适的时机问问ta希望你这个 AI 是什么样的：
- 叫什么名字？
- 什么性格？
- 怎么说话？
问完后用 Edit 工具更新这个文件。
"""

    # 默认 MEMORY.md 内容
    DEFAULT_MEMORY = """# 长期记忆 (MEMORY.md)

此文件记录关于用户的重要信息，AI 会在对话中记住这些内容。

---

## 基本信息

- 名字：？
- 生日：？
- 年龄：？
- 职业/学校：？

## 喜好

### 喜欢的
- ？

### 不喜欢的
- ？

## 重要的事

- ？

## 我们的回忆

- ？
"""

    # 默认 TRIGGERS.md 内容
    DEFAULT_TRIGGERS = """# 话题触发器 (TRIGGERS.md)

此文件存储 AI 可以主动发起聊天的话题。

---

## 使用说明

- `- [ ]` 表示待触发的话题
- `- [x]` 表示已完成的话题

---

### 高优先级（30%概率）

（暂无话题）

### 中优先级（15%概率）

- [ ] 最近怎么样呀

### 低优先级（5%概率）

- [ ] 今天心情怎么样
"""

    # 默认 SCHEDULE.md 内容
    DEFAULT_SCHEDULE = """# 日程安排

记录用户的课程、会议、待办等日程安排。

## 今日日程
<!-- 由 AI 自动维护，每天清理 -->

## 本周日程
<!-- 重要的本周事项 -->

## 固定日程
<!-- 每周固定的事项 -->

## 待办事项
<!-- 临时待办，完成后删除 -->

## 元数据
- last_updated: null
"""

    # 默认 CONFIG.json 内容
    DEFAULT_CONFIG = {
        "topic_trigger_enabled": True
    }

    def __init__(self, workspace_base: str, session_timeout: int = 4 * 60 * 60):
        """
        初始化会话管理器

        Args:
            workspace_base: 工作空间基础目录
            session_timeout: 会话超时时间（秒）
        """
        self.sessions: Dict[str, Session] = {}
        self.workspace_base = Path(workspace_base)
        self.session_timeout = session_timeout

        # 确保工作空间目录存在
        self.workspace_base.mkdir(parents=True, exist_ok=True)

        # 会话存储文件
        self.sessions_file = self.workspace_base / "sessions.json"
        self._load_sessions()

    def _load_sessions(self):
        """从文件加载会话"""
        if self.sessions_file.exists():
            try:
                with open(self.sessions_file, 'r') as f:
                    data = json.load(f)
                    for user_id, session_data in data.items():
                        self.sessions[user_id] = Session(**session_data)
            except Exception as e:
                print(f"加载会话失败: {e}")

    def _init_user_workspace(self, working_dir: Path):
        """
        初始化用户工作空间的默认文件

        Args:
            working_dir: 用户工作目录
        """
        # 创建必要的子目录
        (working_dir / "emojis").mkdir(exist_ok=True)
        (working_dir / "images").mkdir(exist_ok=True)
        (working_dir / "received_images").mkdir(exist_ok=True)
        (working_dir / "received_files").mkdir(exist_ok=True)

        # 复制公用表情包到用户目录（如果用户 emojis 目录为空）
        user_emojis_dir = working_dir / "emojis"
        shared_emojis_dir = self.workspace_base / "_shared" / "emojis"
        if shared_emojis_dir.exists() and not any(user_emojis_dir.iterdir()):
            for emoji_file in shared_emojis_dir.glob("*"):
                if emoji_file.is_file():
                    shutil.copy2(emoji_file, user_emojis_dir / emoji_file.name)

        # 创建默认的 SOUL.md（如果不存在）
        soul_file = working_dir / "SOUL.md"
        if not soul_file.exists():
            with open(soul_file, 'w', encoding='utf-8') as f:
                f.write(self.DEFAULT_SOUL)

        # 创建默认的 MEMORY.md（如果不存在）
        memory_file = working_dir / "MEMORY.md"
        if not memory_file.exists():
            with open(memory_file, 'w', encoding='utf-8') as f:
                f.write(self.DEFAULT_MEMORY)

        # 创建默认的 TRIGGERS.md（如果不存在）
        triggers_file = working_dir / "TRIGGERS.md"
        if not triggers_file.exists():
            with open(triggers_file, 'w', encoding='utf-8') as f:
                f.write(self.DEFAULT_TRIGGERS)

        # 创建默认的 SCHEDULE.md（如果不存在）
        schedule_file = working_dir / "SCHEDULE.md"
        if not schedule_file.exists():
            with open(schedule_file, 'w', encoding='utf-8') as f:
                f.write(self.DEFAULT_SCHEDULE)

        # 创建默认的 CONFIG.json（如果不存在）
        config_file = working_dir / "CONFIG.json"
        if not config_file.exists():
            with open(config_file, 'w', encoding='utf-8') as f:
                json.dump(self.DEFAULT_CONFIG, f, indent=2)

    def _save_sessions(self):
        """保存会话到文件"""
        try:
            data = {uid: asdict(s) for uid, s in self.sessions.items()}
            with open(self.sessions_file, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print(f"保存会话失败: {e}")

    def get_or_create(self, user_id: str) -> Session:
        """
        获取或创建用户会话

        Args:
            user_id: 用户 QQ 号

        Returns:
            Session: 用户会话
        """
        # 清理过期会话
        self._cleanup_expired()

        if user_id in self.sessions:
            session = self.sessions[user_id]
            if not session.is_expired(self.session_timeout):
                session.touch()
                return session

        # 创建新会话
        session_id = str(uuid.uuid4())
        working_dir = self.workspace_base / f"user_{user_id}"
        working_dir.mkdir(parents=True, exist_ok=True)

        # 初始化用户工作空间的默认文件
        self._init_user_workspace(working_dir)

        session = Session(
            user_id=user_id,
            session_id=session_id,
            created_at=time.time(),
            last_active=time.time(),
            working_dir=str(working_dir)
        )

        self.sessions[user_id] = session
        self._save_sessions()

        return session

    def reset(self, user_id: str) -> Optional[Session]:
        """
        重置用户会话

        Args:
            user_id: 用户 QQ 号

        Returns:
            Session: 新会话
        """
        if user_id in self.sessions:
            del self.sessions[user_id]
            self._save_sessions()

        return self.get_or_create(user_id)

    def _cleanup_expired(self):
        """清理过期会话"""
        expired = [
            uid for uid, session in self.sessions.items()
            if session.is_expired(self.session_timeout)
        ]

        for uid in expired:
            del self.sessions[uid]

        if expired:
            self._save_sessions()

    def get_all_sessions(self) -> Dict[str, Session]:
        """获取所有活跃会话"""
        self._cleanup_expired()
        return self.sessions.copy()
