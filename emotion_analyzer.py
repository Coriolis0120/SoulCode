# -*- coding: utf-8 -*-
"""
情绪分析器 - 自动分析文本情绪并匹配表情

功能：
1. 分析文本内容，自动检测情绪
2. 支持关键词匹配和表情符号识别
3. 即使没有 [EMOJI:xxx] 标签也能智能推荐表情
"""

import re
from typing import Optional, Tuple, List
from dataclasses import dataclass


@dataclass
class EmotionResult:
    """情绪分析结果"""
    emotion: str           # 情绪名称
    confidence: float      # 置信度 (0.0 - 1.0)
    source: str            # 来源：tag（标签）、keyword（关键词）、emoji（表情符号）


class EmotionAnalyzer:
    """情绪分析器"""

    # 情绪关键词映射（关键词 -> (情绪, 权重)）
    EMOTION_KEYWORDS = {
        # 正面情绪
        "开心": ("开心", 0.8),
        "哈哈": ("开心", 0.9),
        "嘻嘻": ("开心", 0.7),
        "太好了": ("开心", 0.8),
        "好开心": ("开心", 0.9),
        "太棒了": ("开心", 0.8),
        "真好": ("开心", 0.6),
        "不错": ("心情不错", 0.5),

        "幸福": ("幸福", 0.9),
        "好幸福": ("幸福", 0.9),
        "超幸福": ("幸福", 1.0),

        "得意": ("得意", 0.8),
        "嘿嘿": ("得意", 0.7),
        "略略": ("顽皮", 0.6),

        "可爱": ("可爱", 0.7),
        "好可爱": ("可爱", 0.8),
        "太可爱": ("可爱", 0.9),

        "喜欢": ("喜欢", 0.8),
        "好喜欢": ("喜欢", 0.9),
        "爱你": ("喜欢", 0.9),
        "爱死": ("喜欢", 1.0),

        "心动": ("心动", 0.9),
        "心跳": ("心动", 0.7),

        # 亲密/撒娇
        "撒娇": ("撒娇", 0.8),
        "求求": ("撒娇", 0.7),
        "拜托嘛": ("撒娇", 0.8),
        "好不好嘛": ("撒娇", 0.9),
        "好不好": ("撒娇", 0.6),

        "贴贴": ("贴贴", 0.9),
        "抱抱": ("抱抱", 0.9),
        "蹭蹭": ("贴贴", 0.8),
        "亲亲": ("贴贴", 0.8),

        "顽皮": ("顽皮", 0.8),
        "俏皮": ("俏皮", 0.8),
        "哼": ("俏皮", 0.6),

        # 平静/安慰
        "安慰": ("安慰", 0.8),
        "没事": ("安慰", 0.6),
        "别难过": ("安慰", 0.8),
        "会好的": ("安慰", 0.7),
        "好啦": ("安慰", 0.5),
        "乖": ("安慰", 0.6),

        "嗯": ("嗯", 0.5),
        "嗯嗯": ("嗯", 0.6),

        # 负面情绪
        "沮丧": ("沮丧", 0.9),
        "唉": ("沮丧", 0.6),
        "难过": ("沮丧", 0.8),
        "不开心": ("沮丧", 0.8),

        "哭泣": ("哭泣", 0.9),
        "呜呜": ("哭泣", 0.8),
        "哭了": ("哭泣", 0.8),
        "想哭": ("哭泣", 0.7),

        "伤心": ("伤心", 0.9),
        "心疼": ("伤心", 0.8),

        "窘迫": ("窘迫", 0.8),
        "尴尬": ("窘迫", 0.8),
        "不好意思": ("窘迫", 0.6),

        "不解": ("不解", 0.7),
        "疑惑": ("不解", 0.7),
        "什么意思": ("不解", 0.6),

        "无语": ("无语", 0.8),
        "......": ("无语", 0.5),

        "害怕": ("害怕", 0.9),
        "吓人": ("害怕", 0.7),
        "好可怕": ("害怕", 0.8),
        "有点怕": ("害怕", 0.7),

        # 自信
        "自信": ("自信", 0.8),
        "可以的": ("自信", 0.6),
        "没问题": ("自信", 0.7),
    }

    # 颜文字到情绪的映射
    KAOMOJI_PATTERNS = [
        # 开心类
        (r'٩\(๑>◡<๑\)۶', "开心", 0.9),
        (r'\(≧▽≦\)', "开心", 0.9),
        (r'ヾ\(≧▽≦\*\)o', "开心", 0.9),
        (r'\(≧▽≦\)', "开心", 0.8),
        (r'\(´▽`\)', "开心", 0.7),
        (r'\(\*\^▽\^\*\)', "开心", 0.8),

        # 可爱撒娇类
        (r'\(｡・ω・｡\)', "可爱", 0.8),
        (r'\(๑•̀ㅂ•́\)و✧', "自信", 0.8),
        (r'\(⁄ ⁄•⁄ω⁄•⁄ ⁄\)', "撒娇", 0.8),

        # 思考疑惑类
        (r'\(・_・\)', "不解", 0.6),
        (r'\(´・ω・`\)？', "不解", 0.7),

        # 震惊类
        (r'Σ\(°△°\|\|\|\)', "不解", 0.8),
        (r'\(ﾟДﾟ\)', "不解", 0.8),

        # 乖巧类
        (r'\(´▽`ʃ♡ƪ\)', "贴贴", 0.7),
        (r'\(๑´ڡ`๑\)', "开心", 0.7),

        # 贴贴类
        (r'\(つ´ω`\)つ', "贴贴", 0.8),
        (r'\(´・ω・`\)つ', "贴贴", 0.7),
    ]

    def __init__(self):
        # 编译颜文字正则（按长度降序，优先匹配长的）
        self.kaomoji_patterns = sorted(
            self.KAOMOJI_PATTERNS,
            key=lambda x: len(x[0]),
            reverse=True
        )

    def analyze(self, text: str) -> Optional[EmotionResult]:
        """
        分析文本情绪

        Args:
            text: 要分析的文本

        Returns:
            EmotionResult 或 None
        """
        if not text:
            return None

        results: List[EmotionResult] = []

        # 1. 检查颜文字（优先级最高）
        kaomoji_result = self._detect_kaomoji(text)
        if kaomoji_result:
            results.append(kaomoji_result)

        # 2. 检查关键词
        keyword_result = self._detect_keywords(text)
        if keyword_result:
            results.append(keyword_result)

        # 3. 检查特殊模式（如多个波浪号）
        pattern_result = self._detect_patterns(text)
        if pattern_result:
            results.append(pattern_result)

        # 返回置信度最高的结果
        if not results:
            return None

        return max(results, key=lambda r: r.confidence)

    def _detect_kaomoji(self, text: str) -> Optional[EmotionResult]:
        """检测颜文字"""
        for pattern, emotion, confidence in self.kaomoji_patterns:
            if re.search(pattern, text):
                return EmotionResult(
                    emotion=emotion,
                    confidence=confidence,
                    source="kaomoji"
                )
        return None

    def _detect_keywords(self, text: str) -> Optional[EmotionResult]:
        """检测情绪关键词"""
        best_match: Optional[Tuple[str, float]] = None
        best_weight = 0.0

        for keyword, (emotion, weight) in self.EMOTION_KEYWORDS.items():
            if keyword in text:
                # 优先选择权重高的，同权重选择更长的关键词
                if weight > best_weight or (weight == best_weight and
                    (best_match is None or len(keyword) > len(best_match[0]))):
                    best_match = (keyword, emotion)
                    best_weight = weight

        if best_match:
            return EmotionResult(
                emotion=best_match[1],
                confidence=best_weight,
                source="keyword"
            )
        return None

    def _detect_patterns(self, text: str) -> Optional[EmotionResult]:
        """检测特殊模式"""
        # 多个波浪号表示开心/俏皮
        if re.search(r'～{2,}', text) or re.search(r'~{2,}', text):
            return EmotionResult(
                emotion="开心",
                confidence=0.6,
                source="pattern"
            )

        # 感叹号多表示兴奋
        if re.search(r'！{2,}', text) or re.search(r'!{2,}', text):
            return EmotionResult(
                emotion="开心",
                confidence=0.6,
                source="pattern"
            )

        # 问号多表示疑惑
        if re.search(r'？{2,}', text) or re.search(r'\?{2,}', text):
            return EmotionResult(
                emotion="不解",
                confidence=0.6,
                source="pattern"
            )

        return None

    def get_emoji_suggestion(self, text: str, tag_emotion: Optional[str] = None) -> Tuple[Optional[str], float]:
        """
        获取表情建议

        Args:
            text: 回复文本
            tag_emotion: 从 [EMOJI:xxx] 标签提取的情绪（如果有）

        Returns:
            (情绪名称, 置信度)
        """
        # 优先使用标签中的情绪
        if tag_emotion:
            return (tag_emotion, 1.0)

        # 分析文本情绪
        result = self.analyze(text)
        if result:
            return (result.emotion, result.confidence)

        return (None, 0.0)


# 模块级单例
_analyzer: Optional[EmotionAnalyzer] = None


def get_analyzer() -> EmotionAnalyzer:
    """获取情绪分析器单例"""
    global _analyzer
    if _analyzer is None:
        _analyzer = EmotionAnalyzer()
    return _analyzer


def analyze_emotion(text: str) -> Optional[EmotionResult]:
    """便捷函数：分析文本情绪"""
    return get_analyzer().analyze(text)


def get_emoji_suggestion(text: str, tag_emotion: Optional[str] = None) -> Tuple[Optional[str], float]:
    """便捷函数：获取表情建议"""
    return get_analyzer().get_emoji_suggestion(text, tag_emotion)


# ========== 用户情绪感知 ==========

# 用户情绪关键词（专门用于分析用户消息）
# 格式：(情绪类别, 置信度, 极简提示)
USER_EMOTION_KEYWORDS = {
    # 开心类
    "哈哈哈": ("happy", 0.9, "【他很开心】"),
    "太棒了": ("happy", 0.85, "【他很开心】"),
    "太好了": ("happy", 0.85, "【他很开心】"),
    "好开心": ("happy", 0.9, "【他很开心】"),
    "哈哈哈哈": ("happy", 0.95, "【他很开心】"),

    # 撒娇类
    "宝～": ("cute", 0.85, "【他在撒娇】"),
    "宝~": ("cute", 0.85, "【他在撒娇】"),
    "想你～": ("cute", 0.9, "【他在撒娇】"),
    "想你~": ("cute", 0.9, "【他在撒娇】"),
    "好不好嘛": ("cute", 0.9, "【他在撒娇】"),
    "求求": ("cute", 0.85, "【他在撒娇】"),
    "拜托嘛": ("cute", 0.9, "【他在撒娇】"),

    # 难过类
    "呜呜": ("sad", 0.9, "【他有点难过】"),
    "好难过": ("sad", 0.9, "【他有点难过】"),
    "不开心": ("sad", 0.85, "【他有点难过】"),
    "好烦": ("sad", 0.8, "【他有点烦】"),
    "唉": ("sad", 0.7, "【他有点累】"),  # 这个置信度低一点
    "累了": ("tired", 0.85, "【他有点累】"),
    "好累": ("tired", 0.9, "【他有点累】"),
    "困了": ("tired", 0.85, "【他有点累】"),

    # 焦虑类
    "有点慌": ("anxious", 0.85, "【他有点焦虑】"),
    "好紧张": ("anxious", 0.85, "【他有点紧张】"),
    "担心": ("anxious", 0.8, "【他有点担心】"),
}


def analyze_user_emotion(text: str, min_confidence: float = 0.8) -> Optional[str]:
    """
    分析用户消息的情绪，返回极简情绪提示

    Args:
        text: 用户消息文本
        min_confidence: 最小置信度阈值，低于此值不返回提示

    Returns:
        极简情绪提示字符串，如 "【他很开心】"，或 None
    """
    if not text:
        return None

    best_result = None
    best_confidence = min_confidence  # 必须超过阈值

    for keyword, (emotion_type, confidence, hint) in USER_EMOTION_KEYWORDS.items():
        if keyword in text:
            # 优先选择置信度高的
            if confidence > best_confidence:
                best_result = hint
                best_confidence = confidence
            # 同置信度选更长的关键词
            elif confidence == best_confidence and best_result:
                if len(keyword) > len(str(best_result)):
                    best_result = hint

    return best_result


# 测试代码
if __name__ == "__main__":
    analyzer = EmotionAnalyzer()

    test_cases = [
        "哈哈哈今天太开心了",
        "抱抱～别难过啦",
        "呜呜好难过",
        "嗯，好呀",
        "这个是什么意思啊",
        "好可爱呀(｡・ω・｡)",
        "太棒了！(≧▽≦)",
        "有点害怕...",
        "求求你了拜托嘛",
        "贴贴～(つ´ω`)つ",
    ]

    print("=== 情绪分析测试 ===\n")
    for text in test_cases:
        result = analyzer.analyze(text)
        if result:
            print(f"文本: {text}")
            print(f"  → 情绪: {result.emotion}, 置信度: {result.confidence:.2f}, 来源: {result.source}")
        else:
            print(f"文本: {text}")
            print(f"  → 无法识别情绪")
        print()
