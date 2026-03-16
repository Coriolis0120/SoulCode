#!/bin/bash

# 重启 QQ Claude Bot

cd /root/qq-claude-bot

# 杀掉现有进程
pkill -f simple_bot.py 2>/dev/null
sleep 1

# 启动新进程
PYTHONUNBUFFERED=1 nohup python3 simple_bot.py > /dev/null 2>&1 &

sleep 1

# 检查状态
PID=$(ps aux | grep simple_bot.py | grep -v grep | awk '{print $2}')
if [ -n "$PID" ]; then
    echo "✅ Bot 已重启 (PID: $PID)"
else
    echo "❌ Bot 启动失败"
    # 显示错误信息
    echo "错误日志："
    PYTHONUNBUFFERED=1 python3 simple_bot.py 2>&1 | head -20
fi
