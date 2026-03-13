# -*- coding: utf-8 -*-
"""
情绪状态连续性模块测试
"""

import sys
import os
import tempfile
import time
from datetime import datetime, timedelta

# 添加项目根目录到路径
sys.path.insert(0, '/root/qq-claude-bot')

from emotion_state import (
    EmotionStateManager,
    EmotionState,
    MoodCategory,
    EMOTION_TO_CATEGORY,
    DECAY_RATE
)


def test_emotion_categories():
    """测试情绪类别映射"""
    print("=" * 50)
    print("测试：情绪类别映射")
    print("=" * 50)

    test_cases = {
        "开心": MoodCategory.HAPPY,
        "幸福": MoodCategory.HAPPY,
        "喜欢": MoodCategory.LOVING,
        "心动": MoodCategory.LOVING,
        "撒娇": MoodCategory.PLAYFUL,
        "顽皮": MoodCategory.PLAYFUL,
        "安详": MoodCategory.CALM,
        "安慰": MoodCategory.CALM,
        "沮丧": MoodCategory.SAD,
        "哭泣": MoodCategory.SAD,
        "不解": MoodCategory.CONFUSED,
        "无语": MoodCategory.CONFUSED,
    }

    passed = 0
    failed = 0

    for emotion, expected_category in test_cases.items():
        actual = EMOTION_TO_CATEGORY.get(emotion)
        if actual == expected_category:
            print(f"  ✅ {emotion} -> {expected_category.value}")
            passed += 1
        else:
            print(f"  ❌ {emotion} -> 期望 {expected_category.value}, 实际 {actual.value if actual else 'None'}")
            failed += 1

    print(f"\n结果: {passed} 通过, {failed} 失败")
    return failed == 0


def test_emotion_update():
    """测试情绪更新"""
    print("\n" + "=" * 50)
    print("测试：情绪更新")
    print("=" * 50)

    with tempfile.TemporaryDirectory() as tmpdir:
        manager = EmotionStateManager(tmpdir)

        # 测试初始状态
        state = manager.get_current_state()
        print(f"初始状态: {state.current_mood}, 强度: {state.mood_intensity:.2f}")
        assert state.current_mood == "平静", "初始情绪应该是平静"

        # 测试情绪更新
        manager.update_from_emotion("开心", "测试原因1")
        state = manager.get_current_state()
        print(f"更新后: {state.current_mood}, 强度: {state.mood_intensity:.2f}")
        assert state.current_mood == "开心", "情绪应该更新为开心"
        assert state.mood_intensity >= 0.6, "情绪强度应该 >= 0.6"

        # 测试同类情绪累加
        old_intensity = state.mood_intensity
        manager.update_from_emotion("幸福", "测试原因2")
        state = manager.get_current_state()
        print(f"同类累加: {state.current_mood}, 强度: {state.mood_intensity:.2f}")
        assert state.mood_intensity > old_intensity, "同类情绪应该累加强度"

        # 测试不同类情绪重置
        manager.update_from_emotion("撒娇", "测试原因3")
        state = manager.get_current_state()
        print(f"不同类重置: {state.current_mood}, 类别: {state.mood_category}")
        assert state.mood_category == "playful", "情绪类别应该是 playful"

        print("\n✅ 情绪更新测试通过")
        return True


def test_emotion_decay():
    """测试情绪衰减"""
    print("\n" + "=" * 50)
    print("测试：情绪衰减")
    print("=" * 50)

    with tempfile.TemporaryDirectory() as tmpdir:
        manager = EmotionStateManager(tmpdir)

        # 设置一个高强度情绪
        manager.update_from_emotion("开心", "测试")
        state = manager.get_current_state()
        initial_intensity = state.mood_intensity
        print(f"初始强度: {initial_intensity:.2f}")

        # 模拟时间流逝（修改 last_updated）
        # 将最后更新时间设为 2 小时前
        manager.state.last_updated = (datetime.now() - timedelta(hours=2)).isoformat()
        manager._save_state()

        # 重新加载并获取状态（应该会衰减）
        manager2 = EmotionStateManager(tmpdir)
        state = manager2.get_current_state()
        decayed_intensity = state.mood_intensity
        print(f"2小时后强度: {decayed_intensity:.2f}")
        print(f"衰减量: {(initial_intensity - decayed_intensity):.2f}")

        # 验证衰减
        expected_decay = 2 * DECAY_RATE  # 2小时 * 衰减率
        actual_decay = initial_intensity - decayed_intensity
        # 衰减应该大于 0 且小于初始强度
        assert actual_decay > 0, "应该有衰减"
        assert decayed_intensity >= 0.3, "最低强度应该是 0.3"

        print("\n✅ 情绪衰减测试通过")
        return True


def test_system_prompt():
    """测试系统提示词生成"""
    print("\n" + "=" * 50)
    print("测试：系统提示词生成")
    print("=" * 50)

    with tempfile.TemporaryDirectory() as tmpdir:
        manager = EmotionStateManager(tmpdir)

        # 测试高强度情绪
        manager.update_from_emotion("开心", "用户夸奖了我")
        prompt = manager.get_system_prompt_addition()
        print(f"高强度情绪提示:\n{prompt[:200]}...")
        assert "开心" in prompt, "提示词应该包含情绪"
        assert "用户夸奖了我" in prompt, "提示词应该包含原因"

        # 测试低强度情绪（应该返回空）
        manager.state.mood_intensity = 0.3
        manager._save_state()
        prompt = manager.get_system_prompt_addition()
        print(f"\n低强度情绪提示: '{prompt}'")
        assert prompt == "", "低强度情绪应该返回空提示"

        print("\n✅ 系统提示词测试通过")
        return True


def test_emotion_history():
    """测试情绪历史记录"""
    print("\n" + "=" * 50)
    print("测试：情绪历史记录")
    print("=" * 50)

    with tempfile.TemporaryDirectory() as tmpdir:
        manager = EmotionStateManager(tmpdir)

        # 记录多个情绪
        emotions = ["开心", "撒娇", "开心", "贴贴", "安慰"]
        for e in emotions:
            manager.update_from_emotion(e, f"测试{e}")

        state = manager.get_current_state()
        print(f"最近情绪历史: {state.recent_emotions}")
        assert len(state.recent_emotions) == 5, "应该保留 5 个历史记录"

        # 测试主导情绪
        dominant = manager.get_dominant_emotion()
        print(f"主导情绪: {dominant}")
        assert dominant == "开心", "主导情绪应该是开心（出现 2 次）"

        print("\n✅ 情绪历史测试通过")
        return True


def test_persistence():
    """测试状态持久化"""
    print("\n" + "=" * 50)
    print("测试：状态持久化")
    print("=" * 50)

    with tempfile.TemporaryDirectory() as tmpdir:
        # 创建管理器并更新状态
        manager1 = EmotionStateManager(tmpdir)
        manager1.update_from_emotion("幸福", "持久化测试")

        # 创建新的管理器（应该从文件加载）
        manager2 = EmotionStateManager(tmpdir)
        state = manager2.get_current_state()

        print(f"加载的状态: {state.current_mood}, 强度: {state.mood_intensity:.2f}")
        assert state.current_mood == "幸福", "应该从文件加载状态"
        assert "持久化测试" in state.mood_reason, "应该加载原因"

        print("\n✅ 状态持久化测试通过")
        return True


def run_all_tests():
    """运行所有测试"""
    print("\n" + "=" * 60)
    print(" 情绪状态连续性模块测试套件")
    print("=" * 60)

    results = []

    results.append(("情绪类别映射", test_emotion_categories()))
    results.append(("情绪更新", test_emotion_update()))
    results.append(("情绪衰减", test_emotion_decay()))
    results.append(("系统提示词", test_system_prompt()))
    results.append(("情绪历史", test_emotion_history()))
    results.append(("状态持久化", test_persistence()))

    print("\n" + "=" * 60)
    print(" 测试总结")
    print("=" * 60)

    total_passed = sum(1 for _, r in results if r)
    total_failed = sum(1 for _, r in results if not r)

    for name, passed in results:
        status = "✅ 通过" if passed else "❌ 失败"
        print(f"  {name}: {status}")

    print(f"\n总计: {total_passed} 通过, {total_failed} 失败")

    return total_failed == 0


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
