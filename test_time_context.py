# -*- coding: utf-8 -*-
"""
时间上下文模块测试
"""

import sys
sys.path.insert(0, '/root/qq-claude-bot')

from time_context import (
    TimeContextAnalyzer,
    TimeContext,
    get_time_context,
    get_time_prompt_addition,
    adjust_delay
)


def test_time_periods():
    """测试各时间段的上下文"""
    print("=" * 50)
    print("测试：各时间段上下文")
    print("=" * 50)

    analyzer = TimeContextAnalyzer()

    test_cases = [
        # (小时, 期望时间段名, 期望困倦状态)
        (0, "深夜", True),
        (2, "深夜", True),
        (5, "深夜", True),
        (6, "早上", False),
        (7, "早上", False),
        (8, "早上", False),
        (9, "上午", False),
        (10, "上午", False),
        (11, "上午", False),
        (12, "中午", False),
        (13, "中午", False),
        (14, "下午", False),
        (16, "下午", False),
        (17, "下午", False),
        (18, "傍晚", False),
        (19, "傍晚", False),
        (20, "傍晚", False),
        (21, "晚上", False),
        (22, "晚上", False),
        (23, "晚上", False),
    ]

    passed = 0
    failed = 0

    for hour, expected_period, expected_sleepy in test_cases:
        ctx = analyzer.get_context(hour)
        period_ok = ctx.period == expected_period
        sleepy_ok = ctx.is_sleepy == expected_sleepy

        if period_ok and sleepy_ok:
            print(f"  ✅ {hour:02d}:00 -> {ctx.period} (困倦: {ctx.is_sleepy})")
            passed += 1
        else:
            print(f"  ❌ {hour:02d}:00 -> 期望 {expected_period}(困倦:{expected_sleepy}), 实际 {ctx.period}(困倦:{ctx.is_sleepy})")
            failed += 1

    print(f"\n结果: {passed} 通过, {failed} 失败")
    return failed == 0


def test_delay_adjustment():
    """测试延迟调整"""
    print("\n" + "=" * 50)
    print("测试：延迟调整")
    print("=" * 50)

    analyzer = TimeContextAnalyzer()
    base_delay = 3.0

    # 深夜应该更慢，晚上应该更快
    test_cases = [
        (3, "深夜", lambda d: d > base_delay),   # 深夜延迟更长
        (10, "上午", lambda d: abs(d - base_delay) < 1.5),  # 上午接近正常
        (22, "晚上", lambda d: d < base_delay),  # 晚上更活跃
    ]

    passed = 0
    failed = 0

    for hour, period_name, check in test_cases:
        delays = [analyzer.adjust_delay(base_delay, hour) for _ in range(5)]
        avg_delay = sum(delays) / len(delays)
        ok = check(avg_delay)

        if ok:
            print(f"  ✅ {period_name}({hour}:00): {base_delay}s -> 平均 {avg_delay:.2f}s")
            passed += 1
        else:
            print(f"  ❌ {period_name}({hour}:00): {base_delay}s -> 平均 {avg_delay:.2f}s (不符合预期)")
            failed += 1

    print(f"\n结果: {passed} 通过, {failed} 失败")
    return failed == 0


def test_system_prompt():
    """测试系统提示词注入"""
    print("\n" + "=" * 50)
    print("测试：系统提示词注入")
    print("=" * 50)

    analyzer = TimeContextAnalyzer()

    test_cases = [
        (0, "深夜"),
        (7, "早上"),
        (10, "上午"),
        (22, "晚上"),
    ]

    for hour, period_name in test_cases:
        addition = analyzer.get_system_prompt_addition(hour)
        print(f"\n{hour}:00 ({period_name}):")
        if addition:
            # 只打印前 80 个字符
            preview = addition.replace("\n", " ")[:80]
            print(f"  {preview}...")
        else:
            print("  (无)")

    return True


def test_convenience_functions():
    """测试便捷函数"""
    print("\n" + "=" * 50)
    print("测试：便捷函数")
    print("=" * 50)

    # 测试 get_time_context
    ctx = get_time_context()
    print(f"当前时间上下文: {ctx.period}")
    print(f"  延迟因子: {ctx.delay_factor}x")
    print(f"  精力: {ctx.energy_level}, 健谈: {ctx.chattiness}")

    # 测试 get_time_prompt_addition
    addition = get_time_prompt_addition()
    if addition:
        print(f"  提示词: {addition[:50]}...")

    # 测试 adjust_delay
    adjusted = adjust_delay(2.0)
    print(f"  2.0s -> {adjusted:.2f}s")

    return True


def run_all_tests():
    """运行所有测试"""
    print("\n" + "=" * 60)
    print(" 时间上下文模块测试套件")
    print("=" * 60)

    results = []

    results.append(("时间段测试", test_time_periods()))
    results.append(("延迟调整测试", test_delay_adjustment()))
    results.append(("系统提示词测试", test_system_prompt()))
    results.append(("便捷函数测试", test_convenience_functions()))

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
