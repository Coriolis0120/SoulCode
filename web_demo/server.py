# -*- coding: utf-8 -*-
"""
Web Demo 服务器 - FastAPI + WebSocket
复用现有的 Claude Code 对话逻辑
"""

import sys
import os
import json
import asyncio

# 添加项目根目录到 path，以便导入现有模块
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from pathlib import Path

from claude_wrapper import ClaudeCodeWrapper
from session_manager import SessionManager

# 配置
BASE_DIR = Path(__file__).parent
WORKSPACE_DIR = BASE_DIR / "demo_workspace"

# 初始化
app = FastAPI(title="Claude Demo")
claude = ClaudeCodeWrapper()
session_manager = SessionManager(str(WORKSPACE_DIR))

# 排除 QQ 相关工具（Web 演示不需要）
EXCLUDED_TOOLS = [
    "mcp__qq-bot__qq_send_file",
    "mcp__qq-bot__qq_send_image",
    "mcp__qq-bot__qq_send_message",
    "mcp__qq-bot__qq_download_image",
    "mcp__qq-bot__qq_generate_qrcode",
    "mcp__qq-bot__qq_schedule_message",
    "mcp__qq-bot__qq_list_scheduled_tasks",
    "mcp__qq-bot__qq_cancel_scheduled_task",
    "mcp__qq-bot__qq_send_email",
    "mcp__qq-bot__qq_ocr_image",
    "mcp__qq-bot__qq_recognize_speech",
    "mcp__qq-bot__qq_get_config",
    "mcp__qq-bot__qq_set_config",
    "mcp__qq-bot__netease_search_song",
    "mcp__qq-bot__netease_get_lyric",
    "mcp__qq-bot__netease_get_song_url",
    "mcp__auth-browser__auth_browser_save_cookies",
    "mcp__auth-browser__auth_browser_fetch",
    "mcp__auth-browser__auth_browser_login",
    "mcp__auth-browser__auth_browser_list_sites",
    "mcp__auth-browser__auth_browser_delete_cookies",
]

import re
import base64

EMOJI_PATTERN = re.compile(r'\[EMOJI:([^\]]+)\]')
EMOJI_DIR = WORKSPACE_DIR / "emojis"

def get_emoji_image_base64(emotion: str) -> str:
    """获取表情图片的 base64 数据"""
    # 尝试多种文件名格式
    possible_names = [
        f"{emotion}.png",
        f"{emotion}.jpg",
        f"{emotion}.gif",
    ]

    for name in possible_names:
        emoji_path = EMOJI_DIR / name
        if emoji_path.exists():
            try:
                with open(emoji_path, "rb") as f:
                    data = base64.b64encode(f.read()).decode()
                    ext = name.split(".")[-1]
                    return f"data:image/{ext};base64,{data}"
            except Exception as e:
                print(f"读取表情图片失败: {e}")
    return None

def extract_and_send_emojis(text: str):
    """从文本中提取 EMOJI 标签，返回 (清理后的文本, [emoji_base64列表])"""
    emojis = []

    def replace_tag(match):
        emotion = match.group(1)
        emoji_data = get_emoji_image_base64(emotion)
        if emoji_data:
            emojis.append(emoji_data)
        return ""  # 移除标签

    cleaned_text = EMOJI_PATTERN.sub(replace_tag, text)
    # 清理多余的空白
    cleaned_text = re.sub(r' +', ' ', cleaned_text).strip()
    return cleaned_text, emojis

# 工具状态映射
TOOL_STATUS_MAP = {
    "mcp__web-search-prime__web_search_prime": "🔍 正在搜索网络...",
    "mcp__web-reader__webReader": "📖 正在读取网页...",
    "mcp__web_reader__webReader": "📖 正在读取网页...",
    "mcp__cogview__generate_image": "🎨 正在生成图片...",
    "Read": "📄 正在读取文件...",
    "Write": "📝 正在写入文件...",
    "Edit": "✏️ 正在编辑文件...",
    "Bash": "⚡ 正在执行命令...",
    "Glob": "🔍 正在搜索文件...",
    "Grep": "🔍 正在搜索内容...",
}

# 挂载静态文件
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


@app.get("/", response_class=HTMLResponse)
async def get_chat_page():
    """返回聊天页面"""
    with open(BASE_DIR / "static" / "index.html", "r", encoding="utf-8") as f:
        return f.read()


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket 连接处理"""
    await websocket.accept()
    session = session_manager.get_or_create("demo_user")

    try:
        while True:
            # 接收消息
            data = await websocket.receive_text()
            try:
                message = json.loads(data)
            except json.JSONDecodeError:
                continue

            if message.get("type") == "chat":
                user_content = message.get("content", "")
                if not user_content.strip():
                    continue

                # 发送打字指示器
                await websocket.send_json({"type": "typing"})

                # 流式处理 Claude 响应
                full_response = ""
                current_text = ""

                try:
                    async for output in claude.execute(
                        user_content,
                        session,
                        excluded_tools=EXCLUDED_TOOLS
                    ):
                        output_type = output.get("type", "")

                        if output_type == "text":
                            # 文本内容，流式发送
                            content = output.get("content", "")
                            current_text += content
                            # 处理 EMOJI 标签（移除标签，稍后发送图片）
                            content, _ = extract_and_send_emojis(content)
                            await websocket.send_json({
                                "type": "text",
                                "content": content
                            })

                        elif output_type == "tool":
                            # 工具调用
                            tool_name = output.get("name", "")
                            status = TOOL_STATUS_MAP.get(tool_name, f"🔧 使用 {tool_name}...")
                            await websocket.send_json({
                                "type": "tool",
                                "name": tool_name,
                                "status": status
                            })

                        elif output_type == "result":
                            # 最终结果
                            full_response = output.get("content", "")
                            # 更新会话 ID
                            if output.get("session_id"):
                                session.claude_session_id = output["session_id"]
                                session_manager._save_sessions()

                        elif output_type == "image":
                            # 图片（base64）
                            image_data = output.get("content", "")
                            if image_data:
                                await websocket.send_json({
                                    "type": "image",
                                    "content": image_data
                                })

                        elif output_type == "error":
                            # 错误
                            error_msg = output.get("content", "发生错误")
                            await websocket.send_json({
                                "type": "error",
                                "content": error_msg
                            })

                except Exception as e:
                    await websocket.send_json({
                        "type": "error",
                        "content": f"处理失败: {str(e)}"
                    })

                # 提取并发送表情图片
                full_response, emoji_list = extract_and_send_emojis(full_response)

                # 发送表情图片
                for emoji_data in emoji_list:
                    await websocket.send_json({
                        "type": "emoji",
                        "content": emoji_data
                    })

                # 发送完成信号
                await websocket.send_json({
                    "type": "done",
                    "content": full_response
                })

    except WebSocketDisconnect:
        print("WebSocket 断开连接")
    except Exception as e:
        print(f"WebSocket 错误: {e}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)
