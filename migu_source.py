# -*- coding: utf-8 -*-
"""
咪咕直播源模块（官方接口直连版）
- 频道表: program-sc.miguvideo.com/live/v2/tv-data/<vomsID>
- 取流: play.miguvideo.com/playurl/v1/play/playurl (salt=1230024 固定签名, AppVersion 2600037000)
- 流地址需追加 ddCalcu 签名才能播放
- 游客档位: rateType 4(蓝光)被拒自动降 3(高清540P)
产出: migu_channels() -> [(name, url, group, logo)]
"""
import json
import time
import hashlib
import datetime
import urllib.request

CATEGORY_VOMS = {
    "央视": "1ff892f2b5ab4a79be6e25b69d2f5d05",
    "卫视": "0847b3f6c08a4ca28f85ba5701268424",
    "体育": "7538163cdac044398cb292ecf75db4e0",
}
KEYS = "cdabyzwxkl"
UA = "Mozilla/5.0 (Linux; Android 13) Chrome/120 Mobile"


def _md5(s):
    return hashlib.md5(s.encode()).hexdigest()


def _get(url, headers=None, timeout=20):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    h = {"User-Agent": UA, "Referer": "https://m.miguvideo.com/"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    with opener.open(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def _ddcalcu(play_url, pid):
    """新版 android ddCalcu 签名（游客 words=['v','a','0','a']）"""
    words = ["v", "a", "0", "a"]
    pu = play_url.split("&puData=")[1]
    L = len(pu)
    today = datetime.datetime.now().strftime("%Y%m%d")
    out = []
    for i in range(L // 2):
        out.append(pu[L - i - 1])
        out.append(pu[i])
        if i == 1:
            out.append(words[0])
        elif i == 2:
            out.append(KEYS[int(today[0])])
        elif i == 3:
            out.append(KEYS[int(pid[6])])
        elif i == 4:
            out.append(words[3])
    return f"{play_url}&ddCalcu={''.join(out)}&sv=10004&ct=android"


def _get_play_url(pid):
    """返回可直接播放的流地址；游客先试蓝光再降高清"""
    ts = str(int(time.time() * 1000))
    base_md5 = _md5(ts + pid + "26000370")
    sign = _md5(base_md5 + "3ce941cc3cbc40528bfd1c64f9fdf6c0migu0123")
    headers = {
        "AppVersion": "2600037000",
        "TerminalId": "android",
        "X-UP-CLIENT-CHANNEL-ID": "2600037000-99000-200300220100002",
    }
    for rt in (4, 3):
        try:
            url = (f"https://play.miguvideo.com/playurl/v1/play/playurl?sign={sign}"
                   f"&rateType={rt}&contId={pid}&timestamp={ts}&salt=1230024"
                   f"&flvEnable=true&super4k=true")
            d = json.loads(_get(url, headers=headers))
            if d.get("rid") == "SUCCESS":
                play = ((d.get("body") or {}).get("urlInfo") or {}).get("url", "")
                if play and "&puData=" in play:
                    return _ddcalcu(play, pid)
        except Exception:
            continue
    return ""


def _fetch_channels(group, voms):
    try:
        d = json.loads(_get(f"https://program-sc.miguvideo.com/live/v2/tv-data/{voms}"))
        lst = (d.get("body") or {}).get("dataList") or []
        return [(c.get("name", ""), c.get("pID", ""), c) for c in lst]
    except Exception:
        return []


def migu_channels(categories=None):
    """主入口: 拉频道表→逐个取流→返回 [(规范化名, url, 分组, 台标)]"""
    out = []
    seen = set()
    for group, voms in (categories or CATEGORY_VOMS).items():
        for name, pid, meta in _fetch_channels(group, voms):
            if not pid or (name, pid) in seen:
                continue
            seen.add((name, pid))
            play = _get_play_url(pid)
            if not play:
                continue
            pics = meta.get("h5pics") or meta.get("pics") or {}
            logo = ""
            if isinstance(pics, dict):
                logo = pics.get("lowResolutionH") or pics.get("highResolutionH") or ""
            elif isinstance(pics, str):
                logo = pics
            out.append((name.strip(), play, group, logo))
            time.sleep(0.4)  # 温和限速，防风控
    return out


if __name__ == "__main__":
    chans = migu_channels()
    print(f"咪咕可用频道: {len(chans)}")
    for n, u, g, _ in chans[:40]:
        print(f"  [{g}] {n}  {u[:60]}...")


def clean_name(raw):
    """与主程序 replacement_rules 对齐的极简清洗（CCTV1综合->CCTV1 等）"""
    import json, re
    rules = {}
    try:
        cfg = json.load(open("config.json", encoding="utf-8"))
        rules.update(cfg.get("replacement_rules", {}).get("basic", {}))
        rules.update(cfg.get("replacement_rules", {}).get("cctv_channels", {}))
    except Exception:
        pass
    name = raw
    for k in sorted(rules, key=len, reverse=True):
        name = name.replace(k, rules[k])
    name = name.replace("综合", "").replace("中文国际", "").replace("体育赛事", "+")
    return name.strip() or raw.strip()
