# -*- coding: utf-8 -*-
"""
自然语言时间表达式解析器
支持中文时间表达式的解析
"""

import re
from datetime import datetime, timedelta
from typing import Optional, Tuple


def parse_time_expression(expression: str, now: datetime = None) -> Optional[float]:
    """
    解析自然语言时间表达式，返回 Unix 时间戳

    支持的格式：
    - 相对时间: "10分钟后", "1小时后", "30秒后", "2天后"
    - 简写相对时间: "10分钟", "1小时", "30秒"
    - 绝对时间: "明天早上9点", "下午3点", "晚上8点"
    - 具体日期: "3月15日10点", "2024-03-15 10:30"

    Args:
        expression: 时间表达式字符串
        now: 当前时间（用于测试），默认为 datetime.now()

    Returns:
        float: Unix 时间戳，解析失败返回 None
    """
    if not expression:
        return None

    expression = expression.strip()
    now = now or datetime.now()

    # 1. 尝试解析相对时间
    result = _parse_relative_time(expression, now)
    if result:
        return result

    # 2. 尝试解析绝对时间（今天/明天 + 时间点）
    result = _parse_absolute_time(expression, now)
    if result:
        return result

    # 3. 尝试解析具体日期时间
    result = _parse_specific_datetime(expression, now)
    if result:
        return result

    return None


def _parse_relative_time(expression: str, now: datetime) -> Optional[float]:
    """解析相对时间表达式"""
    # 匹配 "数字 + 单位 + 后" 或 "数字 + 单位"
    # 支持: 秒、分钟、小时、天、周
    patterns = [
        (r'(\d+)\s*秒\s*(后)?', 'seconds'),
        (r'(\d+)\s*分钟\s*(后)?', 'minutes'),
        (r'(\d+)\s*小时\s*(后)?', 'hours'),
        (r'(\d+)\s*天\s*(后)?', 'days'),
        (r'(\d+)\s*周\s*(后)?', 'weeks'),
        (r'半\s*小时\s*(后)?', 'half_hour'),
        (r'半\s*天\s*(后)?', 'half_day'),
    ]

    for pattern, unit in patterns:
        match = re.search(pattern, expression)
        if match:
            if unit == 'half_hour':
                delta = timedelta(minutes=30)
            elif unit == 'half_day':
                delta = timedelta(hours=12)
            else:
                value = int(match.group(1))
                delta = timedelta(**{unit: value})

            target = now + delta
            return target.timestamp()

    return None


def _parse_absolute_time(expression: str, now: datetime) -> Optional[float]:
    """解析绝对时间表达式（今天/明天 + 时间点）"""
    # 如果包含具体日期（月/日），跳过，让 _parse_specific_datetime 处理
    if re.search(r'\d+月\d+日', expression):
        return None

    # 日期部分
    day_offset = 0
    current_hour = now.hour

    if '明天' in expression:
        # 凌晨 0-5 点说"明天"，通常指的是"今天白天"
        # 因为用户可能还没睡，觉得过了零点还是"今天"
        if 0 <= current_hour < 5:
            day_offset = 0  # 当作今天
        else:
            day_offset = 1
        expression = expression.replace('明天', '')
    elif '后天' in expression:
        # 凌晨 0-5 点说"后天"，应该是明天
        if 0 <= current_hour < 5:
            day_offset = 1
        else:
            day_offset = 2
        expression = expression.replace('后天', '')
    elif '今天' in expression:
        day_offset = 0
        expression = expression.replace('今天', '')

    # 时间段映射
    time_period = {
        '凌晨': (0, 6),
        '早上': (6, 9),
        '上午': (9, 12),
        '中午': (12, 14),
        '下午': (14, 18),
        '晚上': (18, 22),
        '夜里': (22, 24),
        '深夜': (0, 3),
    }

    # 检测时间段
    detected_period = None
    for period, (start, end) in time_period.items():
        if period in expression:
            detected_period = (start, end)
            expression = expression.replace(period, '')
            break

    # 提取小时和分钟
    hour, minute = _extract_hour_minute(expression)

    if hour is not None:
        # 如果有时间段但只写了数字（如"下午3"表示15点）
        if detected_period:
            period_start, period_end = detected_period
            # 下午/晚上/晚 的数字需要 +12
            if period_start >= 12 and hour < 12:
                hour += 12
            # 凌晨/早上的数字保持不变

        target_date = now.date() + timedelta(days=day_offset)
        target = datetime(target_date.year, target_date.month, target_date.day, hour, minute or 0)

        # 如果目标时间已过且没有明确指定"明天"，跳到下一天
        if target <= now and day_offset == 0 and '今天' not in expression:
            target += timedelta(days=1)

        return target.timestamp()

    return None


def _extract_hour_minute(expression: str) -> Tuple[Optional[int], Optional[int]]:
    """从表达式中提取小时和分钟"""
    expression = expression.strip()

    # 匹配 "3点", "3点15", "3点15分", "15:30", "3:30"
    patterns = [
        r'(\d{1,2})\s*[点:时]\s*(\d{1,2})\s*分?',  # 3点15, 3:15
        r'(\d{1,2})\s*[点时]',                      # 3点
        r'(\d{1,2})\s*半',                          # 3点半
        r'(\d{2}):(\d{2})',                         # 15:30
    ]

    for i, pattern in enumerate(patterns):
        match = re.search(pattern, expression)
        if match:
            hour = int(match.group(1))
            if i == 2:  # "X点半"
                return hour, 30
            elif len(match.groups()) > 1 and match.group(2):
                minute = int(match.group(2))
                return hour, minute
            else:
                return hour, 0

    return None, None


def _parse_specific_datetime(expression: str, now: datetime) -> Optional[float]:
    """解析具体日期时间"""
    # 匹配 "3月15日10点", "03-15 10:30", "2024-03-15 10:30"
    patterns = [
        # 2024-03-15 10:30
        (r'(\d{4})[年\-/](\d{1,2})[月\-/](\d{1,2})[日]?\s*(\d{1,2})[点:时](\d{1,2})分?', lambda m: (
            int(m.group(1)), int(m.group(2)), int(m.group(3)),
            int(m.group(4)), int(m.group(5)) if m.group(5) else 0
        )),
        # 2024-03-15 10
        (r'(\d{4})[年\-/](\d{1,2})[月\-/](\d{1,2})[日]?\s*(\d{1,2})[点时]?', lambda m: (
            int(m.group(1)), int(m.group(2)), int(m.group(3)),
            int(m.group(4)), 0
        )),
        # 3月15日10点30
        (r'(\d{1,2})月(\d{1,2})日\s*(\d{1,2})[点:时](\d{1,2})分?', lambda m: (
            now.year, int(m.group(1)), int(m.group(2)),
            int(m.group(3)), int(m.group(4)) if m.group(4) else 0
        )),
        # 3月15日10点
        (r'(\d{1,2})月(\d{1,2})日\s*(\d{1,2})[点时]', lambda m: (
            now.year, int(m.group(1)), int(m.group(2)),
            int(m.group(3)), 0
        )),
    ]

    for pattern, extractor in patterns:
        match = re.search(pattern, expression)
        if match:
            try:
                year, month, day, hour, minute = extractor(match)
                target = datetime(year, month, day, hour, minute)
                return target.timestamp()
            except (ValueError, TypeError):
                continue

    return None


def format_time_remaining(timestamp: float, now: datetime = None) -> str:
    """
    格式化剩余时间

    Args:
        timestamp: 目标时间戳
        now: 当前时间

    Returns:
        str: 可读的剩余时间字符串
    """
    now = now or datetime.now()
    remaining = timestamp - now.timestamp()

    if remaining <= 0:
        return "已到期"

    if remaining < 60:
        return f"{int(remaining)}秒后"
    elif remaining < 3600:
        minutes = int(remaining / 60)
        return f"{minutes}分钟后"
    elif remaining < 86400:
        hours = int(remaining / 3600)
        minutes = int((remaining % 3600) / 60)
        if minutes > 0:
            return f"{hours}小时{minutes}分钟后"
        return f"{hours}小时后"
    else:
        days = int(remaining / 86400)
        hours = int((remaining % 86400) / 3600)
        if hours > 0:
            return f"{days}天{hours}小时后"
        return f"{days}天后"


def parse_repeat_expression(expression: str) -> Optional[Tuple[str, str, Optional[int]]]:
    """
    解析周期性时间表达式

    支持的格式：
    - "每天9点提醒我吃药" → ("9点", "daily", None)
    - "每周一10点提醒我开会" → ("10点", "weekly", 0)  # 0=周一
    - "每周五下午3点" → ("下午3点", "weekly", 4)  # 4=周五
    - "每月1号10点" → ("10点", "monthly", 1)

    Args:
        expression: 包含周期性表达式的字符串

    Returns:
        Tuple[str, str, Optional[int]]: (时间表达式, 周期类型, 周期参数)
        - 周期类型: "daily", "weekly", "monthly"
        - 周期参数: weekly 是星期几(0-6), monthly 是几号(1-31)
        解析失败返回 None
    """
    if not expression:
        return None

    expression = expression.strip()

    # 每天 + 时间
    daily_patterns = [
        r'每天(.+?)(?:提醒|叫我|通知)',
        r'每天(.+)',
    ]
    for pattern in daily_patterns:
        match = re.search(pattern, expression)
        if match:
            time_expr = match.group(1).strip()
            return (time_expr, "daily", None)

    # 每周X + 时间
    weekday_map = {
        '一': 0, '二': 1, '三': 2, '四': 3, '五': 4, '六': 5, '日': 6, '天': 6,
        '1': 0, '2': 1, '3': 2, '4': 3, '5': 4, '6': 5, '7': 6,
    }
    weekly_pattern = r'每周([一二三四五六日天1-7])(.+?)(?:提醒|叫我|通知|$)'
    match = re.search(weekly_pattern, expression)
    if match:
        weekday_char = match.group(1)
        time_expr = match.group(2).strip()
        weekday = weekday_map.get(weekday_char)
        if weekday is not None:
            return (time_expr, "weekly", weekday)

    # 每月X号 + 时间
    monthly_pattern = r'每月(\d{1,2})号?(.+?)(?:提醒|叫我|通知|$)'
    match = re.search(monthly_pattern, expression)
    if match:
        day = int(match.group(1))
        time_expr = match.group(2).strip()
        if 1 <= day <= 31:
            return (time_expr, "monthly", day)

    return None


def get_next_occurrence(repeat_type: str, repeat_param: Optional[int], now: datetime = None) -> Optional[datetime]:
    """
    获取下一次触发时间

    Args:
        repeat_type: "daily", "weekly", "monthly"
        repeat_param: weekly 是星期几(0-6), monthly 是几号(1-31)
        now: 当前时间

    Returns:
        datetime: 下一次触发时间
    """
    now = now or datetime.now()

    if repeat_type == "daily":
        # 明天同一时间
        return now + timedelta(days=1)

    elif repeat_type == "weekly" and repeat_param is not None:
        # 下一个指定星期几
        current_weekday = now.weekday()
        days_ahead = repeat_param - current_weekday
        if days_ahead <= 0:  # 如果已经过了或就是今天，找下周
            days_ahead += 7
        return now + timedelta(days=days_ahead)

    elif repeat_type == "monthly" and repeat_param is not None:
        # 下个月指定日期
        next_month = now.month + 1
        next_year = now.year
        if next_month > 12:
            next_month = 1
            next_year += 1
        try:
            return now.replace(year=next_year, month=next_month, day=repeat_param)
        except ValueError:
            # 如果日期无效（如 2月30日），返回 None
            return None

    return None


# 测试代码
if __name__ == "__main__":
    test_cases = [
        "10秒后",
        "5分钟后",
        "1小时后",
        "2天后",
        "半小时后",
        "下午3点",
        "明天早上9点",
        "今晚8点",
        "3点15分",
        "明天下午5点半",
        "后天10点",
        "3月20日下午2点",
    ]

    now = datetime.now()
    print(f"当前时间: {now.strftime('%Y-%m-%d %H:%M:%S')}\n")

    for expr in test_cases:
        result = parse_time_expression(expr, now)
        if result:
            target = datetime.fromtimestamp(result)
            remaining = format_time_remaining(result, now)
            print(f"✓ '{expr}' → {target.strftime('%Y-%m-%d %H:%M:%S')} ({remaining})")
        else:
            print(f"✗ '{expr}' → 解析失败")
