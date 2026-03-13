# -*- coding: utf-8 -*-
"""
情绪状态连续性模块

让 bot 的情绪在对话间保持连续性，更像真人：
- 记住当前情绪状态
- 情绪随时间自然衰减/恢复
- 情绪影响回复风格
- 重要事件可以改变情绪
"""

import json
import os
import random
from datetime import datetime, timedelta
from typing import Optional, List, Dict
from dataclasses import dataclass, field, asdict
from enum import Enum

# 导入配置
try:
    import config
    EMOTION_STATE_ENABLED = getattr(config, 'EMOTION_STATE_ENABLED', True)
    EMOTION_DECAY_RATE = getattr(config, 'EMOTION_DECAY_RATE', 0.3)
    _EMOTION_MIN_INTENSITY = getattr(config, 'EMOTION_MIN_INTENSITY', 0.3)
except ImportError:
    config = None
    EMOTION_STATE_ENABLED = True
    EMOTION_DECAY_RATE = 0.3
    _EMOTION_MIN_INTENSITY = 0.3


def is_emotion_state_enabled() -> bool:
    """检查情绪状态功能是否启用"""
    global EMOTION_STATE_ENABLED
    if config is not None:
        EMOTION_STATE_ENABLED = getattr(config, 'EMOTION_STATE_ENABLED', True)
    return EMOTION_STATE_ENABLED


class MoodCategory(Enum):
    """情绪类别"""
    HAPPY = "happy"        # 开心类：开心、幸福、得意、自信
    LOVING = "loving"      # 亲密类：喜欢、心动、贴贴、抱抱
    PLAYFUL = "playful"    # 俏皮类：可爱、撒娇、顽皮、俏皮
    CALM = "calm"          # 平静类：安详、嗯、安慰、心情不错
    SAD = "sad"            # 负面类：沮丧、哭泣、伤心、窘迫
    CONFUSED = "confused"  # 困惑类：不解、无语、害怕


# 情绪到类别的映射
EMOTION_TO_CATEGORY = {
    # 开心类
    "开心": MoodCategory.HAPPY,
    "幸福": MoodCategory.HAPPY,
    "得意": MoodCategory.HAPPY,
    "自信": MoodCategory.HAPPY,
    "心情不错": MoodCategory.HAPPY,
    # 亲密类
    "喜欢": MoodCategory.LOVING,
    "心动": MoodCategory.LOVING,
    "贴贴": MoodCategory.LOVING,
    "抱抱": MoodCategory.LOVING,
    # 俏皮类
    "可爱": MoodCategory.PLAYFUL,
    "撒娇": MoodCategory.PLAYFUL,
    "顽皮": MoodCategory.PLAYFUL,
    "俏皮": MoodCategory.PLAYFUL,
    # 平静类
    "安详": MoodCategory.CALM,
    "嗯": MoodCategory.CALM,
    "安慰": MoodCategory.CALM,
    "看书": MoodCategory.CALM,
    # 负面类
    "沮丧": MoodCategory.SAD,
    "哭泣": MoodCategory.SAD,
    "伤心": MoodCategory.SAD,
    "窘迫": MoodCategory.SAD,
    # 困惑类
    "不解": MoodCategory.CONFUSED,
    "无语": MoodCategory.CONFUSED,
    "害怕": MoodCategory.CONFUSED,
}

# 类别对应的默认描述
CATEGORY_DESCRIPTIONS = {
    MoodCategory.HAPPY: "心情很好",
    MoodCategory.LOVING: "很想念宝",
    MoodCategory.PLAYFUL: "想撒娇",
    MoodCategory.CALM: "平静温和",
    MoodCategory.SAD: "有点低落",
    MoodCategory.CONFUSED: "有点困惑",
}

# 情绪衰减速度（每小时衰减多少）- 从 config 读取
DECAY_RATE = EMOTION_DECAY_RATE  # 默认每小时衰减 30%

# 默认情绪
DEFAULT_MOOD = "平静"
DEFAULT_INTENSITY = 0.5
MIN_INTENSITY = _EMOTION_MIN_INTENSITY  # 最小情绪强度


@dataclass
class EmotionState:
    """情绪状态"""
    current_mood: str = DEFAULT_MOOD           # 当前心情
    mood_intensity: float = DEFAULT_INTENSITY  # 心情强度 (0-1)
    mood_reason: str = ""                      # 心情原因
    mood_category: str = "calm"                # 心情类别

    last_updated: str = ""                     # 最后更新时间
    recent_emotions: List[str] = field(default_factory=list)  # 最近情绪历史

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "EmotionState":
        return cls(
            current_mood=data.get("current_mood", DEFAULT_MOOD),
            mood_intensity=data.get("mood_intensity", DEFAULT_INTENSITY),
            mood_reason=data.get("mood_reason", ""),
            mood_category=data.get("mood_category", "calm"),
            last_updated=data.get("last_updated", ""),
            recent_emotions=data.get("recent_emotions", []),
        )


class EmotionStateManager:
    """情绪状态管理器"""

    def __init__(self, user_dir: str):
        """
        Args:
            user_dir: 用户工作目录
        """
        self.user_dir = user_dir
        self.state_file = os.path.join(user_dir, "emotion_state.json")
        self.state = self._load_state()

    def _load_state(self) -> EmotionState:
        """加载情绪状态"""
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return EmotionState.from_dict(data)
            except Exception as e:
                print(f"⚠️ 加载情绪状态失败: {e}")
        return EmotionState()

    def _save_state(self):
        """保存情绪状态"""
        try:
            with open(self.state_file, "w", encoding="utf-8") as f:
                json.dump(self.state.to_dict(), f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"⚠️ 保存情绪状态失败: {e}")

    def _apply_decay(self) -> float:
        """
        应用情绪衰减

        Returns:
            衰减后的强度
        """
        if not self.state.last_updated:
            return self.state.mood_intensity

        try:
            last_time = datetime.fromisoformat(self.state.last_updated)
            now = datetime.now()
            hours_passed = (now - last_time).total_seconds() / 3600

            # 情绪随时间衰减
            decay = hours_passed * DECAY_RATE
            new_intensity = max(0.3, self.state.mood_intensity - decay)  # 最低保持 0.3

            return new_intensity
        except:
            return self.state.mood_intensity

    def update_from_emotion(self, emotion: str, reason: str = ""):
        """
        根据情绪标签更新状态

        Args:
            emotion: 情绪标签（如"开心"、"撒娇"）
            reason: 情绪原因
        """
        # 获取情绪类别
        category = EMOTION_TO_CATEGORY.get(emotion, MoodCategory.CALM)

        # 计算新的强度
        # 如果是同一类别，强度增加；否则重置
        old_category = MoodCategory(self.state.mood_category) if self.state.mood_category else None

        if old_category == category:
            # 同类别情绪，强度累加
            new_intensity = min(1.0, self.state.mood_intensity + 0.2)
        else:
            # 不同类别，重置强度
            new_intensity = 0.6 + random.uniform(0, 0.2)

        # 更新最近情绪历史（保留最近 5 个）
        self.state.recent_emotions.append(emotion)
        self.state.recent_emotions = self.state.recent_emotions[-5:]

        # 更新状态
        self.state.current_mood = emotion
        self.state.mood_category = category.value
        self.state.mood_intensity = new_intensity
        self.state.mood_reason = reason
        self.state.last_updated = datetime.now().isoformat()

        self._save_state()
        print(f"💭 情绪状态更新: {emotion} ({category.value}) 强度 {new_intensity:.2f}")

    def get_current_state(self) -> EmotionState:
        """
        获取当前情绪状态（考虑衰减）

        Returns:
            EmotionState
        """
        # 应用衰减
        self.state.mood_intensity = self._apply_decay()
        return self.state

    def get_system_prompt_addition(self) -> str:
        """
        获取要注入系统提示词的情绪状态描述

        Returns:
            情绪状态描述文本
        """
        # 如果功能未启用，返回空字符串
        if not is_emotion_state_enabled():
            return ""

        state = self.get_current_state()

        if state.mood_intensity < 0.35:
            # 情绪已经衰减到接近中性，不需要特别提示
            return ""

        category = MoodCategory(state.mood_category)
        category_desc = CATEGORY_DESCRIPTIONS.get(category, "")

        # 根据强度选择描述词
        if state.mood_intensity >= 0.8:
            level = "非常"
        elif state.mood_intensity >= 0.6:
            level = "挺"
        else:
            level = "有点"

        # 构建提示
        prompts = []

        if category == MoodCategory.HAPPY:
            prompts.append(f"你现在{level}开心，{category_desc}，说话会比较轻快活泼。")
        elif category == MoodCategory.LOVING:
            prompts.append(f"你现在{level}想他，{category_desc}，可能会撒娇或者表达想念。")
        elif category == MoodCategory.PLAYFUL:
            prompts.append(f"你现在{level}想撒娇，{category_desc}，说话会俏皮可爱一点。")
        elif category == MoodCategory.CALM:
            prompts.append(f"你现在比较平静温和，正常状态。")
        elif category == MoodCategory.SAD:
            prompts.append(f"你现在心情{level}低落，说话会比较安静简短。")
        elif category == MoodCategory.CONFUSED:
            prompts.append(f"你现在{level}困惑，可能会多问一些问题。")

        # 如果有原因，附加说明
        if state.mood_reason and state.mood_intensity >= 0.6:
            prompts.append(f"原因：{state.mood_reason}")

        if prompts:
            return f"\n\n## 当前情绪状态\n\n{' '.join(prompts)}"

        return ""

    def get_dominant_emotion(self) -> Optional[str]:
        """
        获取最近最主导的情绪

        Returns:
            出现最多的情绪
        """
        if not self.state.recent_emotions:
            return None

        from collections import Counter
        counter = Counter(self.state.recent_emotions)
        return counter.most_common(1)[0][0]


def get_emotion_manager(user_dir: str) -> EmotionStateManager:
    """创建情绪状态管理器"""
    return EmotionStateManager(user_dir)


# 测试代码
if __name__ == "__main__":
    import tempfile

    # 使用临时目录测试
    with tempfile.TemporaryDirectory() as tmpdir:
        manager = EmotionStateManager(tmpdir)

        print("=== 情绪状态测试 ===\n")

        # 初始状态
        state = manager.get_current_state()
        print(f"初始状态: {state.current_mood}, 强度: {state.mood_intensity:.2f}")

        # 模拟情绪变化
        test_emotions = [
            ("开心", "用户说了一起写代码"),
            ("开心", "用户夸奖了"),
            ("撒娇", "用户说想抱抱"),
            ("安慰", "用户说有点累"),
        ]

        for emotion, reason in test_emotions:
            manager.update_from_emotion(emotion, reason)
            state = manager.get_current_state()
            prompt = manager.get_system_prompt_addition()
            print(f"\n更新后: {state.current_mood} ({state.mood_category}), 强度: {state.mood_intensity:.2f}")
            print(f"最近情绪: {state.recent_emotions}")
            if prompt:
                print(f"提示词: {prompt[:100]}...")

        print("\n主导情绪:", manager.get_dominant_emotion())
