# -*- coding: utf-8 -*-
"""
话题搜索器 - 定时从网络搜索话题并补充到 TRIGGERS.md
"""

import os
import sys
import json
import random
import asyncio
import argparse
from datetime import datetime
from pathlib import Path
from typing import List, Optional

# 添加当前目录到 path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from trigger_manager import TriggerManager


class TopicSearcher:
    """话题搜索器"""

    def __init__(self, workspace_base: str):
        self.workspace_base = workspace_base

    def get_all_user_dirs(self) -> List[str]:
        """获取所有用户目录"""
        workspace_path = Path(self.workspace_base)
        if not workspace_path.exists():
            return []

        user_dirs = []
        for user_dir in workspace_path.glob("user_*"):
            if user_dir.is_dir():
                user_dirs.append(str(user_dir))
        return user_dirs

    async def search_topics_via_api(self, query: str, count: int = 5) -> List[str]:
        """
        通过搜索 API 获取话题

        尝试多种搜索方式，按优先级尝试：
        1. SerpAPI（如果有配置）
        2. DuckDuckGo HTML 搜索
        3. 预设话题池
        """
        topics = []

        # 方式1: 尝试使用 httpx 调用搜索 API
        try:
            topics = await self._search_duckduckgo(query, count)
            if topics:
                return topics
        except Exception as e:
            print(f"DuckDuckGo 搜索失败: {e}")

        # 方式2: 尝试调用本地搜索服务（如果有的话）
        try:
            topics = await self._search_local_service(query, count)
            if topics:
                return topics
        except Exception as e:
            print(f"本地搜索服务失败: {e}")

        # 方式3: 使用预设话题池
        print("使用预设话题池")
        return self._get_preset_topics(query, count)

    async def _search_duckduckgo(self, query: str, count: int) -> List[str]:
        """使用 DuckDuckGo 搜索"""
        import httpx

        topics = []
        async with httpx.AsyncClient(timeout=15) as client:
            # 使用 DuckDuckGo Instant Answer API
            resp = await client.get(
                "https://api.duckduckgo.com/",
                params={
                    "q": query,
                    "format": "json",
                    "no_html": 1,
                    "skip_disambig": 1
                }
            )
            data = resp.json()

            # 从 RelatedTopics 提取
            for item in data.get("RelatedTopics", [])[:count]:
                if isinstance(item, dict) and "Text" in item:
                    text = item["Text"]
                    if len(text) > 10:
                        # 截取合适长度，转换成聊天话题格式
                        topic = self._convert_to_topic(text)
                        if topic:
                            topics.append(topic)

            # 如果没有 RelatedTopics，尝试 Abstract
            if not topics and data.get("Abstract"):
                topic = self._convert_to_topic(data["Abstract"])
                if topic:
                    topics.append(topic)

        return topics

    async def _search_local_service(self, query: str, count: int) -> List[str]:
        """
        尝试调用本地搜索服务

        如果有配置本地搜索服务（如 MCP 服务），可以在这里调用
        """
        # 检查是否有本地搜索服务配置
        search_service_url = os.environ.get("SEARCH_SERVICE_URL")
        if not search_service_url:
            return []

        import httpx

        topics = []
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                search_service_url,
                json={"query": query, "count": count}
            )
            if resp.status_code == 200:
                data = resp.json()
                for item in data.get("results", []):
                    topic = self._convert_to_topic(item.get("title", ""))
                    if topic:
                        topics.append(topic)

        return topics

    def _get_preset_topics(self, query: str, count: int) -> List[str]:
        """
        根据搜索关键词返回预设话题
        """
        # 根据关键词类型选择话题池
        topic_pools = {
            "今日有趣新闻": [
                "今天有什么有趣的事",
                "最近有什么好玩的新闻",
                "分享一个有趣的事",
                "看到什么有意思的东西",
            ],
            "最近热门话题": [
                "最近在聊什么",
                "有什么热门的话题",
                "最近流行什么",
                "有什么新鲜事",
            ],
            "有趣的冷知识": [
                "分享一个冷知识",
                "知道什么有趣的事",
                "有什么好玩的知识",
                "最近学到什么新东西",
            ],
            "科技新闻": [
                "最近 AI 有什么新进展",
                "有什么科技新闻",
                "最近有什么新技术",
                "科技圈有什么新鲜事",
            ],
            "生活小技巧": [
                "分享一个生活小技巧",
                "有什么实用的技巧",
                "最近发现什么好用的东西",
                "有什么效率提升的方法",
            ],
            "电影推荐": [
                "最近有什么好电影",
                "看过什么好看的电影",
                "有什么电影推荐",
                "周末想看电影",
            ],
            "音乐推荐": [
                "最近在听什么歌",
                "有什么好听的歌推荐",
                "分享一首喜欢的歌",
                "最近单曲循环的歌",
            ],
            "美食推荐": [
                "最近吃过什么好吃的",
                "有什么美食推荐",
                "想去吃什么",
                "发现什么好吃的店",
            ],
        }

        # 找到匹配的话题池，或者随机选择
        pool = topic_pools.get(query)
        if not pool:
            # 综合所有池子
            pool = []
            for p in topic_pools.values():
                pool.extend(p)

        # 随机选择
        return random.sample(pool, min(count, len(pool)))

    def _convert_to_topic(self, text: str) -> Optional[str]:
        """
        将搜索结果转换成适合聊天的话题

        Args:
            text: 搜索结果文本

        Returns:
            话题字符串，或 None（如果不适合作为话题）
        """
        if not text or len(text) < 5:
            return None

        # 清理文本
        text = text.strip()

        # 移除过长的描述
        if len(text) > 50:
            text = text[:50]

        # 如果是陈述句，尝试转换成问题形式
        if not text.endswith("？") and not text.endswith("?"):
            # 一些简单的转换规则
            if text.startswith("如何") or text.startswith("怎么"):
                pass  # 已经是问句形式
            elif "是" in text[:20]:
                # "XXX是XXX" -> "你知道XXX吗"
                parts = text.split("是", 1)
                if len(parts) > 1 and len(parts[0]) < 15:
                    text = f"你知道{parts[0]}吗"
            elif "推出" in text or "发布" in text:
                # 新闻类 -> "听说XXX"
                text = f"听说{text[:30]}"
            else:
                # 默认转换成聊天话题
                text = f"聊聊{text[:20]}"

        return text

    async def refill_user_topics(
        self,
        user_dir: str,
        min_topics: int = 3,
        max_add: int = 5,
        queries: List[str] = None
    ):
        """
        为用户补充话题

        Args:
            user_dir: 用户目录
            min_topics: 最少话题数（少于此数才补充）
            max_add: 最多添加数量
            queries: 搜索关键词列表
        """
        trigger_manager = TriggerManager(user_dir)
        pending = trigger_manager.get_pending_topics()

        print(f"用户 {user_dir}: 当前 {len(pending)} 个待触发话题")

        if len(pending) >= min_topics:
            print(f"话题充足，跳过补充")
            return 0

        need_count = min_topics - len(pending) + max_add

        # 随机选择搜索关键词
        if queries is None:
            queries = [
                "今日有趣新闻",
                "有趣的冷知识",
                "科技新闻",
                "生活小技巧",
            ]

        query = random.choice(queries)
        print(f"搜索关键词: {query}")

        # 搜索话题
        topics = await self.search_topics_via_api(query, need_count)

        # 添加话题
        added = 0
        for topic in topics:
            # 随机分配优先级
            priority = random.choices(
                ['high', 'medium', 'low'],
                weights=[0.2, 0.5, 0.3]
            )[0]

            if trigger_manager.add_topic(priority, topic):
                added += 1
                print(f"添加话题: [{priority}] {topic}")

        print(f"为用户 {user_dir} 补充了 {added} 个话题")
        return added

    async def refill_all_users(
        self,
        min_topics: int = 3,
        max_add: int = 5,
        queries: List[str] = None
    ):
        """为所有用户补充话题"""
        user_dirs = self.get_all_user_dirs()
        print(f"找到 {len(user_dirs)} 个用户目录")

        total_added = 0
        for user_dir in user_dirs:
            try:
                added = await self.refill_user_topics(
                    user_dir,
                    min_topics=min_topics,
                    max_add=max_add,
                    queries=queries
                )
                total_added += added
            except Exception as e:
                print(f"处理用户 {user_dir} 失败: {e}")

        print(f"\n总计添加 {total_added} 个话题")
        return total_added


async def main():
    parser = argparse.ArgumentParser(description="话题搜索器 - 为用户补充聊天话题")
    parser.add_argument(
        "--workspace",
        default="/root/qq-claude-bot/workspace",
        help="工作空间路径"
    )
    parser.add_argument(
        "--min-topics",
        type=int,
        default=3,
        help="最少话题数（少于此数才补充）"
    )
    parser.add_argument(
        "--max-add",
        type=int,
        default=5,
        help="最多添加数量"
    )
    parser.add_argument(
        "--query",
        default=None,
        help="指定搜索关键词"
    )
    parser.add_argument(
        "--user",
        default=None,
        help="指定用户 ID（只处理该用户）"
    )

    args = parser.parse_args()

    searcher = TopicSearcher(args.workspace)

    # 准备搜索关键词
    queries = None
    if args.query:
        queries = [args.query]
    else:
        queries = [
            "今日有趣新闻",
            "有趣的冷知识",
            "科技新闻",
            "生活小技巧",
            "电影推荐",
            "音乐推荐",
        ]

    if args.user:
        # 只处理指定用户
        user_dir = os.path.join(args.workspace, f"user_{args.user}")
        if os.path.exists(user_dir):
            await searcher.refill_user_topics(
                user_dir,
                min_topics=args.min_topics,
                max_add=args.max_add,
                queries=queries
            )
        else:
            print(f"用户目录不存在: {user_dir}")
    else:
        # 处理所有用户
        await searcher.refill_all_users(
            min_topics=args.min_topics,
            max_add=args.max_add,
            queries=queries
        )


if __name__ == "__main__":
    asyncio.run(main())
