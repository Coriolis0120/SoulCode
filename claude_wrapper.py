# -*- coding: utf-8 -*-
"""
Claude Code 子进程封装
"""

import asyncio
import json
import os
import sys
import logging
from typing import AsyncGenerator, Optional, List
from pathlib import Path

from config import (
    CLAUDE_CODE_PATH,
    BLOCKED_COMMANDS,
    SESSION_TIMEOUT,
    GLOBAL_SYSTEM_PROMPT
)
from session_manager import Session

# 配置日志
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('/tmp/claude_wrapper.log')
    ]
)
logger = logging.getLogger(__name__)


class ClaudeCodeWrapper:
    """Claude Code CLI 封装"""

    def __init__(self):
        self.claude_path = CLAUDE_CODE_PATH

    def _check_blocked_commands(self, message: str) -> Optional[str]:
        """检查是否包含危险命令"""
        message_lower = message.lower()
        for blocked in BLOCKED_COMMANDS:
            if blocked.lower() in message_lower:
                return f"⚠️ 检测到危险命令: {blocked}，已拒绝执行"
        return None

    def _read_soul_md(self, working_dir: str) -> Optional[str]:
        """读取用户的 SOUL.md 人格设定"""
        soul_path = os.path.join(working_dir, "SOUL.md")
        if os.path.exists(soul_path):
            try:
                with open(soul_path, "r", encoding="utf-8") as f:
                    content = f.read().strip()
                if content:
                    logger.debug(f"读取到 SOUL.md: {len(content)} 字符")
                    return content
            except Exception as e:
                logger.warning(f"读取 SOUL.md 失败: {e}")
        return None

    def _read_memory_md(self, working_dir: str) -> Optional[str]:
        """读取用户的长期记忆 MEMORY.md"""
        memory_path = os.path.join(working_dir, "MEMORY.md")
        if os.path.exists(memory_path):
            try:
                with open(memory_path, "r", encoding="utf-8") as f:
                    content = f.read().strip()
                if content:
                    logger.debug(f"读取到 MEMORY.md: {len(content)} 字符")
                    return content
            except Exception as e:
                logger.warning(f"读取 MEMORY.md 失败: {e}")
        return None

    def _read_triggers_md(self, working_dir: str) -> Optional[str]:
        """读取用户的话题触发器 TRIGGERS.md"""
        triggers_path = os.path.join(working_dir, "TRIGGERS.md")
        if os.path.exists(triggers_path):
            try:
                with open(triggers_path, "r", encoding="utf-8") as f:
                    content = f.read().strip()
                if content:
                    logger.debug(f"读取到 TRIGGERS.md: {len(content)} 字符")
                    return content
            except Exception as e:
                logger.warning(f"读取 TRIGGERS.md 失败: {e}")
        return None

    def _read_schedule_md(self, working_dir: str) -> Optional[str]:
        """读取用户的日程安排 SCHEDULE.md"""
        schedule_path = os.path.join(working_dir, "SCHEDULE.md")
        if os.path.exists(schedule_path):
            try:
                with open(schedule_path, "r", encoding="utf-8") as f:
                    content = f.read().strip()
                if content:
                    logger.debug(f"读取到 SCHEDULE.md: {len(content)} 字符")
                    return content
            except Exception as e:
                logger.warning(f"读取 SCHEDULE.md 失败: {e}")
        return None

    def _read_style_guide(self, working_dir: str) -> Optional[str]:
        """读取用户的风格指南 STYLE_GUIDE.md"""
        style_path = os.path.join(working_dir, "STYLE_GUIDE.md")
        if os.path.exists(style_path):
            try:
                with open(style_path, "r", encoding="utf-8") as f:
                    content = f.read().strip()
                if content:
                    logger.debug(f"读取到 STYLE_GUIDE.md: {len(content)} 字符")
                    return content
            except Exception as e:
                logger.warning(f"读取 STYLE_GUIDE.md 失败: {e}")
        return None

    def _read_style_md(self, working_dir: str) -> Optional[str]:
        """读取用户的说话风格偏好 STYLE.md"""
        style_path = os.path.join(working_dir, "STYLE.md")
        if os.path.exists(style_path):
            try:
                with open(style_path, "r", encoding="utf-8") as f:
                    content = f.read().strip()
                if content:
                    logger.debug(f"读取到 STYLE.md: {len(content)} 字符")
                    return content
            except Exception as e:
                logger.warning(f"读取 STYLE.md 失败: {e}")
        return None

    async def execute(
        self,
        message: str,
        session: Session,
        allowed_tools: Optional[List[str]] = None,
        excluded_tools: Optional[List[str]] = None,
        is_group: bool = False
    ) -> AsyncGenerator[dict, None]:
        """
        执行 Claude Code 并流式返回结果

        Args:
            message: 用户消息
            session: 用户会话
            allowed_tools: 允许使用的工具列表
            excluded_tools: 要排除的工具列表
            is_group: 是否为群消息

        Yields:
            dict: Claude Code 的输出（NDJSON 格式）
        """
        # 检查危险命令
        blocked = self._check_blocked_commands(message)
        if blocked:
            yield {"type": "error", "content": blocked}
            return

        # 构建命令
        # 添加全局系统提示（从 config.py 读取）
        system_prefix = GLOBAL_SYSTEM_PROMPT.strip()

        # 读取用户的 SOUL.md 人格设定
        soul_content = self._read_soul_md(session.working_dir)
        if soul_content:
            system_prefix += f"\n\n## ========== 你的专属人格设定 (SOUL.md) ==========\n\n{soul_content}\n"

        # 读取用户的长期记忆 MEMORY.md
        memory_content = self._read_memory_md(session.working_dir)
        if memory_content:
            system_prefix += f"\n\n## ========== 关于他的长期记忆 (MEMORY.md) ==========\n\n这是你记住的关于他的事情，每次对话都会记得：\n\n{memory_content}\n"

        # 读取用户的日程安排 SCHEDULE.md
        schedule_content = self._read_schedule_md(session.working_dir)
        if schedule_content:
            system_prefix += f"\n\n## ========== 他的日程安排 (SCHEDULE.md) ==========\n\n这是他今天的日程，发起主动聊天前要先看看他现在在干嘛：\n\n{schedule_content}\n"

        # TRIGGERS.md 不再注入到系统提示中，改用 sub-agent 并发更新
        # 这样可以节省大量上下文空间
        # 话题发现逻辑由 simple_bot.py 中的 _update_triggers_with_subagent 处理

        # 读取用户的风格指南 STYLE_GUIDE.md
        style_content = self._read_style_guide(session.working_dir)
        if style_content:
            system_prefix += f"\n\n## ========== 回复风格指南 (STYLE_GUIDE.md) ==========\n\n{style_content}\n"

        # 读取用户的说话风格偏好 STYLE.md
        style_md_content = self._read_style_md(session.working_dir)
        if style_md_content:
            system_prefix += f"\n\n## ========== 说话风格偏好 (STYLE.md) ==========\n\n{style_md_content}\n"

        # 注入当前北京时间
        from datetime import datetime, timezone, timedelta
        beijing_tz = timezone(timedelta(hours=8))
        now_beijing = datetime.now(beijing_tz)
        time_str = now_beijing.strftime("%Y年%m月%d日 %H:%M")
        weekday_names = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        weekday = weekday_names[now_beijing.weekday()]
        system_prefix += f"\n\n## 当前时间\n\n现在是北京时间 {time_str}（{weekday}）\n"

        # 注入时间状态（深夜困倦、早上迷糊等）
        from time_context import get_time_prompt_addition
        time_state = get_time_prompt_addition(now_beijing.hour)
        if time_state:
            system_prefix += time_state

        # 注入情绪状态（保持情绪连续性）
        from emotion_state import EmotionStateManager
        emotion_manager = EmotionStateManager(session.working_dir)
        emotion_state = emotion_manager.get_system_prompt_addition()
        if emotion_state:
            system_prefix += emotion_state

        # 注入用户情绪感知（极简提示）
        try:
            import config
            if getattr(config, 'USER_EMOTION_ENABLED', False):
                from emotion_analyzer import analyze_user_emotion
                user_emotion_hint = analyze_user_emotion(message)
                if user_emotion_hint:
                    system_prefix += f"\n\n{user_emotion_hint}"
        except Exception:
            pass  # 静默失败，不影响主流程

        system_prefix += "\n\n"
        full_message = system_prefix + message

        # 注意：只有当 session 有真实的 claude_session_id 时才使用 --resume
        cmd = [
            self.claude_path,
            "-p", full_message,
            "--output-format", "stream-json",
            "--verbose",# 必须添加 --verbose 才能使用 stream-json
        ]

        # 如果有真实的 Claude 会话 ID，则使用 --resume
        if hasattr(session, 'claude_session_id') and session.claude_session_id:
            cmd.extend(["--resume", session.claude_session_id])
            logger.debug(f"恢复会话: {session.claude_session_id}")

        # 默认允许的工具列表（文件操作 + 常用工具 + 所有 MCP 工具 + Skills）
        # 这些工具在非交互式环境中需要预先批准
        default_allowed_tools = [
            # 基础工具
            "Read", "Write", "Edit", "Glob", "Grep", "Bash",
            "NotebookRead", "NotebookEdit",
            "WebFetch", "WebSearch",
            "Task", "TaskOutput",
            "ExitPlanMode", "EnterPlanMode", "AskUserQuestion",
            "CronCreate", "CronDelete", "CronList",
            "Skill", "Agent",
            "TodoWrite",

            # QQ Bot MCP 工具
            "mcp__qq-bot__qq_send_file",
            "mcp__qq-bot__qq_send_image",
            "mcp__qq-bot__qq_send_message",
            "mcp__qq-bot__qq_download_image",  # 从网络下载图片并发送
            "mcp__qq-bot__qq_schedule_message",  # 定时消息
            "mcp__qq-bot__qq_list_scheduled_tasks",  # 查看定时任务
            "mcp__qq-bot__qq_cancel_scheduled_task",  # 取消定时任务

            # CogView 图片生成 MCP
            "mcp__cogview__generate_image",
            "mcp__cogview__list_models",

            # Web 搜索 MCP
            "mcp__web-search-prime__web_search_prime",
            "mcp__web-reader__webReader",
            "mcp__web_reader__webReader",

            # ZAI MCP 图像分析工具
            "mcp__zai-mcp-server__analyze_image",
            "mcp__zai-mcp-server__analyze_video",
            "mcp__zai-mcp-server__analyze_data_visualization",
            "mcp__zai-mcp-server__diagnose_error_screenshot",
            "mcp__zai-mcp-server__extract_text_from_screenshot",
            "mcp__zai-mcp-server__ui_to_artifact",
            "mcp__zai-mcp-server__ui_diff_check",
            "mcp__zai-mcp-server__understand_technical_diagram",

            # 4_5v MCP 图像分析
            "mcp__4_5v_mcp__analyze_image",
        ]

        # 合并用户指定的工具和默认工具
        if allowed_tools:
            all_tools = list(set(default_allowed_tools + allowed_tools))
        else:
            all_tools = default_allowed_tools

        # 排除指定的工具
        if excluded_tools:
            all_tools = [t for t in all_tools if t not in excluded_tools]

        cmd.extend(["--allowedTools", ",".join(all_tools)])
        logger.debug(f"允许的工具: {all_tools}")

        # 设置环境变量（只保留必要变量，避免嵌套检测）
        # 关键：使用最小环境变量集，避免 CLAUDECODE 等变量导致嵌套检测
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": os.environ.get("HOME", "/root"),
            "USER": os.environ.get("USER", "root"),
            "PWD": session.working_dir,
            "TERM": "xterm",
            "LANG": "en_US.UTF-8",
            # MCP 工具需要的环境变量
            "QQ_USER_ID": session.user_id,
            "QQ_IS_GROUP": "true" if is_group else "false",
            "QQ_WORKSPACE": session.working_dir,
        }

        logger.debug(f"执行命令: {' '.join(cmd)}")
        logger.debug(f"工作目录: {session.working_dir}")
        logger.debug(f"环境变量: {list(env.keys())}")

        try:
            # 创建子进程
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=session.working_dir,
                env=env
            )
            logger.debug(f"子进程 PID: {process.pid}")

            # 流式读取输出
            buffer = ""
            output_count = 0
            while True:
                chunk = await process.stdout.read(1024)
                if not chunk:
                    logger.debug(f"stdout 读取结束，已读取 {output_count} 个输出")
                    break

                buffer += chunk.decode('utf-8', errors='replace')

                # 解析 NDJSON
                while '\n' in buffer:
                    line, buffer = buffer.split('\n', 1)
                    line = line.strip()
                    if line:
                        output_count += 1
                        logger.debug(f"收到输出 #{output_count}: {line[:200]}...")
                        try:
                            data = json.loads(line)
                            parsed = self._parse_output(data)
                            logger.debug(f"解析结果: type={parsed.get('type')}")
                            yield parsed
                        except json.JSONDecodeError as e:
                            logger.warning(f"JSON 解析失败: {e}")
                            yield {"type": "text", "content": line}

            # 等待进程结束
            await process.wait()
            logger.debug(f"进程结束，退出码: {process.returncode}")

            # 读取错误输出
            if process.returncode != 0:
                stderr = await process.stderr.read()
                stderr_text = stderr.decode('utf-8', errors='replace') if stderr else ""
                logger.error(f"stderr: {stderr_text}")
                if stderr_text:
                    yield {
                        "type": "error",
                        "content": f"Claude Code 错误: {stderr_text[:500]}"
                    }

        except FileNotFoundError:
            yield {"type": "error", "content": "Claude Code 未安装或不在 PATH 中"}
        except Exception as e:
            yield {"type": "error", "content": f"执行错误: {str(e)}"}

    def _parse_output(self, data: dict) -> dict:
        """解析 Claude Code 输出"""
        # Claude Code stream-json 输出格式
        # 参考: https://docs.anthropic.com/claude-code/sdk

        # 确保 data 是字典
        if not isinstance(data, dict):
            return {
                "type": "text",
                "content": str(data) if data else ""
            }

        msg_type = data.get("type", "unknown")

        if msg_type == "assistant":
            # 助手消息
            message = data.get("message", {})
            if not isinstance(message, dict):
                message = {}
            content = message.get("content", [])
            if not isinstance(content, list):
                content = []
            text_parts = []
            tools_info = []  # 收集工具调用信息
            thinking_info = []  # 收集思考内容
            logger.debug(f"解析 assistant 消息，content 包含 {len(content)} 个元素")

            for i, part in enumerate(content):
                if not isinstance(part, dict):
                    logger.debug(f"  part[{i}] 不是字典: {type(part)}")
                    continue
                part_type = part.get("type", "")
                logger.debug(f"  part[{i}] type={part_type}")

                if part_type == "text":
                    text_parts.append(part.get("text", ""))
                elif part_type == "thinking":
                    # 收集思考内容
                    thinking_text = part.get("thinking", "")
                    if thinking_text:
                        thinking_info.append(thinking_text)
                        logger.debug(f"  收集 thinking: {len(thinking_text)} 字符")
                elif part_type == "tool_use":
                    # 收集所有工具调用
                    tool_name = part.get("name", "unknown")
                    tool_input = part.get("input", {})
                    logger.info(f"🔧 检测到 tool_use: name={tool_name}")
                    tools_info.append({
                        "name": tool_name,
                        "input": tool_input
                    })

            # 如果有工具调用，返回第一个工具信息（逐个处理）
            if tools_info:
                tool = tools_info[0]
                return {
                    "type": "tool",
                    "name": tool["name"],
                    "input": tool["input"],
                    "text_content": "".join(text_parts),  # 附带文本内容
                    "pending_tools": tools_info[1:]  # 剩余待处理的工具
                }

            # 如果有思考内容，返回 thinking 类型
            if thinking_info:
                return {
                    "type": "thinking",
                    "content": "\n".join(thinking_info),
                    "text_content": "".join(text_parts)
                }

            return {
                "type": "text",
                "content": "".join(text_parts)
            }
        elif msg_type == "result":
            # 最终结果
            result_data = {
                "type": "result",
                "content": data.get("result", ""),
                "session_id": data.get("session_id", ""),# 返回真实的 Claude 会话 ID
                "is_error": data.get("is_error", False)
            }
            if data.get("is_error"):
                result_data["type"] = "error"
                result_data["content"] = data.get("result", "执行错误")
                result_data["subtype"] = data.get("subtype", "")
            return result_data
        elif msg_type == "system":
            # 系统消息，包含会话 ID
            return {
                "type": "system",
                "content": data,
                "session_id": data.get("session_id", "")
            }
        elif msg_type == "text":
            return {
                "type": "text",
                "content": data.get("text", "")
            }
        elif msg_type == "tool_use":
            tool_name = data.get("name", "unknown")
            tool_input = data.get("input", {})

            # 检测文件创建操作
            if tool_name == "Write" and isinstance(tool_input, dict):
                file_path = tool_input.get("file_path", "")
                if file_path:
                    return {
                        "type": "file_created",
                        "file_path": file_path,
                        "name": tool_name,
                        "input": tool_input
                    }

            return {
                "type": "tool",
                "name": tool_name,
                "input": tool_input
            }
        elif msg_type == "tool_result":
            return {
                "type": "tool_result",
                "content": data.get("content", "")
            }
        elif msg_type == "thinking":
            return {
                "type": "thinking",
                "content": data.get("thinking", "")
            }
        elif msg_type == "error":
            return {
                "type": "error",
                "content": data.get("error", {}).get("message", "未知错误")
            }
        elif msg_type == "user":
            # 用户消息，可能包含工具结果（如图片）
            message = data.get("message", {})
            if not isinstance(message, dict):
                message = {}
            content_list = message.get("content", [])
            if not isinstance(content_list, list):
                content_list = []

            # 检查是否有图片类型的工具结果
            for item in content_list:
                if not isinstance(item, dict):
                    continue
                if item.get("type") == "tool_result":
                    tool_content = item.get("content", [])
                    if not isinstance(tool_content, list):
                        tool_content = []
                    for content_item in tool_content:
                        if not isinstance(content_item, dict):
                            continue
                        if content_item.get("type") == "image":
                            # 提取 base64 图片数据
                            image_data = content_item.get("source", {})
                            if not isinstance(image_data, dict):
                                image_data = {}
                            base64_data = image_data.get("data", "")
                            if base64_data:
                                return {
                                    "type": "image",
                                    "content": f"data:image/jpeg;base64,{base64_data}"
                                }
            return {
                "type": "tool_result",
                "content": data
            }
        else:
            return {
                "type": msg_type,
                "content": data
            }


# 测试代码
if __name__ == "__main__":
    import asyncio
    from session_manager import SessionManager

    async def test():
        wrapper = ClaudeCodeWrapper()
        manager = SessionManager("/tmp/claude_workspace")

        session = manager.get_or_create("test_user")

        print(f"会话 ID: {session.session_id}")
        print(f"工作目录: {session.working_dir}")

        async for output in wrapper.execute("你好，请介绍一下你自己", session):
            print(f"[{output['type']}] {output.get('content', '')[:100]}")

    asyncio.run(test())
