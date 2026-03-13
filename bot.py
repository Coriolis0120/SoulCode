# -*- coding: utf-8 -*-
"""
QQ + Claude Code Bot 主程序
使用 NcatBot 连接 Napcat
"""

import asyncio
import re
import sys
from typing import Optional

# 先尝试导入 ncatbot
try:
    from ncatbot import BotClient
    from ncatbot.core.event import PrivateMessageEvent, GroupMessageEvent
except ImportError:
    print("错误: ncatbot 未安装")
    print("请运行: pip install ncatbot")
    sys.exit(1)

from config import (
    NAPCAT_WS_URL,
    NAPCAT_TOKEN,
    ALLOWED_USERS,
    ALLOWED_GROUPS,
    MAX_MESSAGE_LENGTH,
    STREAM_UPDATE_INTERVAL,
    LOG_LEVEL,
    CLAUDE_WORKSPACE,
    SESSION_TIMEOUT,
)
from session_manager import SessionManager
from claude_wrapper import ClaudeCodeWrapper


class ClaudeCodeBot:
    """Claude Code QQ Bot"""

    def __init__(self):
        self.bot = BotClient(
            ws_url=NAPCAT_WS_URL,
            token=NAPCAT_TOKEN
        )
        self.session_manager = SessionManager(
            CLAUDE_WORKSPACE,
            SESSION_TIMEOUT
        )
        self.claude = ClaudeCodeWrapper()
        self._setup_handlers()

    def _setup_handlers(self):
        """设置消息处理器"""
        # 私聊消息
        @self.bot.on(PrivateMessageEvent)
        async def handle_private(event: PrivateMessageEvent):
            await self._handle_message(
                user_id=str(event.user_id),
                message=event.message,
                event=event,
                is_group=False
            )

        # 群聊消息
        @self.bot.on(GroupMessageEvent)
        async def handle_group(event: GroupMessageEvent):
            await self._handle_message(
                user_id=str(event.user_id),
                message=event.message,
                event=event,
                is_group=True,
                group_id=str(event.group_id)
            )

    def _is_allowed(self, user_id: str, group_id: Optional[str] = None) -> bool:
        """检查用户是否有权限使用"""
        # 如果白名单为空，允许所有人
        if not ALLOWED_USERS:
            return True

        # 检查用户白名单
        if user_id in ALLOWED_USERS:
            return True

        # 检查群白名单
        if group_id and group_id in ALLOWED_GROUPS:
            return True

        return False

    def _extract_text(self, message) -> str:
        """从消息中提取文本"""
        if isinstance(message, str):
            return message.strip()

        # NcatBot 消息格式
        if hasattr(message, 'raw_message'):
            return message.raw_message.strip()

        # 处理消息段
        text_parts = []
        if hasattr(message, '__iter__'):
            for seg in message:
                if isinstance(seg, dict) and seg.get('type') == 'text':
                    text_parts.append(seg.get('data', {}).get('text', ''))
                elif hasattr(seg, 'text'):
                    text_parts.append(seg.text)

        return ''.join(text_parts).strip()

    async def _handle_message(
        self,
        user_id: str,
        message,
        event,
        is_group: bool,
        group_id: Optional[str] = None
    ):
        """处理消息"""
        # 提取文本
        text = self._extract_text(message)
        if not text:
            return

        # 处理命令
        if text.startswith('/'):
            response = await self._handle_command(text, user_id)
            if response:
                await self._reply(event, response, is_group)
            return

        # 权限检查
        if not self._is_allowed(user_id, group_id):
            return  # 静默忽略无权限用户

        # 获取会话
        session = self.session_manager.get_or_create(user_id)

        # 显示正在输入
        typing_msg = None
        try:
            typing_msg = await self._reply(
                event,
                "⏳ 正在思考中...",
                is_group
            )
        except:
            pass

        # 执行 Claude Code
        full_response = []
        last_update = ""

        async for output in self.claude.execute(text, session):
            content = output.get('content', '')

            if output['type'] == 'text' and content:
                full_response.append(content)

                # 合并当前所有文本
                current_text = ''.join(full_response)

                # 流式更新（限制长度）
                if len(current_text) > len(last_update) + 100:
                    display_text = current_text[:MAX_MESSAGE_LENGTH]
                    if display_text != last_update:
                        try:
                            await self._edit_message(
                                typing_msg,
                                display_text + "\n\n⏳ 继续输出...",
                                is_group
                            )
                            last_update = display_text
                        except:
                            pass
                    await asyncio.sleep(STREAM_UPDATE_INTERVAL)

            elif output['type'] == 'tool':
                tool_name = output.get('name', 'unknown')
                # 显示工具调用
                tool_msg = f"\n🔧 调用工具: {tool_name}"
                full_response.append(tool_msg)

            elif output['type'] == 'error':
                full_response.append(f"\n❌ 错误: {content}")

        # 最终回复
        final_response = ''.join(full_response).strip()
        if not final_response:
            final_response = "（无响应）"

        # 分段发送长消息
        await self._send_long_message(event, final_response, is_group, typing_msg)

    async def _handle_command(self, text: str, user_id: str) -> Optional[str]:
        """处理命令"""
        cmd = text.lower().strip()

        if cmd == '/reset':
            self.session_manager.reset(user_id)
            return "✅ 会话已重置，开始新对话"

        elif cmd == '/help':
            return """🤖 Claude Code Bot 帮助

命令列表:
/reset - 重置会话，开始新对话
/help - 显示此帮助信息
/status - 查看会话状态

直接发送消息即可与 Claude 对话。
Claude 可以帮你：
- 编写和修改代码
- 处理文件
- 回答问题
- 执行命令"""

        elif cmd == '/status':
            session = self.session_manager.sessions.get(user_id)
            if session:
                return f"""📊 会话状态
会话 ID: {session.session_id[:8]}...
消息数: {session.message_count}
工作目录: {session.working_dir}"""
            else:
                return "暂无活跃会话"

        return None

    async def _reply(self, event, message: str, is_group: bool):
        """回复消息"""
        if is_group:
            return await event.reply(message)
        else:
            return await event.reply(message)

    async def _edit_message(self, msg, new_text: str, is_group: bool):
        """编辑消息（如果支持）"""
        # OneBot 协议通常不支持编辑消息
        # 这里简化处理，直接发送新消息
        pass

    async def _send_long_message(self, event, message: str, is_group: bool, typing_msg=None):
        """发送长消息（自动分段）"""
        # 删除"正在输入"提示
        if typing_msg:
            try:
                # 尝试撤回
                pass
            except:
                pass

        # 分段发送
        chunks = []
        while len(message) > MAX_MESSAGE_LENGTH:
            # 尝试在句子或段落处分段
            split_pos = message.rfind('\n', 0, MAX_MESSAGE_LENGTH)
            if split_pos < MAX_MESSAGE_LENGTH // 2:
                split_pos = MAX_MESSAGE_LENGTH

            chunks.append(message[:split_pos])
            message = message[split_pos:]

        if message:
            chunks.append(message)

        # 发送各段
        for i, chunk in enumerate(chunks):
            prefix = f"[{i+1}/{len(chunks)}] " if len(chunks) > 1 else ""
            await self._reply(event, prefix + chunk.strip(), is_group)
            if len(chunks) > 1:
                await asyncio.sleep(0.5)

    async def run(self):
        """运行 Bot"""
        print(f"🤖 Claude Code Bot 启动中...")
        print(f"📡 连接到: {NAPCAT_WS_URL}")
        print(f"📁 工作目录: {CLAUDE_WORKSPACE}")

        await self.bot.run()


def main():
    """主函数"""
    bot = ClaudeCodeBot()

    try:
        asyncio.run(bot.run())
    except KeyboardInterrupt:
        print("\n👋 Bot 已停止")
    except Exception as e:
        print(f"❌ 运行错误: {e}")
        raise


if __name__ == "__main__":
    main()
