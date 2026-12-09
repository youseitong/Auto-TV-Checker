#!/usr/bin/env python3
"""扫源逻辑回归测试：URL 规范化、僵尸源过滤、可播抽样。"""

import asyncio
import sys

import aiohttp

import checklist as c


def test_normalize_and_domain():
    assert c.contains_domain("http://tpc.x3322.net:9901") is True
    assert c.contains_domain("http://47.116.70.223:9901") is False
    # 历史 bug：路径里的 .json 曾被误判成域名
    assert c.contains_domain(
        "http://47.116.70.223:9901/iptv/live/1000.json?key=txiptv"
    ) is False

    doubled = (
        "http://47.116.70.223:9901/iptv/live/1000.json?key=txiptv"
        "/iptv/live/1000.json?key=txiptv"
    )
    assert (
        c.normalize_iptv_api_url(doubled)
        == "http://47.116.70.223:9901/iptv/live/1000.json?key=txiptv"
    )
    assert c.is_private_hostname("192.168.10.200") is True
    assert c.is_private_hostname("10.1.2.3") is True
    assert c.is_private_hostname("172.16.0.8") is True
    assert c.is_private_hostname("120.210.193.151") is False
    print("normalize/domain: ok")


async def test_filter_playable():
    cached = [
        # 已知可播
        "http://61.136.172.236:9901/iptv/live/1000.json?key=txiptv",
        # 僵尸：JSON 通但 /tsfile 404
        "http://222.240.220.198:9901/iptv/live/1000.json?key=txiptv/iptv/live/1000.json?key=txiptv",
        # 外链 CDN，公网通常不可达
        "http://47.116.70.223:9901/iptv/live/1000.json?key=txiptv",
    ]
    timeout = aiohttp.ClientTimeout(total=30)
    connector = aiohttp.TCPConnector(limit=50)
    sem = asyncio.Semaphore(20)
    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        reachable = await c.check_urls(session, cached, sem)
        reachable = list(
            dict.fromkeys(c.normalize_iptv_api_url(u) or u for u in reachable)
        )
        playable, channels = await c.filter_playable_api_urls(
            session, reachable, sem, sample_timeout=8
        )

    print("reachable:", reachable)
    print("playable:", playable)
    print("channels:", len(channels))

    if "http://61.136.172.236:9901/iptv/live/1000.json?key=txiptv" not in playable:
        raise AssertionError("未保留已知可播接口 61.136.172.236")
    if any("222.240.220.198" in u for u in playable):
        raise AssertionError("僵尸接口 222.240.220.198 未被剔除")
    if len(channels) <= 0:
        raise AssertionError("可播接口未解析出频道")
    print("filter_playable: ok")


async def test_modify_urls_no_double_append():
    doubled = (
        "http://47.116.70.223:9901/iptv/live/1000.json?key=txiptv"
        "/iptv/live/1000.json?key=txiptv"
    )
    urls = await c.modify_urls(doubled)
    assert urls == ["http://47.116.70.223:9901/iptv/live/1000.json?key=txiptv"], urls
    print("modify_urls: ok")


def main():
    test_normalize_and_domain()
    asyncio.run(test_modify_urls_no_double_append())
    asyncio.run(test_filter_playable())
    print("ALL TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
