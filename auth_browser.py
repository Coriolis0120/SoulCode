# -*- coding: utf-8 -*-
"""
认证浏览器 MCP Server - 支持登录态网页浏览

功能：
- 保存/管理网站 cookies
- 使用 cookies 浏览需要登录的页面
- 支持 Playwright 浏览器自动化
"""

import asyncio
import json
import os
import re
from pathlib import Path
from typing import Any, Optional
from datetime import datetime
import hashlib

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

# 创建 MCP 服务器
app = Server("auth-browser")

# 配置
WORKSPACE_BASE = os.environ.get("CLAUDE_WORKSPACE", "/root/qq-claude-bot/workspace")


def get_user_workspace() -> str:
    """获取用户工作目录"""
    user_id = os.environ.get("QQ_USER_ID", "")
    if user_id:
        return os.path.join(WORKSPACE_BASE, f"user_{user_id}")
    return WORKSPACE_BASE


def get_cookies_dir() -> str:
    """获取 cookies 存储目录"""
    workspace = get_user_workspace()
    cookies_dir = os.path.join(workspace, "auth_cookies")
    os.makedirs(cookies_dir, exist_ok=True)
    return cookies_dir


def get_site_cookie_path(domain: str) -> str:
    """获取指定网站的 cookie 文件路径"""
    cookies_dir = get_cookies_dir()
    # 清理域名，用作文件名
    safe_domain = re.sub(r'[^a-zA-Z0-9.-]', '_', domain)
    return os.path.join(cookies_dir, f"{safe_domain}.json")


def extract_domain(url: str) -> str:
    """从 URL 提取域名"""
    # 移除协议
    domain = re.sub(r'^https?://', '', url)
    # 移除路径
    domain = domain.split('/')[0]
    # 移除端口
    domain = domain.split(':')[0]
    return domain


def save_cookies(domain: str, cookies: list) -> bool:
    """保存 cookies 到文件"""
    try:
        cookie_path = get_site_cookie_path(domain)
        data = {
            "domain": domain,
            "cookies": cookies,
            "updated_at": datetime.now().isoformat()
        }
        with open(cookie_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        print(f"保存 cookies 失败: {e}")
        return False


def load_cookies(domain: str) -> Optional[list]:
    """从文件加载 cookies"""
    try:
        cookie_path = get_site_cookie_path(domain)
        if os.path.exists(cookie_path):
            with open(cookie_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return data.get("cookies", [])
        return None
    except Exception as e:
        print(f"加载 cookies 失败: {e}")
        return None


def list_saved_sites() -> list:
    """列出所有已保存 cookies 的网站"""
    cookies_dir = get_cookies_dir()
    sites = []
    if os.path.exists(cookies_dir):
        for filename in os.listdir(cookies_dir):
            if filename.endswith('.json'):
                filepath = os.path.join(cookies_dir, filename)
                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        sites.append({
                            "domain": data.get("domain", filename[:-5]),
                            "updated_at": data.get("updated_at", "未知"),
                            "cookie_count": len(data.get("cookies", []))
                        })
                except:
                    sites.append({
                        "domain": filename[:-5],
                        "updated_at": "未知",
                        "cookie_count": 0
                    })
    return sites


def delete_cookies(domain: str) -> bool:
    """删除指定网站的 cookies"""
    try:
        cookie_path = get_site_cookie_path(domain)
        if os.path.exists(cookie_path):
            os.remove(cookie_path)
            return True
        return False
    except Exception as e:
        print(f"删除 cookies 失败: {e}")
        return False


# Playwright 浏览器操作
async def fetch_page_with_cookies(url: str, cookies: list) -> tuple[str, str]:
    """
    使用 cookies 访问页面并返回内容

    Returns: (content, screenshot_path)
    """
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()

        # 添加 cookies
        if cookies:
            await context.add_cookies(cookies)

        page = await context.new_page()

        try:
            await page.goto(url, wait_until='networkidle', timeout=30000)

            # 等待页面加载
            await page.wait_for_timeout(2000)

            # 获取页面内容
            content = await page.content()

            # 获取页面文本（更干净的内容）
            text_content = await page.evaluate('''() => {
                // 尝试获取主要内容区域
                const mainContent = document.querySelector('main, article, .content, #content, .main');
                if (mainContent) {
                    return mainContent.innerText;
                }
                // 否则获取 body
                return document.body.innerText;
            }''')

            # 截图保存
            workspace = get_user_workspace()
            screenshots_dir = os.path.join(workspace, "browser_screenshots")
            os.makedirs(screenshots_dir, exist_ok=True)

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            domain = extract_domain(url)
            screenshot_path = os.path.join(screenshots_dir, f"{domain}_{timestamp}.png")
            await page.screenshot(path=screenshot_path, full_page=False)

            await browser.close()

            return text_content, screenshot_path

        except Exception as e:
            await browser.close()
            raise e


async def login_with_credentials(url: str, username: str, password: str,
                                  username_selector: str = None,
                                  password_selector: str = None,
                                  submit_selector: str = None) -> tuple[bool, list, str]:
    """
    使用用户名密码登录网站

    Returns: (success, cookies, message)
    """
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_page()

        try:
            await context.goto(url, wait_until='networkidle', timeout=30000)

            # 智能检测登录表单（如果未提供选择器）
            if not username_selector:
                # 常见的用户名输入框选择器
                username_selectors = [
                    'input[name="username"]',
                    'input[name="user"]',
                    'input[name="account"]',
                    'input[name="email"]',
                    'input[type="email"]',
                    'input[id*="user"]',
                    'input[id*="account"]',
                    'input[placeholder*="用户名"]',
                    'input[placeholder*="账号"]',
                    'input[placeholder*="邮箱"]',
                ]
                for sel in username_selectors:
                    try:
                        elem = await context.query_selector(sel)
                        if elem:
                            username_selector = sel
                            break
                    except:
                        pass

            if not password_selector:
                password_selectors = [
                    'input[name="password"]',
                    'input[name="pass"]',
                    'input[type="password"]',
                    'input[id*="pass"]',
                ]
                for sel in password_selectors:
                    try:
                        elem = await context.query_selector(sel)
                        if elem:
                            password_selector = sel
                            break
                    except:
                        pass

            if not submit_selector:
                submit_selectors = [
                    'button[type="submit"]',
                    'input[type="submit"]',
                    'button:has-text("登录")',
                    'button:has-text("登陆")',
                    'button:has-text("Login")',
                    'a:has-text("登录")',
                ]
                for sel in submit_selectors:
                    try:
                        elem = await context.query_selector(sel)
                        if elem:
                            submit_selector = sel
                            break
                    except:
                        pass

            # 填写表单
            if username_selector:
                await context.fill(username_selector, username)
            else:
                await browser.close()
                return False, [], "无法找到用户名输入框，请手动指定选择器"

            if password_selector:
                await context.fill(password_selector, password)
            else:
                await browser.close()
                return False, [], "无法找到密码输入框，请手动指定选择器"

            # 提交表单
            if submit_selector:
                await context.click(submit_selector)
            else:
                # 尝试按回车
                await context.press(password_selector, 'Enter')

            # 等待登录完成
            await context.wait_for_timeout(3000)

            # 检查是否登录成功（通过 URL 变化或页面内容判断）
            current_url = context.url

            # 获取 cookies
            cookies = await context.cookies()

            await browser.close()

            if cookies:
                return True, cookies, f"登录成功，获取到 {len(cookies)} 个 cookies"
            else:
                return False, [], "登录可能失败，未获取到 cookies"

        except Exception as e:
            await browser.close()
            return False, [], f"登录过程出错: {str(e)}"


# 定义 MCP 工具
@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="auth_browser_save_cookies",
            description="""保存网站的 Cookies，用于后续登录态浏览。

使用场景：
- 用户从浏览器导出了 cookies，想保存起来
- 用户说"帮我保存微博的 cookies"
- 用户想让我能访问需要登录的网站

参数：
- domain: 网站域名（如 weibo.com, pku.edu.cn）
- cookies: Cookie 列表（JSON 格式，可以从浏览器开发者工具导出）

Cookie 格式示例：
[{"name": "session", "value": "xxx", "domain": ".weibo.com"}]

或者直接粘贴 Netscape 格式的 cookies 字符串""",
            inputSchema={
                "type": "object",
                "properties": {
                    "domain": {
                        "type": "string",
                        "description": "网站域名，如 weibo.com, pku.edu.cn"
                    },
                    "cookies": {
                        "type": "string",
                        "description": "Cookies JSON 字符串或 Netscape 格式"
                    }
                },
                "required": ["domain", "cookies"]
            }
        ),
        Tool(
            name="auth_browser_fetch",
            description="""使用已保存的 Cookies 访问需要登录的网页。

使用场景：
- 用户想看某个需要登录才能访问的页面
- 用户说"帮我看一下我的微博首页"
- 用户说"帮我查看北大教学网的通知"

会自动：
1. 加载对应网站的 cookies
2. 访问页面
3. 提取页面内容
4. 截图保存""",
            inputSchema={
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "要访问的完整 URL"
                    }
                },
                "required": ["url"]
            }
        ),
        Tool(
            name="auth_browser_login",
            description="""自动登录网站并保存 Cookies。

使用场景：
- 用户提供了账号密码，想让我自动登录
- 用户说"用我的账号登录微博"

注意：
- 部分网站有验证码，可能无法自动登录
- 建议优先使用从浏览器导出 cookies 的方式""",
            inputSchema={
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "登录页面 URL"
                    },
                    "username": {
                        "type": "string",
                        "description": "用户名"
                    },
                    "password": {
                        "type": "string",
                        "description": "密码"
                    },
                    "username_selector": {
                        "type": "string",
                        "description": "用户名输入框的 CSS 选择器（可选，会自动检测）"
                    },
                    "password_selector": {
                        "type": "string",
                        "description": "密码输入框的 CSS 选择器（可选，会自动检测）"
                    },
                    "submit_selector": {
                        "type": "string",
                        "description": "提交按钮的 CSS 选择器（可选，会自动检测）"
                    }
                },
                "required": ["url", "username", "password"]
            }
        ),
        Tool(
            name="auth_browser_list_sites",
            description="""列出所有已保存 Cookies 的网站。

使用场景：
- 用户想知道哪些网站已经保存了登录状态
- 用户说"我有哪些网站的 cookies" """,
            inputSchema={
                "type": "object",
                "properties": {},
                "required": []
            }
        ),
        Tool(
            name="auth_browser_delete_cookies",
            description="""删除指定网站的 Cookies。

使用场景：
- 用户想清除某个网站的登录状态
- 用户说"删除微博的 cookies" """,
            inputSchema={
                "type": "object",
                "properties": {
                    "domain": {
                        "type": "string",
                        "description": "要删除的网站域名"
                    }
                },
                "required": ["domain"]
            }
        ),
    ]


def parse_cookies(cookies_str: str, domain: str) -> list:
    """解析 cookies 字符串，支持多种格式"""
    cookies_str = cookies_str.strip()

    # 尝试 JSON 格式
    if cookies_str.startswith('['):
        try:
            return json.loads(cookies_str)
        except:
            pass

    # 尝试 JSON 对象格式
    if cookies_str.startswith('{'):
        try:
            data = json.loads(cookies_str)
            if isinstance(data, dict):
                # 转换为 cookie 列表格式
                cookies = []
                for name, value in data.items():
                    cookies.append({
                        "name": name,
                        "value": value,
                        "domain": domain
                    })
                return cookies
        except:
            pass

    # 尝试 Netscape cookies.txt 格式
    # 格式: domain\tflag\tpath\tsecure\texpiry\tname\tvalue
    cookies = []
    for line in cookies_str.split('\n'):
        line = line.strip()
        if not line or line.startswith('#'):
            continue

        parts = line.split('\t')
        if len(parts) >= 7:
            cookies.append({
                "domain": parts[0],
                "path": parts[2],
                "secure": parts[3] == "TRUE",
                "name": parts[5],
                "value": parts[6]
            })
        elif len(parts) >= 2:
            # 简单格式: name=value
            name_value = line.split('=', 1)
            if len(name_value) == 2:
                cookies.append({
                    "name": name_value[0].strip(),
                    "value": name_value[1].strip(),
                    "domain": domain
                })

    return cookies


@app.call_tool()
async def call_tool(name: str, arguments: Any) -> list[TextContent]:
    """执行工具调用"""

    if name == "auth_browser_save_cookies":
        domain = arguments.get("domain", "")
        cookies_str = arguments.get("cookies", "")

        if not domain or not cookies_str:
            return [TextContent(type="text", text="❌ 请提供域名和 cookies")]

        # 解析 cookies
        cookies = parse_cookies(cookies_str, domain)

        if not cookies:
            return [TextContent(type="text", text="❌ 无法解析 cookies，请检查格式\n\n支持的格式：\n1. JSON 数组: [{\"name\": \"xxx\", \"value\": \"yyy\"}]\n2. JSON 对象: {\"name\": \"value\"}\n3. Netscape 格式: domain\tflag\tpath\tsecure\texpiry\tname\tvalue\n4. 简单格式: name=value（每行一个）")]

        # 保存
        if save_cookies(domain, cookies):
            return [TextContent(type="text", text=f"✅ 已保存 {len(cookies)} 个 cookies 到 {domain}\n\n现在可以使用 auth_browser_fetch 访问该网站的登录页面了")]
        else:
            return [TextContent(type="text", text="❌ 保存失败")]

    elif name == "auth_browser_fetch":
        url = arguments.get("url", "")

        if not url:
            return [TextContent(type="text", text="❌ 请提供 URL")]

        if not url.startswith(("http://", "https://")):
            url = "https://" + url

        domain = extract_domain(url)

        # 加载 cookies
        cookies = load_cookies(domain)

        if not cookies:
            return [TextContent(type="text", text=f"❌ 未找到 {domain} 的 cookies\n\n请先使用 auth_browser_save_cookies 保存该网站的 cookies，或从浏览器导出 cookies")]

        try:
            text_content, screenshot_path = await fetch_page_with_cookies(url, cookies)

            # 截断过长的内容
            if len(text_content) > 3000:
                text_content = text_content[:3000] + "\n\n... (内容过长，已截断)"

            return [TextContent(type="text", text=f"📄 页面内容 ({domain}):\n\n{text_content}\n\n📸 截图已保存: {screenshot_path}")]

        except Exception as e:
            return [TextContent(type="text", text=f"❌ 访问失败: {str(e)}")]

    elif name == "auth_browser_login":
        url = arguments.get("url", "")
        username = arguments.get("username", "")
        password = arguments.get("password", "")
        username_selector = arguments.get("username_selector")
        password_selector = arguments.get("password_selector")
        submit_selector = arguments.get("submit_selector")

        if not all([url, username, password]):
            return [TextContent(type="text", text="❌ 请提供登录 URL、用户名和密码")]

        try:
            success, cookies, message = await login_with_credentials(
                url, username, password,
                username_selector, password_selector, submit_selector
            )

            if success and cookies:
                # 保存 cookies
                domain = extract_domain(url)
                save_cookies(domain, cookies)
                return [TextContent(type="text", text=f"✅ {message}\n\n已保存到 {domain}，现在可以访问该网站的登录页面了")]
            else:
                return [TextContent(type="text", text=f"❌ {message}")]

        except Exception as e:
            return [TextContent(type="text", text=f"❌ 登录失败: {str(e)}")]

    elif name == "auth_browser_list_sites":
        sites = list_saved_sites()

        if not sites:
            return [TextContent(type="text", text="📋 暂无已保存的网站\n\n使用 auth_browser_save_cookies 或 auth_browser_login 添加网站")]

        lines = ["📋 已保存 Cookies 的网站:\n"]
        for site in sites:
            lines.append(f"• {site['domain']}")
            lines.append(f"  Cookies: {site['cookie_count']} 个")
            lines.append(f"  更新时间: {site['updated_at']}")
            lines.append("")

        return [TextContent(type="text", text="\n".join(lines))]

    elif name == "auth_browser_delete_cookies":
        domain = arguments.get("domain", "")

        if not domain:
            return [TextContent(type="text", text="❌ 请提供要删除的网站域名")]

        if delete_cookies(domain):
            return [TextContent(type="text", text=f"✅ 已删除 {domain} 的 cookies")]
        else:
            return [TextContent(type="text", text=f"❌ 未找到 {domain} 的 cookies")]

    else:
        return [TextContent(type="text", text=f"未知工具: {name}")]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
