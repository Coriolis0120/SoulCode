# -*- coding: utf-8 -*-
"""
情绪分析器集成测试
"""

from emotion_analyzer import EmotionAnalyzer, get_emoji_suggestion

def test_analyzer():
    print("=== 智能情绪分析器测试 ===")
    print()

    analyzer = EmotionAnalyzer()

    # 测试用例：没有 [EMOJI:xxx] 标签时的自动检测
    test_cases = [
        # (文本, 期望的情绪或None)
        ("哈哈哈今天太开心了～", "开心"),
        ("抱抱～别难过啦", "抱抱"),
        ("呜呜好难过", "沮丧"),
        ("嗯好呀", "嗯"),
        ("这个是什么意思啊？", "不解"),
        ("好可爱呀(｡・ω・｡)", "可爱"),
        ("太棒了！(≧▽≦)", "开心"),
        ("有点害怕...", "害怕"),
        ("求求你了拜托嘛～", "撒娇"),
        ("贴贴～(つ´ω`)つ", "贴贴"),
        ("普通的一句话", None),
        ("今天天气不错", "心情不错"),
    ]

    print("1. 无标签时的自动情绪检测:")
    passed = 0
    failed = 0
    for text, expected in test_cases:
        emotion, confidence = get_emoji_suggestion(text, None)
        if expected is None:
            if emotion is None or confidence < 0.6:
                print(f"  PASS: \"{text[:20]}\" → 无匹配")
                passed += 1
            else:
                print(f"  FAIL: \"{text[:20]}\" → {emotion} (期望无匹配)")
                failed += 1
        else:
            if emotion == expected:
                print(f"  PASS: \"{text[:20]}\" → {emotion} ({confidence:.2f})")
                passed += 1
            else:
                print(f"  FAIL: \"{text[:20]}\" → {emotion} (期望 {expected})")
                failed += 1

    print()
    print("2. 有标签时优先使用标签:")
    emotion, confidence = get_emoji_suggestion("哈哈哈", "贴贴")
    if emotion == "贴贴" and confidence == 1.0:
        print(f"  PASS: 文本:\"哈哈哈\" + 标签:贴贴 → {emotion} ({confidence:.2f})")
        passed += 1
    else:
        print(f"  FAIL: 文本:\"哈哈哈\" + 标签:贴贴 → {emotion} ({confidence:.2f})")
        failed += 1

    print()
    print(f"=== 测试结果: {passed} passed, {failed} failed ===")
    return failed == 0


if __name__ == "__main__":
    import sys
    success = test_analyzer()
    sys.exit(0 if success else 1)
