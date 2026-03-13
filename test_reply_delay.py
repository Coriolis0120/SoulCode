"""
回复延迟模块测试
"""

import unittest
from reply_delay import (
    calculate_reply_delay,
    get_delay_reason,
    _contains_code,
    _is_urgent,
    DelayConfig,
)


class TestContainsCode(unittest.TestCase):
    """测试代码检测"""

    def test_code_block(self):
        """代码块检测"""
        self.assertTrue(_contains_code("```python\nprint('hi')\n```"))
        self.assertTrue(_contains_code("代码如下：\n```\ndef foo():\n    pass\n```\n这样就行"))

    def test_python_code(self):
        """Python代码检测"""
        self.assertTrue(_contains_code("def hello():\n    print('hi')"))
        self.assertTrue(_contains_code("import os"))
        self.assertTrue(_contains_code("from typing import List"))
        self.assertTrue(_contains_code("class MyClass:"))
        self.assertTrue(_contains_code("return result"))

    def test_javascript_code(self):
        """JavaScript代码检测"""
        self.assertTrue(_contains_code("function foo() {}"))
        self.assertTrue(_contains_code("const x = 1"))
        self.assertTrue(_contains_code("let y = 2"))

    def test_plain_text(self):
        """普通文本不应被检测为代码"""
        self.assertFalse(_contains_code("好的呀"))
        self.assertFalse(_contains_code("今天天气真好"))
        self.assertFalse(_contains_code("哈哈哈哈你也太可爱了"))


class TestIsUrgent(unittest.TestCase):
    """测试紧急消息检测"""

    def test_urgent_keywords(self):
        """紧急关键词检测"""
        self.assertTrue(_is_urgent("急！帮我看看"))
        self.assertTrue(_is_urgent("快点回我"))
        self.assertTrue(_is_urgent("在吗？有个事"))
        self.assertTrue(_is_urgent("救命，这个bug"))
        self.assertTrue(_is_urgent("紧急情况！"))

    def test_non_urgent(self):
        """非紧急消息"""
        self.assertFalse(_is_urgent("今天吃什么"))
        self.assertFalse(_is_urgent("哈哈哈"))
        self.assertFalse(_is_urgent("好的呢"))


class TestCalculateReplyDelay(unittest.TestCase):
    """测试延迟计算"""

    def test_min_delay(self):
        """短消息也至少有最小延迟"""
        delay = calculate_reply_delay("好")
        self.assertGreaterEqual(delay, 1.0)

    def test_max_delay(self):
        """超长消息不超过最大延迟"""
        long_text = "这是一段很长的消息" * 1000
        delay = calculate_reply_delay(long_text)
        self.assertLessEqual(delay, 8.0)

    def test_code_has_longer_delay(self):
        """包含代码的消息延迟更长"""
        code_msg = "```python\nprint('hi')\n```"
        plain_msg = "好的呀"

        # 多次测试取平均，因为有随机性
        code_delays = [calculate_reply_delay(code_msg) for _ in range(10)]
        plain_delays = [calculate_reply_delay(plain_msg) for _ in range(10)]

        avg_code = sum(code_delays) / len(code_delays)
        avg_plain = sum(plain_delays) / len(plain_delays)

        self.assertGreater(avg_code, avg_plain)

    def test_urgent_has_shorter_delay(self):
        """紧急消息延迟更短"""
        # 用较长的消息来测试，避免都被限制到min_delay
        urgent_msg = "急！帮我看看这个问题是怎么回事，我需要快点解决"
        normal_msg = "帮我看看这个问题是怎么回事，我需要解决"

        urgent_delays = [calculate_reply_delay(urgent_msg) for _ in range(10)]
        normal_delays = [calculate_reply_delay(normal_msg) for _ in range(10)]

        avg_urgent = sum(urgent_delays) / len(urgent_delays)
        avg_normal = sum(normal_delays) / len(normal_delays)

        self.assertLess(avg_urgent, avg_normal)

    def test_disabled_config(self):
        """禁用配置时返回0"""
        config = DelayConfig(enabled=False)
        delay = calculate_reply_delay("任何消息", config)
        self.assertEqual(delay, 0.0)

    def test_randomness(self):
        """延迟应该有随机性"""
        # 用较长的消息来测试随机性，避免被min_delay限制
        delays = [calculate_reply_delay("这是一段测试消息，用来验证延迟是否有随机性") for _ in range(20)]
        # 不应该所有延迟都相同
        unique_delays = set(delays)
        self.assertGreater(len(unique_delays), 1)


class TestGetDelayReason(unittest.TestCase):
    """测试延迟原因说明"""

    def test_code_reason(self):
        """代码消息的原因"""
        reason = get_delay_reason("```python\nprint('hi')\n```", 5.0)
        self.assertIn("代码", reason)

    def test_urgent_reason(self):
        """紧急消息的原因"""
        reason = get_delay_reason("急！帮我看看", 1.0)
        self.assertIn("紧急", reason)

    def test_normal_reason(self):
        """普通消息的原因"""
        reason = get_delay_reason("好的呀", 2.0)
        self.assertIn("普通", reason)


if __name__ == "__main__":
    unittest.main(verbosity=2)
