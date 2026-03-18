# -*- coding: utf-8 -*-
"""
QQ + Claude Code Bot - 简化版（直接使用 WebSocket）
"""

import asyncio
import json
import sys
import os
import re
import uuid
from datetime import datetime, timedelta
from typing import Optional
from collections import defaultdict

import websockets
import httpx

from config import (
    NAPCAT_WS_URL,
    NAPCAT_TOKEN,
    ALLOWED_USERS,
    MAX_MESSAGE_LENGTH,
    CLAUDE_WORKSPACE,
    SESSION_TIMEOUT,
    EMOJI_ENABLED,
    EMOJI_PROBABILITY,
    EMOJI_DIR_NAME,
    EMOJI_TAG_PATTERN_IGNORE_CASE,
    EMOJI_MAPPING,
    TOPIC_TRIGGER_ENABLED,
    LOG_FILE,
    TYPING_STATUS_ENABLED,
    TOOL_STATUS_ONCE,
)
import random
from session_manager import SessionManager
from claude_wrapper import ClaudeCodeWrapper
from scheduler import TaskScheduler
from trigger_manager import TriggerManager
from topic_trigger import TopicTrigger
from emotion_analyzer import get_emoji_suggestion
from reply_delay import (
    calculate_initial_delay,
    calculate_per_message_delay,
    get_delay_info
)
from time_context import get_time_context, adjust_delay as time_adjust_delay, is_time_context_enabled
from emotion_state import EmotionStateManager
from user_config import UserConfigManager
from config_schema import ALIAS_MAP, DISPLAY_NAMES, ALL_KEYS


# ========== 日志输出重定向 ==========
class TeeOutput:
    """同时输出到终端和文件"""

    def __init__(self, log_file: str):
        os.makedirs(os.path.dirname(log_file), exist_ok=True)
        self.terminal = sys.stdout
        self.log = open(log_file, "a", encoding="utf-8")

    def write(self, message):
        self.terminal.write(message)
        self.log.write(message)
        self.log.flush()

    def flush(self):
        self.terminal.flush()
        self.log.flush()


def setup_logging():
    """设置日志输出到项目根目录"""
    # 使用配置中指定的日志文件路径
    log_file = LOG_FILE

    # 确保日志目录存在
    log_dir = os.path.dirname(log_file)
    if log_dir:
        os.makedirs(log_dir, exist_ok=True)

    # 重定向 stdout 和 stderr
    tee = TeeOutput(log_file)
    sys.stdout = tee
    sys.stderr = tee

    return log_file


class SimpleClaudeBot:
    """简化的 Claude Code QQ Bot"""

    def __init__(self):
        self.ws_url = NAPCAT_WS_URL
        self.session_manager = SessionManager(CLAUDE_WORKSPACE, SESSION_TIMEOUT)
        self.claude = ClaudeCodeWrapper()
        self.ws = None
        # 消息队列：用于分发 WebSocket 消息
        self.event_queue = asyncio.Queue()
        self.api_responses = defaultdict(asyncio.Queue)
        # 递增的 echo ID
        self.echo_counter = 0
        # 消息合并缓冲区
        self.message_buffers: dict = {}  # user_id -> [events]
        self.message_timers: dict = {}  # user_id -> asyncio.Task
        # 定时任务调度器
        self.scheduler = TaskScheduler(self)
        # 话题触发器（主动聊天）
        self.topic_trigger = TopicTrigger(self, CLAUDE_WORKSPACE, self.scheduler) if TOPIC_TRIGGER_ENABLED else None
        # 用户级锁：确保同一用户同一时间只有一个对话在进行
        self._user_locks: dict = {}  # user_id -> asyncio.Lock
        # 记忆更新锁：防止并发更新 MEMORY.md
        self._memory_update_lock = asyncio.Lock()
        # 触发器更新锁：防止并发更新 TRIGGERS.md
        self._trigger_update_lock = asyncio.Lock()
        self._schedule_update_lock = asyncio.Lock()
        # 记录每个用户最近发送的消息（用于去重）
        self._last_sent_messages: dict = {}  # user_id -> {"text": str, "time": datetime}
        # 用户配置管理器
        self.user_config_manager = UserConfigManager(CLAUDE_WORKSPACE)

    def get_user_lock(self, user_id: str) -> asyncio.Lock:
        """获取用户的异步锁"""
        if user_id not in self._user_locks:
            self._user_locks[user_id] = asyncio.Lock()
        return self._user_locks[user_id]

    def is_similar_to_last_message(self, user_id: str, new_text: str, threshold: float = 0.6) -> bool:
        """
        检查新消息是否和用户最近收到的消息太相似
        用于防止 context compaction 后重复发送类似消息

        Args:
            user_id: 用户 ID
            new_text: 新消息内容
            threshold: 相似度阈值（0-1），默认 0.6

        Returns:
            bool: True 表示太相似，应该跳过
        """
        if user_id not in self._last_sent_messages:
            return False

        last_msg = self._last_sent_messages[user_id]
        last_text = last_msg.get("text", "")
        last_time = last_msg.get("time")

        # 只检查最近 60 秒内的消息
        if last_time and (datetime.now() - last_time).total_seconds() > 60:
            return False

        # 简单的关键词相似度检查
        new_words = set(new_text.lower().replace("！", "").replace("。", "").replace("～", "").split())
        last_words = set(last_text.lower().replace("！", "").replace("。", "").replace("～", "").split())

        # 移除常见的无意义词
        stop_words = {"的", "了", "是", "在", "我", "你", "嗯", "哦", "呀", "哈", "吗", "呢", "吧"}
        new_words -= stop_words
        last_words -= stop_words

        if not new_words or not last_words:
            return False

        # 计算 Jaccard 相似度
        intersection = new_words & last_words
        union = new_words | last_words
        similarity = len(intersection) / len(union) if union else 0

        return similarity >= threshold

    def record_sent_message(self, user_id: str, text: str):
        """记录发送给用户的消息"""
        self._last_sent_messages[user_id] = {
            "text": text,
            "time": datetime.now()
        }

    def is_allowed(self, user_id: str) -> bool:
        """检查用户是否有权限"""
        if not ALLOWED_USERS:
            return True
        return user_id in ALLOWED_USERS

    # ========== 表情发送相关方法 ==========
    def parse_emoji_tag(self, response_text: str) -> tuple:
        """
        从回复中解析情绪标签并返回清理后的文本
        如果没有标签，自动使用情绪分析器检测

        Args:
            response_text: Claude 的原始回复

        Returns:
            tuple: (清理后的文本, 情绪标签或None)
        """
        if not response_text:
            return response_text, None

        match = re.search(EMOJI_TAG_PATTERN_IGNORE_CASE, response_text)
        if match:
            emoji_tag = match.group(1)
            # 移除标签（大小写不敏感）
            clean_text = re.sub(EMOJI_TAG_PATTERN_IGNORE_CASE, '', response_text).strip()
            return clean_text, emoji_tag

        # 没有找到标签，使用情绪分析器自动检测
        suggested_emotion, confidence = get_emoji_suggestion(response_text)
        if suggested_emotion and confidence >= 0.6:
            print(f"🎨 情绪分析器检测到情绪: {suggested_emotion} (置信度: {confidence:.2f})")
            return response_text, suggested_emotion

        return response_text, None

    def get_emoji_path(self, emoji_tag: str, working_dir: str) -> Optional[str]:
        """
        根据情绪标签获取表情图片路径

        Args:
            emoji_tag: 情绪标签（如 "开心"、"沮丧"）
            working_dir: 用户工作目录

        Returns:
            str: 表情图片路径，未找到返回 None
        """
        # 构建 emojis 目录路径
        emoji_dir = os.path.join(working_dir, EMOJI_DIR_NAME)

        if not os.path.exists(emoji_dir):
            print(f"⚠️ 表情目录不存在: {emoji_dir}")
            return None

        # 查找对应的表情文件
        if emoji_tag in EMOJI_MAPPING:
            emoji_files = EMOJI_MAPPING[emoji_tag]
            # 如果有多个变体，随机选择一个
            selected = random.choice(emoji_files)
            emoji_path = os.path.join(emoji_dir, selected)
            if os.path.exists(emoji_path):
                return emoji_path

        # 尝试直接匹配文件名
        direct_match = os.path.join(emoji_dir, f"{emoji_tag}.png")
        if os.path.exists(direct_match):
            return direct_match

        print(f"⚠️ 未找到情绪 '{emoji_tag}' 对应的表情")
        return None

    def should_send_emoji(self) -> bool:
        """
        根据配置概率决定是否发送表情

        Returns:
            bool: 是否发送表情
        """
        if not EMOJI_ENABLED:
            return False
        return random.random() < EMOJI_PROBABILITY

    def _update_emotion_state(self, working_dir: str, emotion: str, reason: str = ""):
        """
        更新情绪状态（保持情绪连续性）

        Args:
            working_dir: 用户工作目录
            emotion: 情绪标签
            reason: 情绪原因
        """
        try:
            manager = EmotionStateManager(working_dir)
            manager.update_from_emotion(emotion, reason)
        except Exception as e:
            print(f"⚠️ 更新情绪状态失败: {e}")

    def get_emotion_state_prompt(self, working_dir: str) -> str:
        """
        获取情绪状态提示词（注入到系统提示词）

        Args:
            working_dir: 用户工作目录

        Returns:
            情绪状态描述文本
        """
        try:
            manager = EmotionStateManager(working_dir)
            return manager.get_system_prompt_addition()
        except Exception as e:
            print(f"⚠️ 获取情绪状态失败: {e}")
            return ""

    async def send_local_emoji(self, user_id: str, emoji_path: str, is_group: bool = False) -> bool:
        """
        发送本地表情图片

        Args:
            user_id: 用户 QQ 号或群号
            emoji_path: 表情图片本地路径
            is_group: 是否为群消息

        Returns:
            bool: 是否发送成功
        """
        import base64

        try:
            # 读取图片文件
            with open(emoji_path, "rb") as f:
                image_data = f.read()

            # 转为 base64
            base64_str = base64.b64encode(image_data).decode("utf-8")

            # 构建图片消息
            message = [{"type": "image", "data": {"file": f"base64://{base64_str}"}}]

            if is_group:
                result = await self.send_api("send_group_msg", {
                    "group_id": int(user_id),
                    "message": message
                })
            else:
                result = await self.send_api("send_private_msg", {
                    "user_id": int(user_id),
                    "message": message
                })

            if result.get("status") == "ok" or result.get("retcode") == 0:
                print(f"✅ 表情发送成功: {os.path.basename(emoji_path)}")
                return True
            else:
                print(f"❌ 表情发送失败: {result}")
                return False

        except Exception as e:
            print(f"❌ 发送表情错误: {e}")
            return False


    async def download_image(self, url: str, save_dir: str) -> str:
        """下载图片到本地

        Args:
            url: 图片 URL
            save_dir: 保存目录

        Returns:
            str: 本地文件路径
        """
        import httpx
        import uuid
        from datetime import datetime
        import base64

        try:
            image_data = None
            ext = "jpg"  # 默认扩展名

            # 1. 检查是否为 base64 数据
            if url.startswith("base64://"):
                print(f"📥 使用 Base64 数据下载图片...")
                base64_str = url[9:]
                image_data = base64.b64decode(base64_str)

            # 2. 检查是否为 data:image/ 格式
            elif url.startswith("data:image/"):
                print(f"📥 使用 Data URL 下载图片...")
                try:
                    header, data = url.split(",", 1)
                    mime_part = header.split(":")[1].split(";")[0]
                    ext = mime_part.split("/")[1] if "/" in mime_part else "jpg"
                    if ext == "jpeg":
                        ext = "jpg"
                    image_data = base64.b64decode(data)
                except Exception as e:
                    raise ValueError(f"Data URL 解析失败: {e}")

            # 3. 检查是否为 http/https URL
            elif url.startswith("http://") or url.startswith("https://"):
                print(f"📥 从 HTTP URL 下载图片...")
                async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
                    response = await client.get(url)
                    response.raise_for_status()
                    image_data = response.content

                    # 从 Content-Type 推断扩展名
                    content_type = response.headers.get("content-type", "")
                    if "png" in content_type:
                        ext = "png"
                    elif "gif" in content_type:
                        ext = "gif"
                    elif "webp" in content_type:
                        ext = "webp"

            # 4. 检查是否为 file:// 本地路径
            elif url.startswith("file://"):
                local_path = url[7:]
                print(f"📥 读取本地图片: {local_path}")
                if os.path.exists(local_path):
                    with open(local_path, "rb") as f:
                        image_data = f.read()
                    # 推断扩展名
                    if local_path.lower().endswith(".png"):
                        ext = "png"
                    elif local_path.lower().endswith(".gif"):
                        ext = "gif"
                    elif local_path.lower().endswith(".webp"):
                        ext = "webp"
                else:
                    raise FileNotFoundError(f"本地文件不存在: {local_path}")

            else:
                # 5. 无法识别的格式，尝试作为 URL 下载
                print(f"⚠️ 未知的 URL 格式，尝试直接下载: {url[:50]}...")
                async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
                    response = await client.get(url)
                    response.raise_for_status()
                    image_data = response.content

            # 保存图片
            if image_data:
                # 创建 images 目录
                images_dir = os.path.join(save_dir, "received_images")
                os.makedirs(images_dir, exist_ok=True)

                # 生成文件名
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                filename = f"{timestamp}_{uuid.uuid4().hex[:8]}.{ext}"
                save_path = os.path.join(images_dir, filename)

                # 保存文件
                with open(save_path, "wb") as f:
                    f.write(image_data)

                print(f"📥 图片已保存: {save_path} ({len(image_data)} bytes)")
                return save_path
            else:
                raise ValueError("无法获取图片数据")

        except Exception as e:
            print(f"❌ 下载图片失败: {e}")
            import traceback
            traceback.print_exc()
            return None

    async def download_file(self, url: str, filename: str, save_dir: str, message_data: dict = None) -> str:
        """下载文件到本地

        Args:
            url: 文件 URL 或文件标识
            filename: 文件名（可能是默认值，会尝试从 API 获取真实文件名）
            save_dir: 保存目录
            message_data: 完整的消息数据（用于获取文件 ID 等）

        Returns:
            str: 本地文件路径
        """
        import httpx
        import base64

        try:
            file_data = None
            actual_filename = filename  # 使用传入的文件名作为默认值

            # 1. 检查是否为 base64 数据
            if url.startswith("base64://"):
                print(f"📥 使用 Base64 数据下载文件...")
                base64_str = url[9:]  # 移除 "base64://" 前缀
                file_data = base64.b64decode(base64_str)

            # 2. 检查是否为 http/https URL
            elif url.startswith("http://") or url.startswith("https://"):
                print(f"📥 从 HTTP URL 下载文件...")
                async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
                    response = await client.get(url)
                    response.raise_for_status()
                    file_data = response.content

            # 3. 检查是否为 file:// 本地路径（Napcat 可能在同一机器）
            elif url.startswith("file://"):
                local_path = url[7:]  # 移除 "file://" 前缀
                print(f"📥 读取本地文件: {local_path}")
                if os.path.exists(local_path):
                    with open(local_path, "rb") as f:
                        file_data = f.read()
                else:
                    raise FileNotFoundError(f"本地文件不存在: {local_path}")

            # 4. 尝试使用 Napcat API 获取文件（通过 get_file API）
            elif message_data:
                print(f"📥 尝试通过 Napcat API 获取文件...")
                # 从消息数据中提取文件信息
                file_id = message_data.get("file_id") or message_data.get("file")

                if file_id:
                    # 调用 get_file API 获取下载 URL
                    api_result = await self.send_api("get_file", {
                        "file_id": file_id
                    }, timeout=30)

                    print(f"📋 API 响应: {api_result}")

                    if api_result.get("status") == "ok" or api_result.get("retcode") == 0:
                        data = api_result.get("data", {})

                        # 从 API 响应获取真实文件名
                        if data.get("file_name"):
                            actual_filename = data.get("file_name")
                            print(f"📄 真实文件名: {actual_filename}")

                        # 尝试方式 1: 获取 url 字段
                        download_url = data.get("url")
                        if download_url and (download_url.startswith("http://") or download_url.startswith("https://")):
                            print(f"📥 从 API 返回的 URL 下载...")
                            async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
                                response = await client.get(download_url)
                                response.raise_for_status()
                                file_data = response.content

                        # 尝试方式 2: 获取 file 字段（本地路径），通过 Napcat HTTP 服务器下载
                        if not file_data and data.get("file"):
                            file_path = data.get("file")
                            print(f"📥 尝试通过 Napcat HTTP 下载本地文件: {file_path}")
                            # Napcat 通常在 3000 端口提供 HTTP 文件服务
                            # 或者使用 /tmp/napcat 路径映射
                            napcat_http_url = f"http://localhost:3000{file_path}"
                            try:
                                async with httpx.AsyncClient(timeout=60) as client:
                                    response = await client.get(napcat_http_url)
                                    if response.status_code == 200:
                                        file_data = response.content
                                        print(f"✅ 通过 HTTP 下载成功")
                            except Exception as e:
                                print(f"⚠️ HTTP 下载失败: {e}")

                        # 尝试方式 3: 检查是否有 base64 字段
                        if not file_data and data.get("base64"):
                            print(f"📥 使用 API 返回的 Base64 数据...")
                            file_data = base64.b64decode(data.get("base64"))

                        # 尝试方式 4: 检查本地路径是否可访问（如果 Napcat 和 bot 在同一环境）
                        if not file_data and data.get("file"):
                            local_path = data.get("file")
                            # 动态获取 Napcat Docker 卷映射路径
                            docker_qq_volumes = []
                            try:
                                import subprocess
                                result = subprocess.run(
                                    ["docker", "inspect", "napcat", "--format", "{{range .Mounts}}{{if eq .Destination \"/app/.config/QQ\"}}{{.Source}}{{end}}{{end}}"],
                                    capture_output=True, text=True, timeout=5
                                )
                                if result.returncode == 0 and result.stdout.strip():
                                    docker_qq_volumes.append(result.stdout.strip())
                            except Exception:
                                pass

                            # 常见的 Napcat Docker 卷映射路径
                            possible_paths = [local_path]
                            # 动态获取的路径
                            for vol in docker_qq_volumes:
                                possible_paths.append(local_path.replace("/app/.config/QQ", vol))
                            # 已知的旧 volume 路径（向后兼容）
                            possible_paths.extend([
                                local_path.replace("/app/.config/QQ", "/var/lib/docker/volumes/66895982fd6817e97f9df0721dc21fc04db0112225c7ad1f35a4eb00c355811f/_data"),
                                local_path.replace("/app/.config/QQ", "/var/lib/docker/volumes/56494a765c8777701b19c927884117f888c8f15d5f9717f086d5874d2cc94c26/_data"),
                                f"/root/napcat{local_path}",
                                f"/tmp/napcat{local_path}",
                                local_path.replace("/app/", "/root/napcat/"),
                                local_path.replace("/app/.config/QQ", "/root/napcat/data"),
                            ])
                            for try_path in possible_paths:
                                print(f"🔍 尝试路径: {try_path}")
                                if os.path.exists(try_path):
                                    print(f"📥 从本地路径读取: {try_path}")
                                    with open(try_path, "rb") as f:
                                        file_data = f.read()
                                    break

                if not file_data:
                    raise ValueError(f"无法通过 API 获取文件数据，请检查 Napcat 文件服务配置")

            else:
                # 5. 无法识别的 URL 格式
                raise ValueError(f"不支持的 URL 格式: {url[:50]}... (需要 http/https/base64/file 协议)")

            # 保存文件
            if file_data:
                # 创建 files 目录
                files_dir = os.path.join(save_dir, "received_files")
                os.makedirs(files_dir, exist_ok=True)

                # 安全的文件名（使用 actual_filename 而不是传入的 filename）
                safe_filename = "".join(c for c in actual_filename if c.isalnum() or c in "._-()（） ")
                if not safe_filename:
                    safe_filename = "unknown_file"

                save_path = os.path.join(files_dir, safe_filename)

                # 如果文件已存在，添加时间戳
                if os.path.exists(save_path):
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    name, ext = os.path.splitext(safe_filename)
                    save_path = os.path.join(files_dir, f"{name}_{timestamp}{ext}")

                # 保存文件
                with open(save_path, "wb") as f:
                    f.write(file_data)

                print(f"📥 文件已保存: {save_path} ({len(file_data)} bytes)")
                return save_path
            else:
                raise ValueError("无法获取文件数据")

        except Exception as e:
            print(f"❌ 下载文件失败: {e}")
            import traceback
            traceback.print_exc()
            return None

    async def send_api(self, action: str, params: dict = None, timeout: float = 30.0) -> dict:
        """发送 API 请求并等待响应"""
        if params is None:
            params = {}

        # 使用唯一的 echo ID 避免冲突
        self.echo_counter += 1
        echo_id = f"{action}_{self.echo_counter}"

        payload = {
            "action": action,
            "params": params,
            "echo": echo_id
        }

        try:
            await self.ws.send(json.dumps(payload))
        except Exception as e:
            print(f"❌ WebSocket 发送失败: {e}")
            return {"status": "failed", "error": str(e)}

        # 等待响应（从对应的队列中获取）
        try:
            response = await asyncio.wait_for(
                self.api_responses[echo_id].get(),
                timeout=timeout
            )
            return response
        except asyncio.TimeoutError:
            print(f"⚠️ API 请求超时: {action}")
            return {"status": "failed", "error": "timeout"}
        except Exception as e:
            print(f"❌ API 请求异常: {e}")
            return {"status": "failed", "error": str(e)}

    async def send_api_with_retry(self, action: str, params: dict = None, timeout: float = 30.0, max_retries: int = 3) -> dict:
        """
        发送 API 请求并等待响应（带重试）

        适用于关键操作，如发送消息
        """
        last_error = None

        for attempt in range(max_retries):
            result = await self.send_api(action, params, timeout)

            if result.get("status") != "failed":
                return result

            last_error = result.get("error", "unknown")

            if attempt < max_retries - 1:
                # 非超时错误不重试
                if last_error != "timeout":
                    break

                wait_time = 1 * (attempt + 1)  # 1s, 2s, 3s
                print(f"🔄 API 请求失败，{wait_time}秒后重试 ({attempt + 1}/{max_retries}): {action}")
                await asyncio.sleep(wait_time)

        return {"status": "failed", "error": f"重试 {max_retries} 次后仍失败: {last_error}"}

    async def get_reply_content(self, message_id: str) -> str:
        """通过消息 ID 获取被引用消息的内容"""
        try:
            response = await self.send_api("get_msg", {"message_id": message_id}, timeout=10.0)
            if response.get("status") == "ok":
                data = response.get("data", {})
                # 提取消息文本
                content = data.get("raw_message", "") or data.get("message", "")
                if content:
                    print(f"📖 获取到引用消息内容: {content[:50]}...")
                    return content
            print(f"⚠️ 获取引用消息内容失败: {response}")
            return ""
        except Exception as e:
            print(f"❌ 获取引用消息内容出错: {e}")
            return ""

    async def send_input_status(self, user_id: str, is_group: bool = False, event_type: int = 1):
        """设置输入状态（正在输入中/停止输入）

        Args:
            user_id: 对方的 QQ 号
            is_group: 是否为群消息
            event_type: 1=正在输入, 0=取消输入
        """
        if not TYPING_STATUS_ENABLED:
            return {"status": "ok", "message": "输入状态功能已关闭"}

        # 构造参数：私聊用 user_id，群聊用 group_id
        params = {
            "user_id": 0 if is_group else int(user_id),
            "event_type": event_type
        }
        if is_group:
            params["group_id"] = int(user_id)

        return await self.send_api("set_input_status", params, timeout=10.0)

    async def keep_typing_status(self, user_id: str, is_group: bool = False, stop_event: asyncio.Event = None):
        """持续发送输入状态，直到 stop_event 被设置

        QQ 客户端的"正在输入中"提示只显示几秒，需要定期刷新
        """
        if not TYPING_STATUS_ENABLED:
            return

        while stop_event is None or not stop_event.is_set():
            await self.send_input_status(user_id, is_group=is_group, event_type=1)
            await asyncio.sleep(3)  # 每3秒刷新一次

    async def send_private_msg(self, user_id: str, message: str, split_by_empty_line: bool = False, per_message_delays: list = None):
        """发送私聊消息"""
        import uuid
        call_id = str(uuid.uuid4())[:8]  # 唯一标识这次调用
        print(f"🔵 [{call_id}] send_private_msg 被调用, 消息长度: {len(message)}")

        if split_by_empty_line:
            # 按空行拆分，模拟真人逐条发送
            parts = re.split(r'\n\s*\n', message)
            parts = [p.strip() for p in parts if p.strip()]
        else:
            parts = [message]

        for idx, part in enumerate(parts):
            # 分段发送超长消息
            while len(part) > MAX_MESSAGE_LENGTH:
                chunk = part[:MAX_MESSAGE_LENGTH]
                part = part[MAX_MESSAGE_LENGTH:]
                result = await self.send_api_with_retry("send_private_msg", {
                    "user_id": int(user_id),
                    "message": chunk
                })
                if result.get("status") == "failed":
                    print(f"⚠️ 发送私聊消息失败: {result.get('error', 'unknown')}")
                await asyncio.sleep(0.3)

            if part:
                result = await self.send_api_with_retry("send_private_msg", {
                    "user_id": int(user_id),
                    "message": part
                })
                # 只打印一次日志
                print(f"📤 [{call_id}-{idx}] API响应: status={result.get('status')}, retcode={result.get('retcode')}")
                # 使用智能分条延迟替代固定延迟
                if len(parts) > 1 and idx < len(parts) - 1:
                    if per_message_delays and idx < len(per_message_delays):
                        delay = per_message_delays[idx]
                    else:
                        delay = calculate_per_message_delay(part)
                    print(f"   ⏳ 分条延迟: {delay}s")
                    await asyncio.sleep(delay)

    async def send_group_msg(self, group_id: str, message: str, split_by_empty_line: bool = False, per_message_delays: list = None):
        """发送群消息"""
        if split_by_empty_line:
            # 按空行拆分，模拟真人逐条发送
            parts = re.split(r'\n\s*\n', message)
            parts = [p.strip() for p in parts if p.strip()]
        else:
            parts = [message]

        for idx, part in enumerate(parts):
            # 分段发送超长消息
            while len(part) > MAX_MESSAGE_LENGTH:
                chunk = part[:MAX_MESSAGE_LENGTH]
                part = part[MAX_MESSAGE_LENGTH:]
                await self.send_api_with_retry("send_group_msg", {
                    "group_id": int(group_id),
                    "message": chunk
                })
                await asyncio.sleep(0.3)

            if part:
                await self.send_api_with_retry("send_group_msg", {
                    "group_id": int(group_id),
                    "message": part
                })
                # 使用智能分条延迟替代固定延迟
                if len(parts) > 1 and idx < len(parts) - 1:
                    if per_message_delays and idx < len(per_message_delays):
                        delay = per_message_delays[idx]
                    else:
                        delay = calculate_per_message_delay(part)
                    print(f"   ⏳ 分条延迟: {delay}s")
                    await asyncio.sleep(delay)

    async def send_image(self, user_id: str, image_url: str, is_group: bool = False, workspace_dir: str = None):
        """发送图片消息

        Args:
            user_id: 用户 QQ 号
            image_url: 图片 URL（可以是 http URL 或 data:image/ base64 URL）
            is_group: 是否为群消息
            workspace_dir: 用户工作目录，用于保存图片
        """
        import httpx
        import uuid
        import base64
        from datetime import datetime

        try:
            base64_str = None
            image_data = None
            ext = "jpg"

            # 检查是否为 base64 data URL
            if image_url.startswith("data:image/"):
                # 解析 data URL: data:image/jpeg;base64,xxxxx
                try:
                    header, data = image_url.split(",", 1)
                    # 提取 MIME 类型
                    mime_part = header.split(":")[1].split(";")[0]
                    ext = mime_part.split("/")[1] if "/" in mime_part else "jpg"
                    if ext == "jpeg":
                        ext = "jpg"

                    base64_str = data
                    image_data = base64.b64decode(data)
                    print(f"📥 使用 Base64 图片数据 ({len(image_data)} bytes)")
                except Exception as e:
                    print(f"❌ Base64 解析失败: {e}")
                    raise
            else:
                # 普通 URL，下载图片
                async with httpx.AsyncClient(timeout=30) as client:
                    response = await client.get(image_url)
                    response.raise_for_status()
                    image_data = response.content
                    base64_str = base64.b64encode(image_data).decode("utf-8")
                    print(f"📥 图片已下载 ({len(image_data)} bytes)")

            # 保存图片到用户 workspace
            if workspace_dir and image_data:
                # 创建 images 目录
                images_dir = os.path.join(workspace_dir, "images")
                os.makedirs(images_dir, exist_ok=True)

                # 生成文件名（使用时间戳）
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                filename = f"{timestamp}_{uuid.uuid4().hex[:8]}.{ext}"
                save_path = os.path.join(images_dir, filename)

                with open(save_path, "wb") as f:
                    f.write(image_data)

                print(f"💾 图片已保存: {save_path}")

            # 发送 base64 图片（Napcat 在 Docker 中，无法访问 file:// 路径）
            message = [{"type": "image", "data": {"file": f"base64://{base64_str}"}}]

            if is_group:
                await self.send_api("send_group_msg", {
                    "group_id": int(user_id),
                    "message": message
                })
            else:
                await self.send_api("send_private_msg", {
                    "user_id": int(user_id),
                    "message": message
                })

            return True
        except Exception as e:
            print(f"❌ 发送图片失败: {e}")
            # 如果失败，不发送原始 data URL（太长），发送提示
            message = "图片生成失败，请重试"
            if is_group:
                await self.send_group_msg(user_id, message)
            else:
                await self.send_private_msg(user_id, message)
            return False

    async def send_file(self, user_id: str, file_path: str, is_group: bool = False) -> bool:
        """发送文件消息（使用 base64 编码，支持 Docker 环境）

        Args:
            user_id: 用户 QQ 号或群号
            file_path: 文件的绝对路径
            is_group: 是否为群消息

        Returns:
            bool: 是否发送成功
        """
        import os
        import base64

        try:
            # 检查文件是否存在
            if not os.path.exists(file_path):
                print(f"❌ 文件不存在: {file_path}")
                return False

            # 获取文件名和大小
            filename = os.path.basename(file_path)
            file_size = os.path.getsize(file_path)

            print(f"📎 发送文件: {filename} ({file_size} bytes)")

            # 读取文件并编码为 base64
            with open(file_path, "rb") as f:
                file_data = f.read()

            base64_data = base64.b64encode(file_data).decode("utf-8")

            # 使用 base64:// 协议发送文件
            # Napcat 支持 base64:// 协议
            file_url = f"base64://{base64_data}"

            # 构建消息
            message = [{
                "type": "file",
                "data": {
                    "file": file_url,
                    "name": filename
                }
            }]

            if is_group:
                result = await self.send_api("send_group_msg", {
                    "group_id": int(user_id),
                    "message": message
                }, timeout=60)
            else:
                result = await self.send_api("send_private_msg", {
                    "user_id": int(user_id),
                    "message": message
                }, timeout=60)

            # 检查发送结果
            if result.get("status") == "ok" or result.get("retcode") == 0:
                print(f"✅ 文件发送成功: {filename}")
                return True
            else:
                print(f"❌ 文件发送失败: {result}")
                return False

        except Exception as e:
            print(f"❌ 发送文件错误: {e}")
            import traceback
            traceback.print_exc()
            return False

    # 消息合并延迟（秒）
    MESSAGE_MERGE_DELAY = 5.0  # 纯文字消息
    MESSAGE_MERGE_DELAY_MEDIA = 20.0  # 图片/文件消息

    def _event_has_media(self, event: dict) -> bool:
        """检查事件是否包含图片或文件"""
        message_arr = event.get("message", [])
        if isinstance(message_arr, list):
            for seg in message_arr:
                if isinstance(seg, dict):
                    seg_type = seg.get("type", "")
                    if seg_type in ("image", "file"):
                        return True
        return False

    async def queue_message(self, event: dict, user_id: str, is_group: bool = False):
        """缓冲消息，等待可能的后续消息"""
        # 命令消息立即处理，不等待
        message = event.get("raw_message", "")
        if message.startswith("/"):
            await self.handle_message(event)
            return

        # 使用 user_id 或 group_id 作为缓冲区 key
        buffer_key = f"group_{event.get('group_id')}" if is_group else user_id

        # 初始化缓冲区
        if buffer_key not in self.message_buffers:
            self.message_buffers[buffer_key] = []

        # 追加消息
        self.message_buffers[buffer_key].append(event)

        # 检查是否包含图片/文件
        has_media = self._event_has_media(event)
        delay = self.MESSAGE_MERGE_DELAY_MEDIA if has_media else self.MESSAGE_MERGE_DELAY

        print(f"📝 缓冲消息 [{buffer_key}]: {message[:30] if message else '(媒体)'}... (共 {len(self.message_buffers[buffer_key])} 条, 等待 {delay}s)")

        # 取消旧计时器
        if buffer_key in self.message_timers:
            self.message_timers[buffer_key].cancel()

        # 创建新计时器（传入延迟时间）
        self.message_timers[buffer_key] = asyncio.create_task(
            self.process_buffered_messages(buffer_key, delay)
        )

    async def process_buffered_messages(self, buffer_key: str, delay: float = 5.0):
        """计时器到期后处理合并的消息"""
        try:
            await asyncio.sleep(delay)
        except asyncio.CancelledError:
            # 计时器被取消（有新消息到达）
            return

        # 取出缓冲区消息
        events = self.message_buffers.pop(buffer_key, [])
        self.message_timers.pop(buffer_key, None)

        if not events:
            return

        print(f"📤 处理合并消息 [{buffer_key}]: {len(events)} 条")

        # 如果只有一条消息，直接处理
        if len(events) == 1:
            await self.handle_message(events[0])
            return

        # 合并多条消息
        # 使用第一条消息作为基础，合并所有消息的 raw_message
        combined_event = events[0].copy()

        # 合并文本消息
        messages = []
        for e in events:
            msg = e.get("raw_message", "")
            if msg:
                messages.append(msg)

        # 用换行分隔多条消息
        combined_event["raw_message"] = "\n".join(messages)

        # 合并 message 数组（包含图片、文件等）
        if isinstance(events[0].get("message"), list):
            combined_message_array = []
            for e in events:
                if isinstance(e.get("message"), list):
                    combined_message_array.extend(e["message"])
            combined_event["message"] = combined_message_array

        print(f"📝 合并后消息: {combined_event.get('raw_message', '')[:50]}...")

        # 调用原来的处理逻辑
        await self.handle_message(combined_event)

    async def handle_event(self, event: dict):
        """处理事件"""
        try:
            post_type = event.get("post_type")
            print(f"🔍 处理事件: post_type={post_type}", flush=True)

            if post_type == "message":
                user_id = str(event.get("user_id"))
                is_group = event.get("message_type") == "group"
                await self.queue_message(event, user_id, is_group)
            elif post_type == "meta_event":
                if event.get("meta_event_type") == "lifecycle":
                    if event.get("sub_type") == "connect":
                        print(f"✅ 已连接到 Napcat (QQ: {event.get('self_id')})")
        except Exception as e:
            import traceback
            print(f"❌ handle_event 错误: {e}")
            traceback.print_exc()

    async def handle_message(self, event: dict):
        """处理消息"""
        message_type = event.get("message_type")
        user_id = str(event.get("user_id"))
        group_id = str(event.get("group_id", ""))  # 群号（群聊时使用）
        message = event.get("raw_message", "")

        # 提取消息内容（文本、图片、文件、引用）
        text_parts = []
        image_urls = []
        file_urls = []
        reply_info = None  # 引用消息信息

        if isinstance(event.get("message"), list):
            for seg in event["message"]:
                seg_type = seg.get("type")
                seg_data = seg.get("data", {})

                if seg_type == "text":
                    text_parts.append(seg_data.get("text", ""))
                elif seg_type == "reply":
                    # 解析引用消息 - napcat 只给 id，需要调用 API 获取内容
                    reply_message_id = seg_data.get("id") or seg_data.get("message_id")
                    if reply_message_id:
                        reply_info = {
                            "message_id": reply_message_id,
                            "content": ""  # 稍后通过 API 获取
                        }
                        print(f"💬 收到引用消息 ID: {reply_message_id}")
                elif seg_type == "image":
                    # 提取图片 URL
                    img_url = seg_data.get("url") or seg_data.get("file")
                    if img_url:
                        image_urls.append(img_url)
                        print(f"🖼️ 收到图片: {img_url[:50]}...")
                elif seg_type == "file":
                    # 提取文件 URL
                    file_url = seg_data.get("url") or seg_data.get("file")
                    file_name = seg_data.get("name", "未知文件")
                    if file_url:
                        # 保存完整的消息数据，用于 API 调用
                        file_urls.append({
                            "url": file_url,
                            "name": file_name,
                            "data": seg_data  # 包含 file_id 等信息
                        })
                        print(f"📎 收到文件: {file_name} (URL 类型: {'HTTP' if file_url.startswith('http') else '其他'})")
                elif seg_type in ("record", "voice"):
                    # 提取语音文件 URL
                    voice_url = seg_data.get("url") or seg_data.get("file")
                    voice_name = seg_data.get("name", f"voice_{len(file_urls)}.amr")
                    if voice_url:
                        file_urls.append({
                            "url": voice_url,
                            "name": voice_name,
                            "data": seg_data,
                            "is_voice": True  # 标记为语音文件
                        })
                        print(f"🎤 收到语音消息")

        message = "".join(text_parts).strip()

        # 获取用户工作目录
        session = self.session_manager.get_or_create(user_id)
        workspace_dir = session.working_dir

        # 处理图片：下载到本地
        downloaded_images = []
        if image_urls:
            print(f"📥 下载 {len(image_urls)} 张图片...")
            for img_url in image_urls:
                local_path = await self.download_image(img_url, workspace_dir)
                if local_path:
                    downloaded_images.append(local_path)

        # 处理文件：下载到本地
        downloaded_files = []
        if file_urls:
            print(f"📥 下载 {len(file_urls)} 个文件...")
            for file_info in file_urls:
                local_path = await self.download_file(
                    file_info["url"],
                    file_info["name"],
                    workspace_dir,
                    message_data=file_info.get("data")  # 传递完整消息数据
                )
                if local_path:
                    downloaded_files.append(local_path)

        # 处理引用消息：通过 API 获取被引用消息的内容
        if reply_info and reply_info.get("message_id"):
            reply_content = await self.get_reply_content(reply_info["message_id"])
            reply_info["content"] = reply_content

        # 构建包含文件信息的消息
        file_info_parts = []
        # 分离语音文件和普通文件
        voice_files = [f for f in downloaded_files if f.endswith(('.amr', '.wav', '.pcm'))]
        other_files = [f for f in downloaded_files if not f.endswith(('.amr', '.wav', '.pcm'))]

        if downloaded_images:
            file_info_parts.append(f"\n\n[用户发送了 {len(downloaded_images)} 张图片，已保存到:]")
            for img_path in downloaded_images:
                file_info_parts.append(f"  图片路径: {img_path}")
            file_info_parts.append("请使用 Read 工具读取图片，或使用图片分析工具分析图片内容。")

        if voice_files:
            file_info_parts.append(f"\n\n[用户发送了 {len(voice_files)} 条语音，已保存到:]")
            for voice_path in voice_files:
                file_info_parts.append(f"  语音路径: {voice_path}")
            file_info_parts.append("可以使用 qq_recognize_speech 工具识别语音内容（如用户要求识别语音）。")

        if other_files:
            file_info_parts.append(f"\n\n[用户发送了 {len(other_files)} 个文件，已保存到:]")
            for file_path in other_files:
                file_info_parts.append(f"  文件路径: {file_path}")
            file_info_parts.append("请使用 Read 工具读取文件内容。")

        # 添加引用消息信息
        if reply_info and reply_info.get("content"):
            file_info_parts.append(f"\n\n[用户引用了之前的消息: {reply_info['content']}]")

        # 合并消息
        if file_info_parts:
            message = message + "\n".join(file_info_parts)

        # 如果没有文本但有图片或文件，生成提示信息
        if not message:
            if downloaded_images or downloaded_files:
                message = "\n".join(file_info_parts)
            else:
                return  # 空消息，忽略

        # 权限检查
        if not self.is_allowed(user_id):
            print(f"⚠️ 用户 {user_id} 无权限")
            return

        print(f"📩 [{message_type}] {user_id}: {message[:50]}...", flush=True)

        # 标记用户已回复（用于主动聊天机制）
        from trigger_manager import TriggerManager
        trigger_manager = TriggerManager(workspace_dir)
        trigger_manager.set_user_replied()

        # 处理命令
        if message.startswith("/"):
            response = await self.handle_command(message, user_id)
            if response:
                # 命令响应也需要延迟（更短）
                delay = calculate_initial_delay(len(response))
                if delay > 2.0:
                    delay = 2.0  # 命令响应最多等2秒
                await asyncio.sleep(delay)
                if message_type == "private":
                    await self.send_private_msg(user_id, response)
                elif message_type == "group":
                    await self.send_group_msg(event.get("group_id"), response)
            return

        # 检测配置意图（用户说"别主动找我聊天"等）
        config_intent = self._detect_config_intent(message, user_id)
        if config_intent:
            _, _, intent_response = config_intent
            # 简短回复
            delay = calculate_initial_delay(len(intent_response))
            if delay > 1.5:
                delay = 1.5
            await asyncio.sleep(delay)
            if message_type == "private":
                await self.send_private_msg(user_id, intent_response)
            elif message_type == "group":
                await self.send_group_msg(event.get("group_id"), intent_response)
            return

        # 获取会话
        session = self.session_manager.get_or_create(user_id)
        print(f"🔧 会话: {session.session_id[:8]}...")

        # 显示"正在输入中"状态（持续刷新）
        is_group_msg = message_type == "group"
        target_id = group_id if is_group_msg else user_id
        typing_stop_event = asyncio.Event()
        typing_task = asyncio.create_task(
            self.keep_typing_status(target_id, is_group=is_group_msg, stop_event=typing_stop_event)
        )

        # 获取用户锁，防止定时任务和对话冲突
        user_lock = self.get_user_lock(user_id)

        # 执行 Claude Code
        print(f"🚀 调用 Claude Code...")
        is_group = message_type == "group"
        text_parts = []  # 收集 text 类型的输出
        final_result = None  # result 类型的最终输出
        claude_session_id = None
        in_tool_call = False  # 是否在工具调用中（工具调用期间不收集文字）
        tool_status_sent = False  # 是否已发送过工具状态消息

        async with user_lock:  # 获取用户锁，确保同一用户同一时间只有一个对话
            try:
                # 直接迭代异步生成器（不需要 create_task）
                async for output in self.claude.execute(message, session, is_group=is_group):
                    output_type = output.get('type', '')
                    content = output.get('content', '')

                    # 提取 Claude 会话 ID
                    if output_type in ['system', 'result'] and output.get('session_id'):
                        claude_session_id = output.get('session_id')

                    if output_type == 'text' and content and not in_tool_call:
                        # 只在非工具调用期间收集 text 输出
                        text_parts.append(content)
                        print(f"📄 收集 text: {len(content)} 字符")
                    elif output_type == 'result' and content:
                        # 最终结果，用它替换之前的 text 内容
                        final_result = content
                        print(f"🎯 收到 result: {len(content)} 字符")
                    elif output_type == 'tool':
                        # 工具调用时发送简短状态消息
                        in_tool_call = True  # 标记进入工具调用模式，不再收集文字
                        tool_name = output.get('name', 'unknown')
                        tool_input = output.get('input', {})

                        # 检查是否应该发送状态消息（使用用户配置）
                        tool_status_enabled = self.user_config_manager.get(user_id, "tool_status_enabled", True)
                        should_send_status = (
                            tool_status_enabled and
                            (not TOOL_STATUS_ONCE or not tool_status_sent)
                        )

                        if should_send_status:
                            # 随机选择更人性化的状态消息
                            human_status_messages = [
                                "💭 思考中...",
                                "🤔 想想...",
                                "⚡ 工作中...",
                                "💻 敲代码...",
                                "🔧 处理中...",
                                "📝 写东西...",
                                "🎯 忙着呢...",
                                "🌙 摸鱼中...",
                                "☕ 摸会儿鱼...",
                                "🧠 思考人生...",
                                "✨ 精力充沛中...",
                                "😴 有点困但还是在工作...",
                                "🎮 一边玩游戏一边干活...",
                                "📺 看剧摸鱼中...",
                            ]
                            status_msg = random.choice(human_status_messages)

                            # 发送状态消息
                            if status_msg:
                                print(f"📤 工具状态: {status_msg}")
                                target_id = str(event.get("group_id")) if is_group else user_id
                                if is_group:
                                    await self.send_group_msg(target_id, status_msg)
                                else:
                                    await self.send_private_msg(target_id, status_msg)
                                tool_status_sent = True  # 标记已发送
                    elif output_type == 'error':
                        text_parts.append(f"\n❌ 错误: {content}\n")
                    elif output_type == 'thinking':
                        # thinking 是内部思考过程，不发送给用户
                        pass
                    # 不再自动发送 type: image 的输出
                    # AI 读取用户图片时会返回 base64，这是用于分析的，不应发送
                    # AI 想发图片应该调用 qq_send_image MCP 工具

                # 最终响应只包含 AI 的实际回复
                # 工具调用状态消息已经在调用时单独发送了
                if final_result:
                    full_response = final_result
                else:
                    # 如果没有 result，使用收集的 text
                    full_response = ''.join(text_parts)

                # 保存 Claude 会话 ID
                if claude_session_id:
                    session.claude_session_id = claude_session_id
                    self.session_manager._save_sessions()
                    print(f"💾 保存会话: {claude_session_id[:8]}...")

                # 发送最终响应
                response_text = full_response.strip()

                # 检测 [NO_REPLY] 标记 - 如果不需要回复就跳过发送
                if response_text.strip() == "[NO_REPLY]" or response_text.startswith("[NO_REPLY]"):
                    print(f"🔇 检测到 [NO_REPLY]，跳过发送消息")
                    return

                # 检查是否和最近发送的消息太相似（防止 context compaction 后重复发送）
                if self.is_similar_to_last_message(user_id, response_text):
                    print(f"🔄 消息与最近发送的太相似，跳过（可能是 compaction 后的重复回复）")
                    return

                if not response_text:
                    response_text = "（无响应）"

                # 解析情绪标签（用于发送表情）
                clean_text, emoji_tag = self.parse_emoji_tag(response_text)
                print(f"📤 发送响应: {len(clean_text)} 字符, 情绪: {emoji_tag or '无'}")
                print(f"📝 响应内容预览: {clean_text[:100]}...")
                # 检查有多少空行
                empty_lines = len(re.findall(r'\n\s*\n', clean_text))
                print(f"📊 空行数量: {empty_lines}, 将拆分成 {empty_lines + 1} 部分")

                target_id = str(event.get("group_id")) if is_group else user_id

                # 先拆分消息，用于计算延迟
                split_parts = re.split(r'\n\s*\n', clean_text)
                split_parts = [p.strip() for p in split_parts if p.strip()]

                # 计算延迟信息
                delay_info = get_delay_info(split_parts)
                initial_delay = delay_info["initial"]
                per_message_delays = delay_info["per_message"]

                # 根据时间上下文调整延迟(深夜反应更慢)
                time_ctx = get_time_context()
                # 检查时间上下文功能是否启用
                if is_time_context_enabled():
                    initial_delay = time_adjust_delay(initial_delay)
                    # 深夜时每条消息之间也更慢
                    per_message_delays = [time_adjust_delay(d) * 0.8 for d in per_message_delays]

                print(f"⏱️ 时间段: {time_ctx.period}, 初始延迟: {initial_delay:.1f}s, 分条延迟: {[f'{d:.1f}s' for d in per_message_delays]}")

                # 等待初始延迟（模拟看到消息+思考+开始打字）
                await asyncio.sleep(initial_delay)

                if is_group:
                    await self.send_group_msg(target_id, clean_text, split_by_empty_line=True, per_message_delays=per_message_delays)
                else:
                    await self.send_private_msg(target_id, clean_text, split_by_empty_line=True, per_message_delays=per_message_delays)

                # 记录发送的消息（用于去重）
                self.record_sent_message(user_id, clean_text)

                # 随机发送表情
                if emoji_tag and emoji_tag not in ("无", "嗯") and self.should_send_emoji():
                    emoji_path = self.get_emoji_path(emoji_tag, session.working_dir)
                    if emoji_path:
                        await asyncio.sleep(0.3)  # 模拟真人
                        await self.send_local_emoji(target_id, emoji_path, is_group)
                        print(f"😊 发送表情: {emoji_tag}")

                # 更新情绪状态（保持情绪连续性）
                if emoji_tag and emoji_tag not in ("无", "嗯"):
                    self._update_emotion_state(session.working_dir, emoji_tag, message[:50])

                # 后台启动 sub-agent 更新记忆
                asyncio.create_task(self._update_memory_with_subagent(
                    session.working_dir,
                    message,
                    clean_text
                ))

                # 后台启动 sub-agent 更新触发器
                asyncio.create_task(self._update_triggers_with_subagent(
                    session.working_dir,
                    message,
                    clean_text
                ))

                # 后台启动 sub-agent 更新日程
                asyncio.create_task(self._update_schedule_with_subagent(
                    session.working_dir,
                    message,
                    clean_text
                ))

            except Exception as e:
                print(f"❌ 处理错误: {e}")
                error_msg = f"❌ 处理错误: {str(e)}"
                if message_type == "private":
                    await self.send_private_msg(user_id, error_msg)
                elif message_type == "group":
                    await self.send_group_msg(event.get("group_id"), error_msg)
            finally:
                # 停止输入状态刷新任务
                typing_stop_event.set()
                typing_task.cancel()
                try:
                    await typing_task
                except asyncio.CancelledError:
                    pass
                # 确保取消输入状态（无论成功还是失败）
                target_id_for_status = group_id if is_group else user_id
                await self.send_input_status(target_id_for_status, is_group=is_group, event_type=0)

    async def _update_memory_with_subagent(self, working_dir: str, user_msg: str, ai_response: str):
        """
        使用 sub-agent 更新 MEMORY.md

        在后台运行，不阻塞主对话
        使用全局锁防止并发更新
        """
        # 使用锁防止多个 sub-agent 同时更新 MEMORY.md
        async with self._memory_update_lock:
            try:
                # 构造 sub-agent 的提示
                prompt = f"""你是一个记忆管理助手。你的任务是根据对话内容更新 MEMORY.md 文件。

## 对话记录

用户说：{user_msg}

AI 回复：{ai_response}

## 你的任务

1. 先读取 MEMORY.md 文件
2. 判断对话中是否有重要的新信息需要记录（如：名字、生日、喜好、重要事件）
3. 如果有，用 Edit 工具更新对应的部分：
   - 基本信息（名字、生日、职业/学校）→ 更新"基本信息"部分
   - 喜好（喜欢的食物、音乐、爱好）→ 更新"喜好"部分
   - 重要事件 → 添加到"重要的事"
   - 其他值得记住的事 → 添加到"我们的回忆"
4. 如果没有重要信息，什么都不做，直接结束

注意：不要重复记录已有的信息。

现在开始工作。"""

                # 调用 Claude Code 作为 sub-agent
                # 使用最小环境变量避免嵌套检测
                env = {
                    "PATH": os.environ.get("PATH", ""),
                    "HOME": os.environ.get("HOME", "/root"),
                    "USER": os.environ.get("USER", "root"),
                    "PWD": working_dir,
                    "TERM": "xterm",
                    "LANG": "en_US.UTF-8",
                }

                cmd = [
                    "claude",
                    "-p", prompt,
                    "--output-format", "stream-json",
                    "--verbose",
                    "--allowedTools", "Read,Edit,Write",
                ]

                print(f"🧠 启动记忆更新 sub-agent...")

                process = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    env=env,
                    cwd=working_dir
                )

                # 等待完成（超时 30 秒）
                try:
                    stdout, stderr = await asyncio.wait_for(
                        process.communicate(),
                        timeout=30
                    )
                    if process.returncode == 0:
                        print(f"✅ 记忆更新完成")
                    else:
                        print(f"⚠️ 记忆更新返回码: {process.returncode}")
                except asyncio.TimeoutError:
                    process.kill()
                    print(f"⚠️ 记忆更新超时，已取消")

            except Exception as e:
                print(f"❌ 记忆更新失败: {e}")

    async def _update_triggers_with_subagent(self, working_dir: str, user_msg: str, ai_response: str):
        """
        使用 sub-agent 更新 TRIGGERS.md

        sub-agent 会自己读取 TRIGGERS.md 进行去重检查，        """
        async with self._trigger_update_lock:
            try:
                from config import TOPIC_DEDUP_HOURS, TRIGGER_UPDATE_TIMEOUT

                now_str = datetime.now().strftime('%Y-%m-%dT%H:%M:%S')

                # 获取当前日期用于计算过期时间
                today = datetime.now().strftime('%Y-%m-%d')
                tomorrow = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')
                week_later = (datetime.now() + timedelta(days=7)).strftime('%Y-%m-%d')

                subagent_prompt = f"""分析对话并更新 TRIGGERS.md。

当前日期: {today}

对话:
用户: {user_msg}
AI: {ai_response}

任务:
1. 先用 Read 工具读取 TRIGGERS.md（如果存在）

2. 清理话题：
   - 删除过期的：话题带 @过期:YYYY-MM-DD 且日期已过的
   - 删除重复的：相似话题只保留一个（如"他明天练腿"和"他练腿练得怎么样"保留一个）
   - 清理已完成：[x] 标记的超过 10 条只保留最近的

3. ⚠️ 判断是否需要添加话题：
   - 用户说"提醒我xxx"、"一会儿提醒我" → 不加！这是定时提醒，已经用 qq_schedule_message 处理了
   - 用户提到计划（没说提醒）→ 可以加
   - 用户提到兴趣爱好 → 可以加

4. 如果要添加，用 Edit 工具：
   - "明天xxx" → 带过期时间 @过期:{tomorrow}
   - "下周xxx" → 带过期时间 @过期:{week_later}
   - 长期兴趣 → 标注（长期话题），不需要过期时间

格式:
- [ ] 他明天练腿日 @过期:{tomorrow} #计划
- [ ] 他最近在健身（长期话题） #兴趣

可选类型：#计划 #兴趣 #关心 #回忆

最多添加 1-2 个话题。如果没有合适话题或用户说的是"提醒我"，只做清理即可。"""

                env = {
                    "PATH": os.environ.get("PATH", ""),
                    "HOME": os.environ.get("HOME", "/root"),
                    "USER": os.environ.get("USER", "root"),
                    "PWD": working_dir,
                    "TERM": "xterm",
                    "LANG": "en_US.UTF-8",
                }

                cmd = ["claude", "-p", subagent_prompt, "--output-format", "stream-json", "--verbose", "--allowedTools", "Read,Edit"]

                print(f"🎯 启动触发器更新...")

                process = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    env=env,
                    cwd=working_dir
                )

                try:
                    stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=TRIGGER_UPDATE_TIMEOUT)
                    if process.returncode == 0:
                        print(f"✅ 触发器更新完成")
                    else:
                        print(f"⚠️ 触发器更新返回码: {process.returncode}")
                except asyncio.TimeoutError:
                    process.kill()
                    print(f"⚠️ 触发器更新超时")

            except Exception as e:
                print(f"❌ 触发器更新失败: {e}")

    async def _update_schedule_with_subagent(self, working_dir: str, user_msg: str, ai_response: str):
        """
        使用 sub-agent 更新 SCHEDULE.md

        sub-agent 会自己读取 SCHEDULE.md 进行去重检查，        """
        async with self._schedule_update_lock:
            try:
                now_str = datetime.now().strftime('%Y-%m-%dT%H:%M:%S')
                today = datetime.now().strftime('%Y-%m-%d')
                weekday_names = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
                weekday = weekday_names[datetime.now().weekday()]

                subagent_prompt = f"""分析对话并更新 SCHEDULE.md。

当前日期: {today} ({weekday})
当前时间: {datetime.now().strftime('%H:%M')}

对话:
用户: {user_msg}
AI: {ai_response}

任务:
1. 先用 Read 工具读取 SCHEDULE.md（如果存在）

2. 检测用户状态变化（重要！）：
   - "下课了"、"放学了"、"出来了" → 标记当前日程为完成 [x]
   - "做完了"、"完成了" → 标记对应待办为完成 [x]
   - "计划变了"、"不去了"、"取消了" → 删除对应日程
   - "提前走了"、"先走了" → 标记日程完成

3. 添加新日程：
   - 用户说"今天下午有课"、"明天要开会" → 添加到今日日程
   - 用户说"记得充值"、"待会儿要做xxx" → 添加到待办事项
   - 用户说"提醒我xxx" → 不加！这是定时提醒

4. 如果要更新，用 Edit 工具：
   - 今日日程格式: - [ ] 15:10 计算机组织与体系结构
   - 待办事项格式: - [ ] 充值澡卡
   - 完成格式: - [x] 15:10 计算机组织与体系结构

5. 清理：
   - 删除已过期的日程
   - 删除重复的日程

注意：
- 优先处理状态变化（下课了、做完了）
- 日程要带时间（如果有）
- 最多添加 1-2 条日程

如果没有需要更新的，什么都不做即可。"""

                env = {
                    "PATH": os.environ.get("PATH", ""),
                    "HOME": os.environ.get("HOME", "/root"),
                    "USER": os.environ.get("USER", "root"),
                    "PWD": working_dir,
                    "TERM": "xterm",
                    "LANG": "en_US.UTF-8",
                }

                cmd = ["claude", "-p", subagent_prompt, "--output-format", "stream-json", "--verbose", "--allowedTools", "Read,Edit"]

                print(f"📅 启动日程更新...")

                process = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    env=env,
                    cwd=working_dir
                )

                try:
                    stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
                    if process.returncode == 0:
                        print(f"✅ 日程更新完成")
                    else:
                        print(f"⚠️ 日程更新返回码: {process.returncode}")
                except asyncio.TimeoutError:
                    process.kill()
                    print(f"⚠️ 日程更新超时")

            except Exception as e:
                print(f"❌ 日程更新失败: {e}")

    async def handle_command(self, command: str, user_id: str) -> Optional[str]:
        """处理命令"""
        cmd = command.lower().strip()

        if cmd == "/reset":
            self.session_manager.reset(user_id)
            return "✅ 会话已重置，开始新对话"

        elif cmd == "/help":
            return """🤖 Claude Code Bot 帮助

命令:
/reset - 重置会话
/help - 显示帮助
/status - 查看状态
/soul - 查看/管理你的人格设定
/config - 查看功能开关状态
/config <功能> on/off - 开启/关闭功能
/typing - 测试「正在输入中」提示

直接发送消息即可与 Claude 对话。
Claude 可以帮你编写代码、处理文件、回答问题。

你可以让我帮你创建或修改 SOUL.md 来定制我的人格！"""

        elif cmd == "/status":
            session = self.session_manager.sessions.get(user_id)
            if session:
                return f"""📊 会话状态
会话 ID: {session.session_id[:8]}...
消息数: {session.message_count}
工作目录: {session.working_dir}"""
            return "暂无活跃会话"

        elif cmd == "/typing":
            # 测试输入状态 API
            result = await self.send_input_status(user_id, is_group=False, event_type=1)
            if result.get("status") == "ok":
                # 3秒后自动取消
                await asyncio.sleep(3)
                await self.send_input_status(user_id, is_group=False, event_type=0)
                return "✅ 输入状态测试成功！你应该看到「正在输入中」提示持续了3秒"
            return f"❌ 测试失败: {result}"

        elif cmd == "/soul":
            # 查看用户的 SOUL.md
            session = self.session_manager.get_or_create(user_id)
            soul_path = os.path.join(session.working_dir, "SOUL.md")

            if os.path.exists(soul_path):
                with open(soul_path, "r", encoding="utf-8") as f:
                    soul_content = f.read()
                return f"""🎭 你的专属人格设定

{soul_content}

---
💬 发送消息让我修改你的人格设定
📄 文件位置: SOUL.md"""
            else:
                return """🎭 你还没有设置专属人格

SOUL.md 是你的专属人格设定文件，可以定义：
- 我的性格和说话风格
- 我的专业领域
- 特殊的行为规则

💡 你可以这样让我创建：
「帮我创建一个 SOUL.md，设定你是一个幽默的程序员助手，喜欢说冷笑话」

或者直接说：「我想自定义你的人格」"""

        elif cmd.startswith("/config"):
            # 处理配置命令
            return self._handle_config_command(command, user_id)

        return None

    def _detect_config_intent(self, message: str, user_id: str) -> tuple:
        """
        检测用户消息中的配置意图

        Args:
            message: 用户消息
            user_id: 用户 ID

        返回: (config_key, new_value, response_message) 或 None
        """
        import re

        msg_lower = message.lower()

        # 用户配置键映射（大写配置键 -> 用户配置键）
        key_mapping = {
            "TOPIC_TRIGGER_ENABLED": "topic_trigger_enabled",
            "SCHEDULER_ENABLED": "scheduler_enabled",
            "TYPING_DELAY_ENABLED": "typing_delay_enabled",
            "EMOJI_ENABLED": "emoji_enabled",
        }

        # 意图模式: (正则模式, 配置键, 新值, 功能名)
        intent_patterns = [
            # 主动聊天相关
            (r"不要.*主动.*聊天|别.*主动.*找我|别.*主动.*聊|关闭.*主动|停.*主动", "TOPIC_TRIGGER_ENABLED", False, "主动聊天"),
            (r"开启.*主动|打开.*主动|允许.*主动|恢复.*主动", "TOPIC_TRIGGER_ENABLED", True, "主动聊天"),
            # 定时消息相关
            (r"不要.*定时|别.*定时.*提醒|关闭.*定时|停.*定时|不要.*提醒", "SCHEDULER_ENABLED", False, "定时消息"),
            (r"开启.*定时|打开.*定时|允许.*定时|恢复.*定时", "SCHEDULER_ENABLED", True, "定时消息"),
            # 打字延迟相关
            (r"不要.*打字.*延迟|别.*打字.*延迟|关闭.*打字.*延迟|真实.*打字", "TYPING_DELAY_ENABLED", False, "打字延迟"),
            (r"开启.*打字.*延迟|打开.*打字.*延迟|模拟.*打字", "TYPING_DELAY_ENABLED", True, "打字延迟"),
            # 表情相关
            (r"不要.*发.*表情|别.*发.*表情|关闭.*表情|不要.*表情包", "EMOJI_ENABLED", False, "表情发送"),
            (r"开启.*表情|打开.*表情|允许.*表情|恢复.*表情", "EMOJI_ENABLED", True, "表情发送"),
        ]

        for pattern, config_key, new_value, feature_name in intent_patterns:
            if re.search(pattern, msg_lower):
                # 使用用户配置获取当前值
                user_config_key = key_mapping.get(config_key, config_key.lower())
                current_value = self.user_config_manager.get(user_id, user_config_key, True)

                if current_value == new_value:
                    # 已经是目标状态
                    status = "已经是关闭状态" if not new_value else "已经是开启状态"
                    return (config_key, new_value, f"{feature_name}{status}啦")
                else:
                    # 执行用户配置更改
                    self.user_config_manager.set(user_id, user_config_key, new_value)
                    status = "已关闭" if not new_value else "已开启"
                    return (config_key, new_value, f"{feature_name}{status}")

        return None

    def _handle_config_command(self, command: str, user_id: str) -> str:
        """
        处理 /config 命令（用户级别）

        Args:
            command: 命令字符串
            user_id: 用户 ID

        用法:
        /config - 查看所有功能开关状态
        /config <功能名> - 查看指定功能状态
        /config <功能名> on/off - 开启/关闭功能
        /config help - 显示帮助
        """
        parts = command.strip().split()

        # 从 config_schema 导入映射（不再重复定义）
        # ALIAS_MAP, DISPLAY_NAMES, ALL_KEYS

        # /config help - 显示帮助
        if len(parts) == 2 and parts[1].lower() == "help":
            return """⚙️ 配置命令帮助

用法:
/config - 查看所有功能开关状态
/config <功能名> on/off - 开启/关闭功能
/config help - 显示此帮助

功能名（支持别名）:
• typing / delay / 打字 - 打字延迟模拟
• time / 时间 - 时间上下文感知
• emotion / 情绪 - 情绪状态连续性
• emoji / 表情 - 表情发送
• topic / trigger / 主动聊天 - 主动聊天触发器
• refill / 补充 - 话题自动补充
• scheduler / 定时 - 定时消息调度器

示例:
/config typing off - 关闭打字延迟
/config emoji on - 开启表情发送"""

        # /config <功能名> [on/off]
        if len(parts) >= 2:
            feature_name = parts[1].lower()

            # 查找配置项
            config_key = ALIAS_MAP.get(feature_name)
            if not config_key:
                return f"⚠️ 未知功能: {feature_name}\n\n可用功能: typing, time, emotion, emoji, topic, refill, scheduler"

            # 获取当前状态（用户配置）
            current_value = self.user_config_manager.get(user_id, config_key, True)

            if len(parts) == 2:
                # 只查看状态
                status = "✅ 开启" if current_value else "❌ 关闭"
                return f"⚙️ {DISPLAY_NAMES.get(config_key, config_key)}\n\n状态: {status}"

            elif len(parts) == 3:
                # 修改状态
                action = parts[2].lower()
                if action in ("on", "开", "开启", "true", "1"):
                    new_value = True
                elif action in ("off", "关", "关闭", "false", "0"):
                    new_value = False
                else:
                    return f"⚠️ 无效操作: {action}\n\n使用 on 开启，off 关闭"

                # 更新用户配置
                self.user_config_manager.set(user_id, config_key, new_value)

                status = "✅ 已开启" if new_value else "❌ 已关闭"
                return f"⚙️ {DISPLAY_NAMES.get(config_key, config_key)}\n\n{status}"

        # 显示所有功能状态（用户级别）
        status_lines = ["⚙️ 功能开关状态\n"]
        user_config = self.user_config_manager.get_all(user_id)
        for feature in ALL_KEYS:
            value = user_config.get(feature, True)
            status = "✅" if value else "❌"
            name = DISPLAY_NAMES.get(feature, feature)
            # 标记用户自定义的配置
            is_custom = feature in self.user_config_manager._load_config(user_id)
            marker = " *" if is_custom else ""
            status_lines.append(f"{status} {name}{marker}")

        status_lines.append("\n* 标记表示用户自定义设置")
        status_lines.append("\n💡 发送 /config help 查看详细帮助")
        return "\n".join(status_lines)

    async def message_dispatcher(self):
        """后台任务：接收所有 WebSocket 消息并分发到对应队列"""
        while True:
            try:
                message = await self.ws.recv()
                data = json.loads(message)

                # 判断是 API 响应还是事件
                echo = data.get("echo")
                if echo:
                    # API 响应，放入对应的响应队列
                    await self.api_responses[echo].put(data)
                    # 清理已使用的队列
                    if echo in self.api_responses and self.api_responses[echo].empty():
                        pass  # 保留空队列，下次可能会用到
                else:
                    # 事件消息，放入事件队列
                    await self.event_queue.put(data)

            except json.JSONDecodeError:
                print(f"⚠️ 无法解析消息: {message[:100]}")
            except Exception as e:
                print(f"❌ 消息分发错误: {e}")
                await asyncio.sleep(0.1)

    async def event_processor(self):
        """后台任务：处理事件队列中的消息"""
        while True:
            try:
                event = await self.event_queue.get()
                # 检查 event 类型
                if not isinstance(event, dict):
                    print(f"⚠️ 收到非字典事件: type={type(event)}, value={str(event)[:100]}")
                    continue
                await self.handle_event(event)
            except Exception as e:
                import traceback
                print(f"❌ 事件处理错误: {e}")
                traceback.print_exc()
                await asyncio.sleep(0.1)

    async def run(self):
        """运行 Bot（带自动重连）"""
        print(f"🤖 Claude Code Bot 启动中...")
        print(f"📡 连接到: {self.ws_url}")
        print(f"📁 工作目录: {CLAUDE_WORKSPACE}")
        print(f"🔐 白名单: {ALLOWED_USERS if ALLOWED_USERS else '允许所有用户'}")

        # 重连配置
        max_retries = 10
        retry_delay = 5  # 初始重连延迟（秒）
        retry_count = 0

        while True:
            try:
                async with websockets.connect(
                    self.ws_url,
                    ping_interval=30,
                    ping_timeout=10,
                    close_timeout=5
                ) as ws:
                    self.ws = ws
                    retry_count = 0  # 重置重试计数
                    retry_delay = 5  # 重置延迟
                    print("✅ WebSocket 连接成功")

                    # 启动后台任务
                    dispatcher_task = asyncio.create_task(self.message_dispatcher())
                    processor_task = asyncio.create_task(self.event_processor())
                    scheduler_task = asyncio.create_task(self.scheduler.start_scheduler())

                    # 启动话题触发器（主动聊天）
                    tasks = [dispatcher_task, processor_task, scheduler_task]
                    if self.topic_trigger:
                        topic_task = asyncio.create_task(self.topic_trigger.start())
                        tasks.append(topic_task)
                        print("🎯 话题触发器已启用")

                    # 等待任务完成（实际上会一直运行）
                    await asyncio.gather(*tasks)

            except websockets.ConnectionClosed as e:
                print(f"⚠️ WebSocket 连接断开: code={e.code}, reason={e.reason}")
                retry_count += 1
                if retry_count > max_retries:
                    print(f"❌ 达到最大重试次数 ({max_retries})，退出")
                    raise

                print(f"🔄 {retry_delay}秒后尝试重连... (第 {retry_count}/{max_retries} 次)")
                await asyncio.sleep(retry_delay)
                # 指数退避，最大 60 秒
                retry_delay = min(retry_delay * 2, 60)

            except ConnectionRefusedError:
                print(f"❌ 无法连接到 Napcat ({self.ws_url})")
                retry_count += 1
                if retry_count > max_retries:
                    print(f"❌ 达到最大重试次数 ({max_retries})，退出")
                    raise

                print(f"🔄 {retry_delay}秒后尝试重连... (第 {retry_count}/{max_retries} 次)")
                await asyncio.sleep(retry_delay)
                retry_delay = min(retry_delay * 2, 60)

            except Exception as e:
                print(f"❌ 连接错误: {type(e).__name__}: {e}")
                retry_count += 1
                if retry_count > max_retries:
                    raise

                print(f"🔄 {retry_delay}秒后尝试重连... (第 {retry_count}/{max_retries} 次)")
                await asyncio.sleep(retry_delay)
                retry_delay = min(retry_delay * 2, 60)


def main():
    # 设置日志输出到用户目录
    log_file = setup_logging()
    print(f"📝 日志文件: {log_file}")

    bot = SimpleClaudeBot()

    try:
        asyncio.run(bot.run())
    except KeyboardInterrupt:
        print("\n👋 Bot 已停止")
    except Exception as e:
        print(f"❌ 运行错误: {e}")
        raise


if __name__ == "__main__":
    main()
