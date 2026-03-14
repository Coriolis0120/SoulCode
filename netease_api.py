# -*- coding: utf-8 -*-
"""
网易云音乐 API 封装

直接调用网易云音乐官方 API
"""

import httpx
from typing import Optional, Dict, List, Any
import re

try:
    from config import NETEASE_MUSIC_U
except ImportError:
    NETEASE_MUSIC_U = ""


class NeteaseMusicAPI:
    """网易云音乐 API 客户端（使用官方接口）"""

    def __init__(self, music_u: str = None):
        """初始化 API 客户端

        Args:
            music_u: MUSIC_U cookie 值，用于登录态
        """
        self.base_url = "https://music.163.com"
        self.music_u = music_u or NETEASE_MUSIC_U
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": "https://music.163.com/",
            "Accept": "*/*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }
        # 如果有 MUSIC_U cookie，添加到请求中
        self.cookies = {}
        if self.music_u:
            self.cookies["MUSIC_U"] = self.music_u
        self.client = httpx.AsyncClient(timeout=30, headers=self.headers, cookies=self.cookies)

    async def _request(self, url: str, params: Dict = None) -> Dict:
        """发送请求"""
        try:
            response = await self.client.get(url, params=params)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            print(f"API 请求失败: {e}")
            return {"code": -1, "error": str(e)}

    async def search(self, keywords: str, limit: int = 10, type_: int = 1) -> Dict:
        """
        搜索

        Args:
            keywords: 搜索关键词
            limit: 返回数量，默认 10
            type_: 搜索类型，1=单曲, 10=专辑, 100=歌手, 1000=歌单

        Returns:
            搜索结果
        """
        url = f"{self.base_url}/api/search/get/web"
        params = {
            "s": keywords,
            "limit": limit,
            "type": type_,
            "offset": 0
        }
        return await self._request(url, params)

    async def search_songs(self, keywords: str, limit: int = 10) -> List[Dict]:
        """
        搜索歌曲（便捷方法）

        Returns:
            歌曲列表，每项包含 id, name, artists, album, url 等
        """
        result = await self.search(keywords, limit, type_=1)
        if result.get("code") != 200 or "result" not in result:
            print(f"搜索失败: {result}")
            return []

        songs = result["result"].get("songs", [])
        return [
            {
                "id": song["id"],
                "name": song["name"],
                "artists": ", ".join([a["name"] for a in song.get("artists", [])]),
                "album": song.get("album", {}).get("name", ""),
                "url": f"https://music.163.com/#/song?id={song['id']}"
            }
            for song in songs
        ]

    async def get_lyric(self, id_: int) -> Dict:
        """
        获取歌词

        Args:
            id_: 歌曲 ID

        Returns:
            歌词数据
        """
        url = f"{self.base_url}/api/song/lyric"
        params = {"id": id_, "lv": 1, "tv": -1}
        return await self._request(url, params)

    async def get_lyric_text(self, id_: int) -> str:
        """
        获取歌词文本（便捷方法）

        Returns:
            纯文本歌词
        """
        result = await self.get_lyric(id_)
        if result.get("code") != 200:
            return ""

        lrc = result.get("lrc", {}).get("lyric", "")
        # 清理时间标签 [00:00.00]
        clean_lrc = re.sub(r'\[[\d:.]+\]', '', lrc)
        return clean_lrc.strip()

    async def get_song_url(self, id_: int) -> str:
        """
        获取歌曲播放链接

        注意：官方接口有版权限制，可能返回空

        Args:
            id_: 歌曲 ID

        Returns:
            播放链接（如果有版权）
        """
        # 网易云音乐的播放链接需要登录才能获取完整信息
        # 这里直接返回歌曲页面链接
        return f"https://music.163.com/#/song?id={id_}"

    async def get_song_detail(self, ids: List[int]) -> Dict:
        """
        获取歌曲详情

        Args:
            ids: 歌曲 ID 列表

        Returns:
            歌曲详情
        """
        url = f"{self.base_url}/api/song/detail"
        params = {"ids": ",".join(map(str, ids))}
        return await self._request(url, params)

    # ========== 需要登录的接口 ==========

    async def get_user_info(self) -> Dict:
        """
        获取当前登录用户信息

        Returns:
            用户信息，包含用户 ID、昵称等
        """
        if not self.music_u:
            return {"code": -1, "error": "需要登录，请配置 MUSIC_U cookie"}

        url = f"{self.base_url}/api/nuser/info/get"
        return await self._request(url)

    async def get_user_playlist(self, uid: int = None, limit: int = 30, offset: int = 0) -> Dict:
        """
        获取用户歌单

        Args:
            uid: 用户 ID，不传则获取自己的
            limit: 返回数量
            offset: 偏移量

        Returns:
            歌单列表
        """
        if not self.music_u:
            return {"code": -1, "error": "需要登录，请配置 MUSIC_U cookie"}

        url = f"{self.base_url}/api/user/playlist"
        params = {"limit": limit, "offset": offset}
        if uid:
            params["uid"] = uid
        return await self._request(url, params)

    async def get_playlist_detail(self, playlist_id: int) -> Dict:
        """
        获取歌单详情

        Args:
            playlist_id: 歌单 ID

        Returns:
            歌单详情，包含歌曲列表
        """
        url = f"{self.base_url}/api/v6/playlist/detail"
        params = {"id": playlist_id, "n": 100000}
        return await self._request(url, params)

    async def get_playlist_songs(self, playlist_id: int, limit: int = 100) -> List[Dict]:
        """
        获取歌单中的歌曲（便捷方法）

        Args:
            playlist_id: 歌单 ID
            limit: 返回数量

        Returns:
            歌曲列表
        """
        result = await self.get_playlist_detail(playlist_id)
        if result.get("code") != 200:
            print(f"获取歌单失败: {result}")
            return []

        playlist = result.get("playlist", {})
        tracks = playlist.get("tracks", [])[:limit]
        return [
            {
                "id": song["id"],
                "name": song["name"],
                "artists": ", ".join([a["name"] for a in song.get("ar", [])]),
                "album": song.get("al", {}).get("name", ""),
                "url": f"https://music.163.com/#/song?id={song['id']}"
            }
            for song in tracks
        ]

    async def close(self):
        """关闭客户端"""
        await self.client.aclose()


# 全局实例
_api: Optional[NeteaseMusicAPI] = None


def get_netease_api() -> NeteaseMusicAPI:
    """获取 API 实例"""
    global _api
    if _api is None:
        _api = NeteaseMusicAPI()
    return _api


# 便捷函数
async def search_song(keyword: str, limit: int = 5) -> List[Dict]:
    """搜索歌曲"""
    api = get_netease_api()
    return await api.search_songs(keyword, limit)


async def get_lyric(song_id: int) -> str:
    """获取歌词"""
    api = get_netease_api()
    return await api.get_lyric_text(song_id)


async def get_song_url(song_id: int) -> str:
    """获取歌曲链接"""
    api = get_netease_api()
    return await api.get_song_url(song_id)


async def get_user_playlist(uid: int = None, limit: int = 10) -> Dict:
    """获取用户歌单"""
    api = get_netease_api()
    return await api.get_user_playlist(uid, limit)


async def get_playlist_songs(playlist_id: int, limit: int = 50) -> List[Dict]:
    """获取歌单中的歌曲"""
    api = get_netease_api()
    return await api.get_playlist_songs(playlist_id, limit)
