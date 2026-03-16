# -*- coding: utf-8 -*-
"""
QQ Bot MCP Server - 提供 QQ 相关的 MCP 工具
"""

import asyncio
import json
import os
import base64
import uuid
import time
from pathlib import Path
from typing import Any
from datetime import datetime

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

# 导入时间解析器和网易云 API
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from time_parser import parse_time_expression, format_time_remaining
from netease_api import search_song, get_lyric, get_song_url
from schedule_manager import ScheduleManager

# 创建 MCP 服务器
app = Server("qq-bot-tools")

# 配置
NAPCAT_WS_URL = os.environ.get("NAPCAT_WS_URL", "ws://localhost:3001")
NAPCAT_TOKEN = os.environ.get("NAPCAT_TOKEN", "")
WORKSPACE_BASE = os.environ.get("CLAUDE_WORKSPACE", "/root/qq-claude-bot/workspace")

# 全局状态（从环境变量获取当前用户）
current_user_id = os.environ.get("QQ_USER_ID", "")
current_is_group = os.environ.get("QQ_IS_GROUP", "false").lower() == "true"


def get_user_workspace(user_id: str) -> str:
    """获取用户工作目录"""
    return os.path.join(WORKSPACE_BASE, f"user_{user_id}")


def get_tasks_file_path() -> str:
    """获取任务文件路径"""
    return os.path.join(WORKSPACE_BASE, "scheduled_tasks.json")


def load_tasks() -> dict:
    """加载所有任务"""
    tasks_file = get_tasks_file_path()
    if not os.path.exists(tasks_file):
        return {}
    try:
        with open(tasks_file, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def save_tasks(tasks: dict):
    """保存所有任务"""
    tasks_file = get_tasks_file_path()
    os.makedirs(os.path.dirname(tasks_file), exist_ok=True)
    with open(tasks_file, 'w', encoding='utf-8') as f:
        json.dump(tasks, f, ensure_ascii=False, indent=2)


def create_scheduled_task(
    user_id: str,
    is_group: bool,
    prompt: str,
    trigger_time: float,
    working_dir: str,
    claude_session_id: str = ""
) -> dict:
    """创建定时任务并保存"""
    tasks = load_tasks()

    task_id = f"task_{uuid.uuid4().hex[:12]}"
    task = {
        "task_id": task_id,
        "user_id": user_id,
        "is_group": is_group,
        "prompt": prompt,
        "trigger_time": trigger_time,
        "working_dir": working_dir,
        "claude_session_id": claude_session_id,
        "status": "pending",
        "created_at": time.time()
    }

    tasks[task_id] = task
    save_tasks(tasks)

    return task


def get_user_tasks(user_id: str) -> list:
    """获取用户的待执行任务"""
    tasks = load_tasks()
    return [
        task for task in tasks.values()
        if task["user_id"] == user_id and task["status"] == "pending"
    ]


def cancel_user_task(task_id_prefix: str, user_id: str) -> bool:
    """取消用户的任务（支持短 ID）"""
    tasks = load_tasks()

    for task_id, task in tasks.items():
        if (task_id == task_id_prefix or task_id.startswith(task_id_prefix)):
            if task["user_id"] == user_id and task["status"] == "pending":
                task["status"] = "cancelled"
                save_tasks(tasks)
                return True

    return False


async def send_qq_message(user_id: str, message: str, is_group: bool = False) -> dict:
    """通过 WebSocket 发送 QQ 消息"""
    import websockets

    ws_url = f"{NAPCAT_WS_URL}?access_token={NAPCAT_TOKEN}"

    try:
        async with websockets.connect(ws_url) as ws:
            # 构建消息
            if is_group:
                action = "send_group_msg"
                params = {"group_id": int(user_id), "message": message}
            else:
                action = "send_private_msg"
                params = {"user_id": int(user_id), "message": message}

            payload = {
                "action": action,
                "params": params,
                "echo": "mcp_send_msg"
            }

            await ws.send(json.dumps(payload))

            # 等待响应（跳过心跳包等事件）
            while True:
                response = await asyncio.wait_for(ws.recv(), timeout=30)
                result = json.loads(response)
                if result.get("echo") == "mcp_send_msg":
                    return result
    except Exception as e:
        return {"status": "failed", "error": str(e)}


async def send_qq_file(user_id: str, file_path: str, is_group: bool = False) -> dict:
    """通过 WebSocket 发送 QQ 文件"""
    import websockets

    # 检查文件是否存在
    if not os.path.exists(file_path):
        return {"status": "failed", "error": f"文件不存在: {file_path}"}

    # 读取文件并编码
    with open(file_path, "rb") as f:
        file_data = f.read()

    filename = os.path.basename(file_path)
    base64_data = base64.b64encode(file_data).decode("utf-8")

    ws_url = f"{NAPCAT_WS_URL}?access_token={NAPCAT_TOKEN}"

    try:
        async with websockets.connect(ws_url, max_size=50 * 1024 * 1024) as ws:
            # 构建文件消息
            message = [{
                "type": "file",
                "data": {
                    "file": f"base64://{base64_data}",
                    "name": filename
                }
            }]

            if is_group:
                action = "send_group_msg"
                params = {"group_id": int(user_id), "message": message}
            else:
                action = "send_private_msg"
                params = {"user_id": int(user_id), "message": message}

            payload = {
                "action": action,
                "params": params,
                "echo": "mcp_send_file"
            }

            await ws.send(json.dumps(payload))

            # 等待响应（跳过心跳包等事件）
            while True:
                response = await asyncio.wait_for(ws.recv(), timeout=60)
                result = json.loads(response)
                # 检查是否是我们的 API 响应（有 echo 字段且匹配）
                if result.get("echo") == "mcp_send_file":
                    return result
                # 跳过心跳包、meta_event 等
    except Exception as e:
        return {"status": "failed", "error": str(e)}


async def send_qq_image(user_id: str, image_path: str, is_group: bool = False) -> dict:
    """通过 WebSocket 发送 QQ 图片"""
    import websockets

    # 检查文件是否存在
    if not os.path.exists(image_path):
        return {"status": "failed", "error": f"图片不存在: {image_path}"}

    # 读取图片并编码
    with open(image_path, "rb") as f:
        image_data = f.read()

    base64_data = base64.b64encode(image_data).decode("utf-8")

    ws_url = f"{NAPCAT_WS_URL}?access_token={NAPCAT_TOKEN}"

    try:
        async with websockets.connect(ws_url) as ws:
            # 构建图片消息
            message = [{
                "type": "image",
                "data": {
                    "file": f"base64://{base64_data}"
                }
            }]

            if is_group:
                action = "send_group_msg"
                params = {"group_id": int(user_id), "message": message}
            else:
                action = "send_private_msg"
                params = {"user_id": int(user_id), "message": message}

            payload = {
                "action": action,
                "params": params,
                "echo": "mcp_send_image"
            }

            await ws.send(json.dumps(payload))

            # 等待响应（跳过心跳包等事件）
            while True:
                response = await asyncio.wait_for(ws.recv(), timeout=30)
                result = json.loads(response)
                if result.get("echo") == "mcp_send_image":
                    return result
    except Exception as e:
        return {"status": "failed", "error": str(e)}


# 定义 MCP 工具
@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="qq_send_file",
            description="""发送文件到 QQ。

使用场景：
- 用户要求发送/导出文件
- 创建了文档、代码文件后需要发送给用户
- 用户要下载某个文件

注意：只能发送当前工作目录内的文件。""",
            inputSchema={
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "要发送的文件路径（相对路径或绝对路径）"
                    }
                },
                "required": ["file_path"]
            }
        ),
        Tool(
            name="qq_send_image",
            description="""发送图片到 QQ。

使用场景：
- 生成了图片后发送给用户
- 用户要查看某张图片

支持格式：PNG, JPG, JPEG, GIF""",
            inputSchema={
                "type": "object",
                "properties": {
                    "image_path": {
                        "type": "string",
                        "description": "要发送的图片路径"
                    }
                },
                "required": ["image_path"]
            }
        ),
        Tool(
            name="qq_send_message",
            description="""发送文本消息到 QQ。

使用场景：
- 需要单独发送一条消息（而非作为回复）
- 发送通知或提醒""",
            inputSchema={
                "type": "object",
                "properties": {
                    "message": {
                        "type": "string",
                        "description": "要发送的消息内容"
                    }
                },
                "required": ["message"]
            }
        ),
        Tool(
            name="qq_download_image",
            description="""从网络下载图片并发送到 QQ。

使用场景：
- 用户要求从某个网址下载图片
- 用户说"帮我下载这张图片"并提供了 URL
- 用户说"把网上的 xxx 图片发给我"

使用方法：
- 直接传入图片 URL，图片会自动下载并发送
- 支持常见图片格式：PNG, JPG, JPEG, GIF, WEBP

示例：
- qq_download_image(url="https://example.com/cat.jpg")
- qq_download_image(url="图片的完整URL")""",
            inputSchema={
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "图片的完整 URL（必须以 http:// 或 https:// 开头）"
                    }
                },
                "required": ["url"]
            }
        ),
        Tool(
            name="qq_schedule_message",
            description="""设置定时消息，在指定时间主动发送消息。

这是让 Bot 主动发消息的核心功能！

使用场景：
- 用户说"10分钟后提醒我..."
- 用户说"明天早上9点提醒我..."
- 用户说"下午3点告诉我..."
- 用户说"1小时后叫我..."

参数说明：
- time_expression: 时间表达式，支持中文自然语言
  - 相对时间: "10分钟后", "1小时后", "30秒后", "2天后"
  - 简写: "10分钟", "1小时"
  - 绝对时间: "明天早上9点", "下午3点", "今晚8点", "明天下午5点半"
- prompt: 到时间后要执行的操作/提醒内容
  - 简单提醒: "提醒用户喝水"
  - 复杂任务: "告诉用户今天的待办事项，并询问是否需要帮助"

示例：
- qq_schedule_message(time_expression="10分钟后", prompt="提醒用户喝水")
- qq_schedule_message(time_expression="明天早上9点", prompt="早安提醒，告诉用户今天天气不错")
- qq_schedule_message(time_expression="1小时后", prompt="提醒用户休息一下眼睛")""",
            inputSchema={
                "type": "object",
                "properties": {
                    "time_expression": {
                        "type": "string",
                        "description": "时间表达式，如 '10分钟后', '明天早上9点', '下午3点'"
                    },
                    "prompt": {
                        "type": "string",
                        "description": "到时间后要执行的操作/提醒内容"
                    }
                },
                "required": ["time_expression", "prompt"]
            }
        ),
        Tool(
            name="qq_list_scheduled_tasks",
            description="""查看当前用户的定时任务列表。

使用场景：
- 用户问"我设置了哪些提醒"
- 用户说"查看我的定时任务"
- 用户说"我有什么待办"

返回：任务列表，包含任务ID、触发时间、内容摘要""",
            inputSchema={
                "type": "object",
                "properties": {},
                "required": []
            }
        ),
        Tool(
            name="qq_cancel_scheduled_task",
            description="""取消定时任务。

使用场景：
- 用户说"取消刚才的提醒"
- 用户说"删除定时任务"
- 用户说"不用提醒了"

参数：
- task_id: 要取消的任务ID（可以是完整ID或前几位）

提示：先使用 qq_list_scheduled_tasks 查看任务列表获取 task_id""",
            inputSchema={
                "type": "object",
                "properties": {
                    "task_id": {
                        "type": "string",
                        "description": "要取消的任务ID（完整ID或前几位即可）"
                    }
                },
                "required": ["task_id"]
            }
        ),
        Tool(
            name="netease_search_song",
            description="""搜索网易云音乐歌曲。

使用场景：
- 用户想找某首歌
- 用户说"帮我搜一下xxx歌"
- 用户问某首歌的信息

返回：歌曲列表，包含歌名、歌手、专辑、链接""",
            inputSchema={
                "type": "object",
                "properties": {
                    "keyword": {
                        "type": "string",
                        "description": "搜索关键词（歌名、歌手等）"
                    },
                    "limit": {
                        "type": "integer",
                        "description": "返回数量，默认5",
                        "default": 5
                    }
                },
                "required": ["keyword"]
            }
        ),
        Tool(
            name="netease_get_lyric",
            description="""获取网易云音乐歌曲的歌词。

使用场景：
- 用户想知道某首歌的歌词
- 用户说"这首歌的歌词是什么"

需要先通过 netease_search_song 获取歌曲 ID""",
            inputSchema={
                "type": "object",
                "properties": {
                    "song_id": {
                        "type": "integer",
                        "description": "歌曲 ID（从搜索结果获取）"
                    }
                },
                "required": ["song_id"]
            }
        ),
        Tool(
            name="netease_get_song_url",
            description="""获取网易云音乐歌曲的播放链接。

使用场景：
- 用户想要某首歌的链接
- 用户说"给我这首歌的链接"

需要先通过 netease_search_song 获取歌曲 ID""",
            inputSchema={
                "type": "object",
                "properties": {
                    "song_id": {
                        "type": "integer",
                        "description": "歌曲 ID（从搜索结果获取）"
                    }
                },
                "required": ["song_id"]
            }
        ),
    ]


async def download_and_send_image(user_id: str, image_url: str, is_group: bool = False, workspace: str = "") -> dict:
    """从网络下载图片并发送到 QQ"""
    import httpx
    import uuid
    from datetime import datetime

    try:
        # 下载图片
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            response = await client.get(image_url)
            response.raise_for_status()

            # 从 URL 或 Content-Type 推断扩展名
            content_type = response.headers.get("content-type", "")
            if "png" in content_type:
                ext = "png"
            elif "gif" in content_type:
                ext = "gif"
            elif "webp" in content_type:
                ext = "webp"
            else:
                ext = "jpg"

            # 保存图片
            images_dir = os.path.join(workspace, "downloaded_images")
            os.makedirs(images_dir, exist_ok=True)

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{timestamp}_{uuid.uuid4().hex[:8]}.{ext}"
            save_path = os.path.join(images_dir, filename)

            with open(save_path, "wb") as f:
                f.write(response.content)

            print(f"📥 图片已下载: {save_path}")

            # 发送图片
            return await send_qq_image(user_id, save_path, is_group)

    except Exception as e:
        return {"status": "failed", "error": str(e)}


@app.call_tool()
async def call_tool(name: str, arguments: Any) -> list[TextContent]:
    """执行工具调用"""

    # 从环境变量获取当前用户信息（由 simple_bot.py 设置）
    user_id = os.environ.get("QQ_USER_ID", "")
    is_group = os.environ.get("QQ_IS_GROUP", "false").lower() == "true"
    workspace = os.environ.get("QQ_WORKSPACE", "")

    if not user_id:
        return [TextContent(type="text", text="错误：未设置当前用户 ID，无法发送消息")]

    if name == "qq_send_file":
        file_path = arguments.get("file_path", "")

        # 处理相对路径
        if not os.path.isabs(file_path):
            file_path = os.path.join(workspace, file_path)

        # 安全检查：确保文件在工作目录内
        if workspace and not os.path.abspath(file_path).startswith(workspace):
            return [TextContent(type="text", text=f"安全限制：只能发送工作目录内的文件")]

        result = await send_qq_file(user_id, file_path, is_group)

        # 调试：打印 Napcat 返回结果
        print(f"[DEBUG] qq_send_file result: {result}")

        # Napcat 返回格式: {"status": "ok", "retcode": 0, ...} 或 {"status": "failed", ...}
        # 处理各种格式：status 可能是 "ok" 或 "OK"，retcode 可能是 0 或 "0"
        status = result.get("status", "").lower()
        retcode = result.get("retcode")

        if status == "ok" or retcode == 0 or retcode == "0":
            return [TextContent(type="text", text=f"✅ 文件已发送: {os.path.basename(file_path)}")]
        else:
            return [TextContent(type="text", text=f"❌ 发送失败: {result}")]

    elif name == "qq_send_image":
        image_path = arguments.get("image_path", "")

        # 处理相对路径
        if not os.path.isabs(image_path):
            image_path = os.path.join(workspace, image_path)

        # 安全检查
        if workspace and not os.path.abspath(image_path).startswith(workspace):
            return [TextContent(type="text", text=f"安全限制：只能发送工作目录内的图片")]

        result = await send_qq_image(user_id, image_path, is_group)

        if result.get("status") == "ok" or result.get("retcode") == 0:
            return [TextContent(type="text", text=f"✅ 图片已发送")]
        else:
            return [TextContent(type="text", text=f"❌ 发送失败: {result.get('error', result)}")]

    elif name == "qq_send_message":
        message = arguments.get("message", "")
        result = await send_qq_message(user_id, message, is_group)

        if result.get("status") == "ok" or result.get("retcode") == 0:
            return [TextContent(type="text", text=f"✅ 消息已发送")]
        else:
            return [TextContent(type="text", text=f"❌ 发送失败: {result.get('error', result)}")]

    elif name == "qq_download_image":
        image_url = arguments.get("url", "")

        if not image_url.startswith(("http://", "https://")):
            return [TextContent(type="text", text="❌ 请提供有效的图片 URL（以 http:// 或 https:// 开头）")]

        result = await download_and_send_image(user_id, image_url, is_group, workspace)

        if result.get("status") == "ok" or result.get("retcode") == 0:
            return [TextContent(type="text", text=f"✅ 图片已下载并发送")]
        else:
            return [TextContent(type="text", text=f"❌ 下载/发送失败: {result.get('error', result)}")]

    elif name == "qq_schedule_message":
        time_expr = arguments.get("time_expression", "")
        prompt = arguments.get("prompt", "")

        if not time_expr or not prompt:
            return [TextContent(type="text", text="❌ 请提供时间表达式和提醒内容")]

        # 解析时间
        trigger_time = parse_time_expression(time_expr)
        if not trigger_time:
            return [TextContent(type="text", text=f"❌ 无法解析时间表达式: {time_expr}\n支持格式: '10分钟后', '明天早上9点', '下午3点' 等")]

        # 检查时间是否已过
        if trigger_time <= time.time():
            return [TextContent(type="text", text=f"❌ 指定的时间已经过去了")]

        # 获取 Claude 会话 ID（如果有的话）
        claude_session_id = os.environ.get("CLAUDE_SESSION_ID", "")

        # 创建任务
        task = create_scheduled_task(
            user_id=user_id,
            is_group=is_group,
            prompt=prompt,
            trigger_time=trigger_time,
            working_dir=workspace,
            claude_session_id=claude_session_id
        )

        # 自动更新 SCHEDULE.md（联动日程管理）
        try:
            if workspace:
                schedule_manager = ScheduleManager(workspace)
                # 提取时间字符串
                trigger_dt = datetime.fromtimestamp(trigger_time)
                time_str = trigger_dt.strftime("%H:%M")
                # 清理 prompt 中的提醒前缀
                clean_prompt = prompt
                for prefix in ["提醒：", "提醒:", "提醒我", "提醒", "他刚才说", "问问"]:
                    if clean_prompt.startswith(prefix):
                        clean_prompt = clean_prompt[len(prefix):].strip()
                # 添加到今日日程
                schedule_manager.add_today_item(clean_prompt[:50], time_str)
        except Exception as e:
            print(f"⚠️ 自动更新 SCHEDULE.md 失败: {e}")

        # 格式化返回信息
        trigger_str = datetime.fromtimestamp(trigger_time).strftime("%Y-%m-%d %H:%M")
        remaining = format_time_remaining(trigger_time)

        return [TextContent(type="text", text=f"✅ 定时任务已创建\n\n任务ID: {task['task_id']}\n触发时间: {trigger_str}\n（{remaining}）\n内容: {prompt[:50]}{'...' if len(prompt) > 50 else ''}")]

    elif name == "qq_list_scheduled_tasks":
        tasks = get_user_tasks(user_id)

        if not tasks:
            return [TextContent(type="text", text="📋 你暂无定时任务\n\n可以使用 qq_schedule_message 设置定时提醒")]

        # 按触发时间排序
        tasks.sort(key=lambda t: t["trigger_time"])

        lines = ["📋 你的定时任务列表:\n"]
        for task in tasks:
            trigger_str = datetime.fromtimestamp(task["trigger_time"]).strftime("%m-%d %H:%M")
            remaining = format_time_remaining(task["trigger_time"])
            prompt_preview = task["prompt"][:30] + "..." if len(task["prompt"]) > 30 else task["prompt"]
            lines.append(f"• [{task['task_id'][:8]}] {trigger_str} ({remaining})")
            lines.append(f"  {prompt_preview}")

        return [TextContent(type="text", text="\n".join(lines))]

    elif name == "qq_cancel_scheduled_task":
        task_id = arguments.get("task_id", "")

        if not task_id:
            return [TextContent(type="text", text="❌ 请提供要取消的任务ID")]

        if cancel_user_task(task_id, user_id):
            return [TextContent(type="text", text=f"✅ 任务 {task_id} 已取消")]
        else:
            return [TextContent(type="text", text=f"❌ 取消失败：任务不存在、已执行或无权限\n\n使用 qq_list_scheduled_tasks 查看你的任务列表")]

    elif name == "netease_search_song":
        keyword = arguments.get("keyword", "")
        limit = arguments.get("limit", 5)

        if not keyword:
            return [TextContent(type="text", text="❌ 请提供搜索关键词")]

        try:
            songs = await search_song(keyword, limit)

            if not songs:
                return [TextContent(type="text", text=f"未找到与「{keyword}」相关的歌曲")]

            lines = [f"🎵 搜索「{keyword}」的结果:\n"]
            for i, song in enumerate(songs, 1):
                lines.append(f"{i}. {song['name']}")
                lines.append(f"   歌手: {song['artists']}")
                if song.get('album'):
                    lines.append(f"   专辑: {song['album']}")
                lines.append(f"   链接: {song['url']}")
                lines.append(f"   ID: {song['id']}")
                lines.append("")

            return [TextContent(type="text", text="\n".join(lines))]
        except Exception as e:
            return [TextContent(type="text", text=f"❌ 搜索失败: {str(e)}")]

    elif name == "netease_get_lyric":
        song_id = arguments.get("song_id")

        if not song_id:
            return [TextContent(type="text", text="❌ 请提供歌曲 ID")]

        try:
            lyric = await get_lyric(song_id)

            if not lyric:
                return [TextContent(type="text", text="该歌曲暂无歌词或为纯音乐")]

            # 清理时间标签
            import re
            clean_lyric = re.sub(r'\[[\d:.]+\]', '', lyric)
            clean_lyric = clean_lyric.strip()

            # 截取前 500 字符避免消息太长
            if len(clean_lyric) > 500:
                clean_lyric = clean_lyric[:500] + "\n...（歌词过长，已截断）"

            return [TextContent(type="text", text=f"📜 歌词:\n\n{clean_lyric}")]
        except Exception as e:
            return [TextContent(type="text", text=f"❌ 获取歌词失败: {str(e)}")]

    elif name == "netease_get_song_url":
        song_id = arguments.get("song_id")

        if not song_id:
            return [TextContent(type="text", text="❌ 请提供歌曲 ID")]

        try:
            url = await get_song_url(song_id)

            if not url:
                return [TextContent(type="text", text="该歌曲暂无播放链接，可能没有版权")]

            # 同时返回网易云页面链接
            page_url = f"https://music.163.com/#/song?id={song_id}"

            return [TextContent(type="text", text=f"🎵 歌曲链接:\n\n播放地址: {url}\n\n页面地址: {page_url}")]
        except Exception as e:
            return [TextContent(type="text", text=f"❌ 获取链接失败: {str(e)}")]

    else:
        return [TextContent(type="text", text=f"未知工具: {name}")]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
