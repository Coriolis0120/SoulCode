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
from time_parser import parse_time_expression, format_time_remaining, parse_repeat_expression
from netease_api import search_song, get_lyric, get_song_url
from schedule_manager import ScheduleManager
from user_config import UserConfigManager
from config_schema import CONFIG_SCHEMA, ALIAS_MAP, DISPLAY_NAMES, validate_value
from config import EMAIL_CONFIGS, BAIDU_OCR_CONFIG


def get_baidu_ocr_token() -> str:
    """获取百度 OCR Access Token"""
    import requests

    if not BAIDU_OCR_CONFIG:
        return ""

    api_key = BAIDU_OCR_CONFIG.get("api_key", "")
    secret_key = BAIDU_OCR_CONFIG.get("secret_key", "")

    if not api_key or not secret_key:
        return ""

    try:
        url = "https://aip.baidubce.com/oauth/2.0/token"
        params = {
            "grant_type": "client_credentials",
            "client_id": api_key,
            "client_secret": secret_key
        }
        response = requests.post(url, params=params)
        result = response.json()
        return result.get("access_token", "")
    except Exception as e:
        print(f"获取百度 OCR Token 失败: {e}")
        return ""


def ocr_image(image_path: str) -> dict:
    """使用百度 OCR 识别图片中的文字"""
    import base64
    import requests

    if not BAIDU_OCR_CONFIG:
        return {"status": "failed", "error": "未配置百度 OCR。请在 secrets.json 中添加 baidu_ocr 配置"}

    # 检查文件是否存在
    if not os.path.exists(image_path):
        return {"status": "failed", "error": f"图片不存在: {image_path}"}

    try:
        # 读取图片并编码为 base64
        with open(image_path, "rb") as f:
            image_data = f.read()
        image_base64 = base64.b64encode(image_data).decode("utf-8")

        # 获取 access token
        access_token = get_baidu_ocr_token()
        if not access_token:
            return {"status": "failed", "error": "获取百度 OCR Token 失败"}

        # 调用通用文字识别 API
        url = f"https://aip.baidubce.com/rest/2.0/ocr/v1/general_basic?access_token={access_token}"
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        data = {"image": image_base64}

        response = requests.post(url, headers=headers, data=data)
        result = response.json()

        if "error_code" in result:
            return {"status": "failed", "error": f"OCR 错误: {result.get('error_msg', '未知错误')}"}

        # 提取文字
        words_result = result.get("words_result", [])
        text = "\n".join([item.get("words", "") for item in words_result])

        return {"status": "ok", "text": text, "words_count": len(words_result)}

    except Exception as e:
        return {"status": "failed", "error": f"OCR 识别失败: {str(e)}"}


def convert_audio_to_wav(audio_path: str) -> str:
    """将音频文件转换为 wav 格式（智谱 API 只支持 wav/mp3）

    Args:
        audio_path: 原始音频文件路径

    Returns:
        str: 转换后的 wav 文件路径，如果不需要转换则返回原路径
    """
    import subprocess
    import tempfile

    # 检查文件扩展名
    ext = os.path.splitext(audio_path)[1].lower()

    # wav 和 mp3 不需要转换
    if ext in (".wav", ".mp3"):
        return audio_path

    # amr 或其他格式需要转换
    try:
        # 创建临时 wav 文件
        temp_wav = audio_path.rsplit(".", 1)[0] + "_converted.wav"

        # 使用 ffmpeg 转换
        result = subprocess.run(
            ["ffmpeg", "-y", "-i", audio_path, "-ar", "16000", "-ac", "1", temp_wav],
            capture_output=True,
            text=True,
            timeout=30
        )

        if result.returncode != 0:
            print(f"ffmpeg 转换失败: {result.stderr}")
            return audio_path  # 返回原路径，让 API 报错

        return temp_wav

    except FileNotFoundError:
        print("ffmpeg 未安装，无法转换音频格式")
        return audio_path
    except Exception as e:
        print(f"音频转换失败: {e}")
        return audio_path


def recognize_speech(audio_path: str, format: str = "wav", rate: int = 16000) -> dict:
    """使用智谱 GLM-ASR 将音频转换为文字

    Args:
        audio_path: 音频文件路径
        format: 音频格式（wav/mp3/amr），默认 wav
        rate: 采样率（仅用于转换），默认 16000

    Returns:
        dict: {"status": "ok", "text": "识别的文字"} 或 {"status": "failed", "error": "错误信息"}
    """
    import requests

    # 检查智谱 API Key
    api_key = os.environ.get("ZHIPUAI_API_KEY")
    if not api_key:
        return {"status": "failed", "error": "未配置智谱 API Key。请设置环境变量 ZHIPUAI_API_KEY"}

    # 检查文件是否存在
    if not os.path.exists(audio_path):
        return {"status": "failed", "error": f"音频文件不存在: {audio_path}"}

    # 检查文件大小（限制 10MB）
    file_size = os.path.getsize(audio_path)
    if file_size > 10 * 1024 * 1024:
        return {"status": "failed", "error": "音频文件太大，请使用 60 秒以内的音频"}

    try:
        # 如果是 amr 格式，转换为 wav
        actual_path = convert_audio_to_wav(audio_path)

        # 读取音频文件
        with open(actual_path, "rb") as f:
            audio_data = f.read()

        # 调用智谱语音识别 API
        url = "https://open.bigmodel.cn/api/paas/v4/audio/transcriptions"
        headers = {
            "Authorization": f"Bearer {api_key}"
        }
        files = {
            "model": (None, "glm-asr-2512"),
            "stream": (None, "false"),
            "file": ("audio.wav", audio_data, "audio/wav")
        }

        response = requests.post(url, headers=headers, files=files, timeout=30)
        result = response.json()

        # 检查错误
        if "error" in result:
            return {"status": "failed", "error": f"语音识别错误: {result['error']}"}

        # 提取识别结果
        # 智谱返回格式: {"text": "识别的文字", "id": "...", "created": ...}
        text = result.get("text", "")
        if text:
            return {"status": "ok", "text": text}

        return {"status": "failed", "error": "未能识别出文字"}

    except requests.exceptions.Timeout:
        return {"status": "failed", "error": "语音识别超时，请稍后重试"}
    except Exception as e:
        return {"status": "failed", "error": f"语音识别失败: {str(e)}"}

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
    claude_session_id: str = "",
    repeat: str = None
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
        "created_at": time.time(),
        "repeat": repeat  # "daily", "weekly", "monthly" 或 None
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


def send_email_smtp(user_id: str, to: str, subject: str, body: str) -> dict:
    """通过 SMTP 发送邮件"""
    import smtplib
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart
    from email.utils import formataddr

    # 检查用户是否配置了 SMTP
    if user_id not in EMAIL_CONFIGS:
        return {
            "status": "failed",
            "error": f"未配置邮箱。请在 config.py 的 EMAIL_CONFIGS 中添加 SMTP 配置。\n\n你的用户ID: {user_id}"
        }

    config = EMAIL_CONFIGS[user_id]

    try:
        # 创建邮件
        msg = MIMEMultipart()
        msg['From'] = formataddr((config.get("name", "Claude Bot"), config["email"]))
        msg['To'] = to
        msg['Subject'] = subject

        # 添加正文
        msg.attach(MIMEText(body, 'plain', 'utf-8'))

        # 连接 SMTP 服务器并发送
        smtp_server = config["smtp_server"]
        smtp_port = config.get("smtp_port", 465)
        email = config["email"]
        password = config["password"]

        # 使用 SSL 连接
        with smtplib.SMTP_SSL(smtp_server, smtp_port) as server:
            server.login(email, password)
            server.sendmail(email, [to], msg.as_string())

        return {"status": "ok", "message": f"邮件已发送到 {to}"}

    except smtplib.SMTPAuthenticationError:
        return {"status": "failed", "error": "SMTP 认证失败，请检查邮箱和授权码"}
    except smtplib.SMTPException as e:
        return {"status": "failed", "error": f"SMTP 错误: {str(e)}"}
    except Exception as e:
        return {"status": "failed", "error": f"发送失败: {str(e)}"}


def generate_qrcode(content: str, workspace: str) -> dict:
    """生成二维码图片"""
    import qrcode
    from datetime import datetime
    import uuid

    try:
        # 创建二维码
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(content)
        qr.make(fit=True)

        img = qr.make_image(fill_color="black", back_color="white")

        # 保存图片
        images_dir = os.path.join(workspace, "qrcodes")
        os.makedirs(images_dir, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"qrcode_{timestamp}_{uuid.uuid4().hex[:6]}.png"
        save_path = os.path.join(images_dir, filename)

        img.save(save_path)

        return {"status": "ok", "path": save_path, "filename": filename}

    except Exception as e:
        return {"status": "failed", "error": f"生成失败: {str(e)}"}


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
- 用户说"每天早上9点提醒我..."（周期性任务）
- 用户说"每周一10点提醒我..."（周期性任务）
- 用户说"每月1号提醒我..."（周期性任务）

参数说明：
- time_expression: 时间表达式，支持中文自然语言
  - 相对时间: "10分钟后", "1小时后", "30秒后", "2天后"
  - 简写: "10分钟", "1小时"
  - 绝对时间: "明天早上9点", "下午3点", "今晚8点", "明天下午5点半"
  - 周期性: "每天9点", "每周一10点", "每月1号10点"
- prompt: 到时间后要执行的操作/提醒内容
  - 简单提醒: "提醒用户喝水"
  - 复杂任务: "告诉用户今天的待办事项，并询问是否需要帮助"

周期性任务说明：
- "每天X点" - 每天固定时间执行
- "每周X Y点" - 每周固定星期几执行（如"每周一9点"）
- "每月X号 Y点" - 每月固定日期执行（如"每月1号10点"）

示例：
- qq_schedule_message(time_expression="10分钟后", prompt="提醒用户喝水")
- qq_schedule_message(time_expression="明天早上9点", prompt="早安提醒，告诉用户今天天气不错")
- qq_schedule_message(time_expression="1小时后", prompt="提醒用户休息一下眼睛")
- qq_schedule_message(time_expression="每天9点", prompt="提醒用户吃药")
- qq_schedule_message(time_expression="每周一10点", prompt="提醒用户准备周会")""",
            inputSchema={
                "type": "object",
                "properties": {
                    "time_expression": {
                        "type": "string",
                        "description": "时间表达式，如 '10分钟后', '明天早上9点', '每天9点', '每周一10点'"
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
        Tool(
            name="qq_set_config",
            description="""修改 Bot 的行为配置。

使用场景：
- 用户说"不要主动聊天"、"别主动找我" → 设置 topic_trigger_enabled 为 false
- 用户说"回复太慢了"、"不要打字延迟" → 设置 typing_delay_enabled 为 false
- 用户说"表情太多了"、"不要发表情" → 设置 emoji_enabled 为 false
- 用户说"表情概率太高" → 设置 emoji_probability 为较低值（如 0.2）
- 用户说"想要打字效果" → 设置 typing_delay_enabled 为 true

配置项说明：
- typing_delay_enabled: 打字延迟模拟（true/false）
- time_context_enabled: 时间上下文感知（true/false）
- emotion_state_enabled: 情绪状态连续性（true/false）
- emoji_enabled: 表情发送（true/false）
- emoji_probability: 表情发送概率（0.0-1.0）
- topic_trigger_enabled: 主动聊天触发器（true/false）
- topic_auto_refill_enabled: 话题自动补充（true/false）
- scheduler_enabled: 定时消息调度器（true/false）

示例：
- qq_set_config(key="topic_trigger_enabled", value="false")
- qq_set_config(key="emoji_probability", value="0.2")""",
            inputSchema={
                "type": "object",
                "properties": {
                    "key": {
                        "type": "string",
                        "description": "配置项名称（如 topic_trigger_enabled, emoji_enabled）"
                    },
                    "value": {
                        "type": "string",
                        "description": "配置值（布尔值用 true/false，数字用字符串）"
                    }
                },
                "required": ["key", "value"]
            }
        ),
        Tool(
            name="qq_get_config",
            description="""查看 Bot 配置项的当前状态。

使用场景：
- 用户问"我的配置是什么"
- 用户想确认某个配置是否开启

示例：
- qq_get_config() - 查看所有配置
- qq_get_config(key="topic_trigger_enabled") - 查看单个配置""",
            inputSchema={
                "type": "object",
                "properties": {
                    "key": {
                        "type": "string",
                        "description": "配置项名称（可选，不填则返回所有配置）"
                    }
                },
                "required": []
            }
        ),
        Tool(
            name="qq_send_email",
            description="""发送邮件。

使用场景：
- 用户说"帮我发邮件"
- 用户说"给 xxx 发邮件，内容是 xxx"
- 用户说"发邮件通知 xxx"

参数：
- to: 收件人邮箱地址
- subject: 邮件主题
- body: 邮件正文内容

注意：需要先在 config.py 的 EMAIL_CONFIGS 中配置 SMTP 信息才能使用。""",
            inputSchema={
                "type": "object",
                "properties": {
                    "to": {
                        "type": "string",
                        "description": "收件人邮箱地址"
                    },
                    "subject": {
                        "type": "string",
                        "description": "邮件主题"
                    },
                    "body": {
                        "type": "string",
                        "description": "邮件正文内容"
                    }
                },
                "required": ["to", "subject", "body"]
            }
        ),
        Tool(
            name="qq_generate_qrcode",
            description="""生成二维码图片并发送到 QQ。

使用场景：
- 用户说"把这个网址转成二维码"
- 用户说"生成一个二维码"
- 用户说"帮我做个二维码"

参数：
- content: 要编码的内容（网址、文字等）

示例：
- qq_generate_qrcode(content="https://example.com")
- qq_generate_qrcode(content="这是一段文字")""",
            inputSchema={
                "type": "object",
                "properties": {
                    "content": {
                        "type": "string",
                        "description": "要编码成二维码的内容（网址、文字等）"
                    }
                },
                "required": ["content"]
            }
        ),
        Tool(
            name="qq_ocr_image",
            description="""识别图片中的文字（OCR）。

使用场景：
- 用户发送图片后说"识别这张图里的文字"
- 用户说"帮我读一下这个截图"
- 用户说"这个图片里写了什么"
- 用户要求提取图片中的文字内容

参数：
- image_path: 图片路径（用户发送的图片会自动下载到 received_images/ 目录）

注意：需要先配置百度 OCR API Key 才能使用。""",
            inputSchema={
                "type": "object",
                "properties": {
                    "image_path": {
                        "type": "string",
                        "description": "要识别的图片路径"
                    }
                },
                "required": ["image_path"]
            }
        ),
        Tool(
            name="qq_recognize_speech",
            description="""识别音频文件中的语音并转换为文字（语音识别）。

使用场景：
- 用户发送语音消息后说"识别这段语音"
- 用户说"把这段语音转成文字"
- 用户说"帮我听一下这个录音"

参数：
- audio_path: 音频文件路径（用户发送的语音会自动下载到 received_files/ 目录）
- format: 音频格式（wav/mp3/amr），默认自动检测
- rate: 采样率（8000/16000），默认 16000

支持的格式：
- wav: 最常见的音频格式
- mp3: 压缩音频格式
- amr: QQ 语音格式（会自动转换为 wav）

注意：
- 音频时长限制 60 秒以内
- 使用智谱 GLM-ASR-2512 模型（与图片生成共用 API Key）""",
            inputSchema={
                "type": "object",
                "properties": {
                    "audio_path": {
                        "type": "string",
                        "description": "要识别的音频文件路径"
                    },
                    "format": {
                        "type": "string",
                        "description": "音频格式（pcm/wav/amr），默认自动检测",
                        "enum": ["wav", "pcm", "amr"],
                        "default": "wav"
                    },
                    "rate": {
                        "type": "integer",
                        "description": "采样率（8000 或 16000）",
                        "enum": [8000, 16000],
                        "default": 16000
                    }
                },
                "required": ["audio_path"]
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

        # 检查是否为周期性任务
        repeat_info = parse_repeat_expression(time_expr)
        repeat_type = None
        actual_time_expr = time_expr

        if repeat_info:
            # 周期性任务
            actual_time_expr, repeat_type, _ = repeat_info
            trigger_time = parse_time_expression(actual_time_expr)
        else:
            # 普通任务
            trigger_time = parse_time_expression(time_expr)

        if not trigger_time:
            return [TextContent(type="text", text=f"❌ 无法解析时间表达式: {time_expr}\n支持格式: '10分钟后', '明天早上9点', '每天9点', '每周一10点' 等")]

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
            claude_session_id=claude_session_id,
            repeat=repeat_type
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
        repeat_str = f"\n周期: {repeat_type}" if repeat_type else ""

        return [TextContent(type="text", text=f"✅ 定时任务已创建\n\n任务ID: {task['task_id']}\n触发时间: {trigger_str}\n（{remaining}）{repeat_str}\n内容: {prompt[:50]}{'...' if len(prompt) > 50 else ''}")]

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
            repeat_str = f" [{task.get('repeat', '')}]" if task.get('repeat') else ""
            lines.append(f"• [{task['task_id'][:8]}] {trigger_str} ({remaining}){repeat_str}")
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

    elif name == "qq_set_config":
        config_key = arguments.get("key", "")
        config_value = arguments.get("value", "")

        if not config_key or not config_value:
            return [TextContent(type="text", text="❌ 请提供配置项名称和值")]

        # 支持别名（如 "主动聊天" -> "topic_trigger_enabled"）
        actual_key = ALIAS_MAP.get(config_key, config_key)

        # 检查配置项是否存在
        field = None
        for f in CONFIG_SCHEMA:
            if f.key == actual_key:
                field = f
                break

        if not field:
            available_keys = [f.key for f in CONFIG_SCHEMA]
            return [TextContent(type="text", text=f"❌ 未知配置项: {config_key}\n\n可用配置: {', '.join(available_keys)}")]

        # 解析值
        if field.type == bool:
            if config_value.lower() in ("true", "1", "on", "yes", "开", "开启"):
                parsed_value = True
            elif config_value.lower() in ("false", "0", "off", "no", "关", "关闭"):
                parsed_value = False
            else:
                return [TextContent(type="text", text=f"❌ 布尔值格式错误，使用 true/false 或 开/关")]
        elif field.type == float:
            try:
                parsed_value = float(config_value)
            except ValueError:
                return [TextContent(type="text", text=f"❌ 数字格式错误")]
        elif field.type == int:
            try:
                parsed_value = int(config_value)
            except ValueError:
                return [TextContent(type="text", text=f"❌ 整数格式错误")]
        else:
            parsed_value = config_value

        # 验证值
        is_valid, _ = validate_value(actual_key, parsed_value)
        if not is_valid:
            return [TextContent(type="text", text=f"❌ 配置值无效: {parsed_value}\n\n{field.display_name} 的有效范围请检查文档")]

        # 获取用户工作目录
        user_workspace = get_user_workspace(user_id)

        # 创建用户配置管理器并设置
        config_manager = UserConfigManager()
        success = config_manager.set(user_id, actual_key, parsed_value)

        if success:
            display_name = DISPLAY_NAMES.get(actual_key, actual_key)
            value_str = "已开启" if parsed_value is True else ("已关闭" if parsed_value is False else str(parsed_value))
            return [TextContent(type="text", text=f"✅ {display_name} {value_str}")]
        else:
            return [TextContent(type="text", text=f"❌ 配置保存失败")]

    elif name == "qq_get_config":
        config_key = arguments.get("key", "")

        # 获取用户工作目录
        user_workspace = get_user_workspace(user_id)

        # 创建用户配置管理器
        config_manager = UserConfigManager()

        if config_key:
            # 查询单个配置
            actual_key = ALIAS_MAP.get(config_key, config_key)
            value = config_manager.get(user_id, actual_key, None)

            if value is None:
                # 尝试从 schema 获取默认值
                for f in CONFIG_SCHEMA:
                    if f.key == actual_key:
                        value = f.default
                        break

            if value is None:
                return [TextContent(type="text", text=f"❌ 未知配置项: {config_key}")]

            display_name = DISPLAY_NAMES.get(actual_key, actual_key)
            value_str = "✅ 开启" if value is True else ("❌ 关闭" if value is False else str(value))
            return [TextContent(type="text", text=f"⚙️ {display_name}\n\n{value_str}")]

        else:
            # 查询所有配置
            lines = ["⚙️ 你的配置:\n"]
            for f in CONFIG_SCHEMA:
                value = config_manager.get(user_id, f.key, f.default)
                status = "✅" if value is True else ("❌" if value is False else f"📊 {value}")
                # 标记用户自定义
                is_custom = f.key in config_manager._load_config(user_id)
                marker = " *" if is_custom else ""
                lines.append(f"{status} {f.display_name}{marker}")

            lines.append("\n* 标记表示你自定义的设置")
            return [TextContent(type="text", text="\n".join(lines))]

    elif name == "qq_send_email":
        to_email = arguments.get("to", "")
        subject = arguments.get("subject", "")
        body = arguments.get("body", "")

        if not to_email or not subject or not body:
            return [TextContent(type="text", text="❌ 请提供收件人、主题和正文")]

        # 验证邮箱格式
        if "@" not in to_email or "." not in to_email:
            return [TextContent(type="text", text="❌ 请提供有效的邮箱地址")]

        result = send_email_smtp(user_id, to_email, subject, body)

        if result.get("status") == "ok":
            return [TextContent(type="text", text=f"✅ 邮件已发送\n\n收件人: {to_email}\n主题: {subject}")]
        else:
            return [TextContent(type="text", text=f"❌ {result.get('error', '发送失败')}")]

    elif name == "qq_generate_qrcode":
        content = arguments.get("content", "")

        if not content:
            return [TextContent(type="text", text="❌ 请提供要编码的内容")]

        # 生成二维码
        result = generate_qrcode(content, workspace)

        if result.get("status") != "ok":
            return [TextContent(type="text", text=f"❌ {result.get('error', '生成失败')}")]

        # 发送二维码图片
        qr_path = result["path"]
        send_result = await send_qq_image(user_id, qr_path, is_group)

        if send_result.get("status") == "ok" or send_result.get("retcode") == 0:
            return [TextContent(type="text", text=f"✅ 二维码已生成\n\n内容: {content[:50]}{'...' if len(content) > 50 else ''}")]
        else:
            return [TextContent(type="text", text=f"❌ 发送失败: {send_result.get('error', send_result)}")]

    elif name == "qq_ocr_image":
        image_path = arguments.get("image_path", "")

        if not image_path:
            return [TextContent(type="text", text="❌ 请提供图片路径")]

        # 处理相对路径
        if not os.path.isabs(image_path):
            image_path = os.path.join(workspace, image_path)

        # 检查文件是否存在
        if not os.path.exists(image_path):
            return [TextContent(type="text", text=f"❌ 图片不存在: {image_path}")]

        # 调用 OCR 识别
        result = ocr_image(image_path)

        if result.get("status") == "ok":
            text = result.get("text", "")
            words_count = result.get("words_count", 0)
            return [TextContent(type="text", text=f"✅ OCR 识别完成\n\n识别到 {words_count} 行文字：\n\n{text}")]
        else:
            return [TextContent(type="text", text=f"❌ {result.get('error', '识别失败')}")]

    elif name == "qq_recognize_speech":
        audio_path = arguments.get("audio_path", "")
        audio_format = arguments.get("format", "wav")
        audio_rate = arguments.get("rate", 16000)

        if not audio_path:
            return [TextContent(type="text", text="❌ 请提供音频文件路径")]

        # 处理相对路径
        if not os.path.isabs(audio_path):
            audio_path = os.path.join(workspace, audio_path)

        # 检查文件是否存在
        if not os.path.exists(audio_path):
            return [TextContent(type="text", text=f"❌ 音频文件不存在: {audio_path}")]

        # 根据文件扩展名推断格式
        ext = os.path.splitext(audio_path)[1].lower().lstrip(".")
        if ext in ("wav", "pcm", "amr"):
            audio_format = ext

        # 调用语音识别
        result = recognize_speech(audio_path, format=audio_format, rate=audio_rate)

        if result.get("status") == "ok":
            text = result.get("text", "")
            return [TextContent(type="text", text=f"✅ 语音识别完成\n\n{text}")]
        else:
            return [TextContent(type="text", text=f"❌ {result.get('error', '识别失败')}")]

    else:
        return [TextContent(type="text", text=f"未知工具: {name}")]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
