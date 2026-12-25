#!/usr/bin/env python3
"""
Kindle Dashboard Server (v2 - Modular Customizable E-Ink Board)
A lightweight web app for mobile modular dashboard management and low-power Kindle e-ink rendering.
"""

import copy
import hashlib
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

# Local imports
try:
    from renderer import DEFAULT_LAYOUT, clean_trans, render_dashboard
    from weather import get_weather_data, resolve_city, weather_fingerprint
    from vocab_db import get_catalog, get_word_pool, lookup_builtin_word
except ImportError:
    from .renderer import DEFAULT_LAYOUT, clean_trans, render_dashboard
    from .weather import get_weather_data, resolve_city, weather_fingerprint
    from .vocab_db import get_catalog, get_word_pool, lookup_builtin_word

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DATA_FILE = os.path.join(DATA_DIR, "data.json")
SCREEN_IMAGE_PATH = os.path.join(DATA_DIR, "screen.png")
WEATHER_CACHE_PATH = os.path.join(DATA_DIR, "weather_cache.json")

CST = timezone(timedelta(hours=8))
LAST_RENDERED_VERSION = None

# Authentication configuration (Default password: Bao506333)
ADMIN_PASSWORD = os.environ.get("KINDLE_ADMIN_PASSWORD", "Bao506333")

os.makedirs(DATA_DIR, exist_ok=True)

WIDGET_META = {
    "weather": {"name": "天气预报卡片", "icon": "🌦️", "default_max": 3},
    "countdown": {"name": "倒数日与纪念日", "icon": "⏳", "default_max": 3},
    "habits": {"name": "每日习惯打卡", "icon": "✅", "default_max": 4},
    "words": {"name": "今日重点生词", "icon": "🔤", "default_max": 6},
    "todos": {"name": "待办事项清单", "icon": "📋", "default_max": 5},
}

LAYOUT_PRESETS = {
    "all": {
        "label": "全能看板",
        "layout": {
            "header": {"show_lunar": True, "show_year_progress": True, "show_mini_weather": False},
            "widgets": [
                {"id": "weather", "enabled": True, "max_items": 3},
                {"id": "countdown", "enabled": True, "max_items": 3},
                {"id": "habits", "enabled": True, "max_items": 3},
                {"id": "words", "enabled": True, "max_items": 6},
                {"id": "todos", "enabled": True, "max_items": 4},
            ],
            "footer": {"show_note": True},
        },
    },
    "daily": {
        "label": "日常桌面",
        "layout": {
            "header": {"show_lunar": True, "show_year_progress": True, "show_mini_weather": False},
            "widgets": [
                {"id": "weather", "enabled": True, "max_items": 3},
                {"id": "countdown", "enabled": True, "max_items": 3},
                {"id": "habits", "enabled": True, "max_items": 4},
                {"id": "todos", "enabled": True, "max_items": 6},
                {"id": "words", "enabled": False, "max_items": 6},
            ],
            "footer": {"show_note": True},
        },
    },
    "study": {
        "label": "学习背词",
        "layout": {
            "header": {"show_lunar": True, "show_year_progress": True, "show_mini_weather": True},
            "widgets": [
                {"id": "countdown", "enabled": True, "max_items": 2},
                {"id": "words", "enabled": True, "max_items": 6},
                {"id": "habits", "enabled": True, "max_items": 3},
                {"id": "todos", "enabled": True, "max_items": 4},
                {"id": "weather", "enabled": False, "max_items": 3},
            ],
            "footer": {"show_note": True},
        },
    },
    "classic": {
        "label": "经典极简",
        "layout": {
            "header": {"show_lunar": True, "show_year_progress": True, "show_mini_weather": True},
            "widgets": [
                {"id": "words", "enabled": True, "max_items": 6},
                {"id": "todos", "enabled": True, "max_items": 5},
                {"id": "weather", "enabled": False, "max_items": 3},
                {"id": "countdown", "enabled": False, "max_items": 3},
                {"id": "habits", "enabled": False, "max_items": 4},
            ],
            "footer": {"show_note": True},
        },
    },
}

# Curated high-frequency English vocabulary database for instant shuffle
BUILTIN_WORDS = [
    {
        "word": "resilience",
        "phonetic": "[rɪˈzɪliəns]",
        "pos": "n.",
        "trans": "恢复力；韧性；适应力",
        "example": "Emotional resilience helps people thrive in challenging environments.",
        "example_cn": "情绪韧性帮助人们在充满挑战的环境中茁壮成长。",
    },
    {
        "word": "serendipity",
        "phonetic": "[ˌserənˈdɪpəti]",
        "pos": "n.",
        "trans": "意外发现珍奇事物的本领；意外的机缘",
        "example": "A series of happy serendipities brought us together.",
        "example_cn": "一连串美妙的机缘巧合让我们相遇。",
    },
    {
        "word": "ubiquitous",
        "phonetic": "[juːˈbɪkwɪtəs]",
        "pos": "adj.",
        "trans": "无所不在的；十分普遍的",
        "example": "Smartphones have become ubiquitous in modern daily life.",
        "example_cn": "智能手机在现代日常生活中已经无处不在。",
    },
    {
        "word": "perseverance",
        "phonetic": "[ˌpɜːrsəˈvɪrəns]",
        "pos": "n.",
        "trans": "坚持不懈；锲而不舍；毅力",
        "example": "Through sheer perseverance, she conquered all obstacles.",
        "example_cn": "凭借顽强的毅力，她克服了所有的艰难险阻。",
    },
    {
        "word": "ephemeral",
        "phonetic": "[ɪˈfemərəl]",
        "pos": "adj.",
        "trans": "短暂的；转瞬即逝的",
        "example": "Fame in the digital era can often be ephemeral.",
        "example_cn": "数字时代的声名往往如昙花一现般短暂。",
    },
    {
        "word": "meticulous",
        "phonetic": "[məˈtɪkjələs]",
        "pos": "adj.",
        "trans": "一丝不苟的；非常严谨细致的",
        "example": "He kept meticulous records of all experimental transactions.",
        "example_cn": "他对所有实验数据进行了细致入微的记录。",
    },
    {
        "word": "pragmatic",
        "phonetic": "[præɡˈmætɪk]",
        "pos": "adj.",
        "trans": "务实的；注重实效的",
        "example": "We adopted a pragmatic approach to solving the engineering bottleneck.",
        "example_cn": "我们采取了一种务实的方法来解决工程瓶颈。",
    },
    {
        "word": "catalyst",
        "phonetic": "[ˈkætəlɪst]",
        "pos": "n.",
        "trans": "催化剂；促成变化的人或因素",
        "example": "The crisis acted as a catalyst for swift regulatory reform.",
        "example_cn": "这场危机成为了迅速推动监管改革的催化剂。",
    },
    {
        "word": "tenacious",
        "phonetic": "[təˈneɪʃəs]",
        "pos": "adj.",
        "trans": "顽强的；坚韧不拔的；执着的",
        "example": "He has a tenacious spirit and never gives up under pressure.",
        "example_cn": "他具有顽强的精神，在压力下从不轻言放弃。",
    },
    {
        "word": "lucid",
        "phonetic": "[ˈluːsɪd]",
        "pos": "adj.",
        "trans": "清晰易懂的；头脑清醒的",
        "example": "She gave a lucid and convincing presentation of the project.",
        "example_cn": "她对该项目进行了清晰透彻且令人信服的阐述。",
    },
]


def _default_data():
    today = datetime.now(CST).date()
    next_year = date_str(today.year + 1, 1, 1)
    start_habit = (today - timedelta(days=30)).strftime("%Y-%m-%d")
    return {
        "note": "保持专注与热爱，每天进步一点点！",
        "words": [BUILTIN_WORDS[0], BUILTIN_WORDS[1]],
        "todos": [
            {"id": str(uuid.uuid4())[:8], "text": "早晨完成重点生词背诵", "done": False},
            {"id": str(uuid.uuid4())[:8], "text": "检查低功耗看板运行状态", "done": True},
            {"id": str(uuid.uuid4())[:8], "text": "整理今晚阅读书单与洗漱", "done": False},
        ],
        "weather": {"city": "上海", "cache_ttl": 7200},
        "countdowns": [
            {"id": str(uuid.uuid4())[:8], "title": "元旦新年", "date": next_year, "mode": "countdown"},
            {"id": str(uuid.uuid4())[:8], "title": "坚持早起", "date": start_habit, "mode": "countup"},
        ],
        "habits": [
            {"id": str(uuid.uuid4())[:8], "name": "背诵生词", "records": [today.strftime("%Y-%m-%d")]},
            {"id": str(uuid.uuid4())[:8], "name": "运动 30 分钟", "records": []},
            {"id": str(uuid.uuid4())[:8], "name": "23点前早睡", "records": []},
        ],
        "layout": copy.deepcopy(DEFAULT_LAYOUT),
    }


def date_str(y, m, d):
    return f"{y:04d}-{m:02d}-{d:02d}"


def normalize_layout(raw_layout):
    base = copy.deepcopy(DEFAULT_LAYOUT)
    if not isinstance(raw_layout, dict):
        return base

    hdr = raw_layout.get("header")
    if isinstance(hdr, dict):
        for k in ("show_lunar", "show_year_progress", "show_mini_weather"):
            if k in hdr:
                base["header"][k] = bool(hdr[k])

    ftr = raw_layout.get("footer")
    if isinstance(ftr, dict) and "show_note" in ftr:
        base["footer"]["show_note"] = bool(ftr["show_note"])

    raw_widgets = raw_layout.get("widgets")
    if isinstance(raw_widgets, list):
        seen = set()
        cleaned = []
        for item in raw_widgets:
            if not isinstance(item, dict):
                continue
            wid = item.get("id")
            if wid in WIDGET_META and wid not in seen:
                seen.add(wid)
                default_max = WIDGET_META[wid]["default_max"]
                try:
                    mi = int(item.get("max_items", default_max))
                except Exception:
                    mi = default_max
                mi = max(1, min(8, mi))
                cleaned.append({
                    "id": wid,
                    "enabled": bool(item.get("enabled", True)),
                    "max_items": mi,
                })
        # Append any new widgets missing from older configs
        for wid, meta in WIDGET_META.items():
            if wid not in seen:
                cleaned.append({"id": wid, "enabled": True, "max_items": meta["default_max"]})
        base["widgets"] = cleaned

    return base


def normalize_data(data):
    """Backward-compatible migration ensuring all modular fields exist."""
    if not isinstance(data, dict):
        data = _default_data()

    data.setdefault("note", "")
    data.setdefault("words", [])
    data.setdefault("todos", [])

    if not isinstance(data.get("weather"), dict):
        data["weather"] = {"city": "上海", "cache_ttl": 7200}
    else:
        data["weather"].setdefault("city", "上海")
        data["weather"].setdefault("cache_ttl", 7200)

    if not isinstance(data.get("countdowns"), list):
        today = datetime.now(CST).date()
        data["countdowns"] = [
            {"id": "default_cd_1", "title": "元旦新年", "date": date_str(today.year + 1, 1, 1), "mode": "countdown"},
        ]

    if not isinstance(data.get("habits"), list):
        data["habits"] = [
            {"id": "default_hb_1", "name": "背诵生词", "records": []},
            {"id": "default_hb_2", "name": "运动 30 分钟", "records": []},
        ]

    data["layout"] = normalize_layout(data.get("layout"))
    if not isinstance(data.get("kindle_status"), dict):
        data["kindle_status"] = {}
    vs = data.get("vocab_state")
    if not isinstance(vs, dict):
        vs = {}
    vs.setdefault("book", "pep_3a")
    vs.setdefault("unit", "all")
    if "no_repeat" not in vs:
        vs["no_repeat"] = True
    else:
        vs["no_repeat"] = bool(vs["no_repeat"])
    if not isinstance(vs.get("seen_map"), dict):
        vs["seen_map"] = {}
    data["vocab_state"] = vs
    return data


def _vocab_scope_key(vs):
    return f"{vs.get('book', 'pep_3a')}:{vs.get('unit', 'all')}"


def get_vocab_progress(data):
    vs = data.get("vocab_state") or {}
    book = vs.get("book", "pep_3a")
    unit = vs.get("unit", "all")
    pool = get_word_pool(book, unit)
    pool_keys = {w["word"].lower() for w in pool}
    scope = _vocab_scope_key(vs)
    seen_raw = (vs.get("seen_map") or {}).get(scope) or []
    seen_valid = [w for w in seen_raw if str(w).lower() in pool_keys]
    return {
        "scope": scope,
        "book": book,
        "unit": unit,
        "no_repeat": bool(vs.get("no_repeat", True)),
        "seen": len(set(w.lower() for w in seen_valid)),
        "total": len(pool),
    }


def draw_words_from_scope(data, count=6, replace_all=True):
    """Draw `count` words from the selected book/unit with optional non-repeating round tracking."""
    import random

    vs = data["vocab_state"]
    book = vs.get("book", "pep_3a")
    unit = vs.get("unit", "all")
    no_repeat = bool(vs.get("no_repeat", True))
    scope = _vocab_scope_key(vs)

    pool = get_word_pool(book, unit)
    if not pool:
        return [], False

    count = max(1, min(count, len(pool)))
    current_keys = {str(w.get("word", "")).lower() for w in (data.get("words") or [])}
    seen_map = vs.setdefault("seen_map", {})
    round_completed = False

    if no_repeat:
        # Ensure currently displayed words that belong to this pool are marked seen
        pool_keys = {w["word"].lower() for w in pool}
        seen_set = {str(x).lower() for x in (seen_map.get(scope) or []) if str(x).lower() in pool_keys}
        seen_set |= (current_keys & pool_keys)

        remaining = [w for w in pool if w["word"].lower() not in seen_set]
        if len(remaining) >= count:
            chosen = random.sample(remaining, count)
            seen_set |= {w["word"].lower() for w in chosen}
        else:
            # Take all remaining words, then start a fresh round to fill the rest
            chosen = list(remaining)
            random.shuffle(chosen)
            chosen_keys = {w["word"].lower() for w in chosen}
            need = count - len(chosen)
            fresh_pool = [w for w in pool if w["word"].lower() not in chosen_keys]
            if need > 0 and fresh_pool:
                extra = random.sample(fresh_pool, min(need, len(fresh_pool)))
                chosen.extend(extra)
                seen_set = {w["word"].lower() for w in extra}
            else:
                seen_set = set()
            round_completed = True

        seen_map[scope] = sorted(seen_set)
    else:
        # Pure random without repeat inside the batch; prefer avoiding current screen words
        preferred = [w for w in pool if w["word"].lower() not in current_keys]
        if len(preferred) >= count:
            chosen = random.sample(preferred, count)
        else:
            chosen = list(preferred)
            random.shuffle(chosen)
            chosen_keys = {w["word"].lower() for w in chosen}
            rest = [w for w in pool if w["word"].lower() not in chosen_keys]
            chosen.extend(random.sample(rest, min(count - len(chosen), len(rest))))

    if replace_all:
        data["words"] = chosen
    else:
        for w in chosen:
            data["words"] = [x for x in data["words"] if str(x.get("word", "")).lower() != w["word"].lower()]
            data["words"].insert(0, w)
        data["words"] = data["words"][:6]

    return chosen, round_completed


def record_kindle_battery(data, query):
    """Parse optional ?bat=XX reported by Kindle sync requests and persist if changed."""
    raw_bat = (query.get("bat") or [""])[0].strip()
    if not raw_bat:
        return data, False
    try:
        pct = max(0, min(100, int(raw_bat)))
    except Exception:
        return data, False

    ks = data.get("kindle_status")
    if not isinstance(ks, dict):
        ks = {}
        data["kindle_status"] = ks

    prev_bat = ks.get("battery")
    now_str = datetime.now(CST).strftime("%Y-%m-%d %H:%M")
    ks["battery"] = pct
    ks["last_seen"] = now_str

    changed = prev_bat != pct
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    return data, changed


def is_weather_needed(data):
    layout = data.get("layout") or DEFAULT_LAYOUT
    if (layout.get("header") or {}).get("show_mini_weather"):
        return True
    for w in (layout.get("widgets") or []):
        if w.get("id") == "weather" and w.get("enabled"):
            return True
    return False


def get_active_weather(data, force=False):
    if not is_weather_needed(data) and not force:
        return None
    return get_weather_data(data.get("weather") or {}, WEATHER_CACHE_PATH, force=force)


def load_data():
    if not os.path.exists(DATA_FILE):
        initial = _default_data()
        save_data(initial)
        return initial
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        needs_persist = any(k not in raw for k in ("layout", "weather", "countdowns", "habits"))
        migrated = normalize_data(raw)
        if needs_persist:
            try:
                with open(DATA_FILE, "w", encoding="utf-8") as f:
                    json.dump(migrated, f, ensure_ascii=False, indent=2)
            except Exception:
                pass
        return migrated
    except Exception:
        return _default_data()


def compute_content_version(data, weather_data=None):
    """基于北京时间自然日 + 看板内容 + 粗粒度天气签名 + 电量分桶生成稳定版本哈希。"""
    today_str = datetime.now(CST).strftime("%Y-%m-%d")
    bat = (data.get("kindle_status") or {}).get("battery")
    if bat is None:
        bat_sig = ""
    elif int(bat) <= 20:
        # 低电量精确到 1% 提醒
        bat_sig = f"low:{int(bat)}"
    else:
        # 正常电量按 3% 分桶，避免 1% 抖动触发多余刷屏
        bat_sig = f"b:{int(bat) // 3}"
    payload = {
        "date": today_str,
        "note": data.get("note", ""),
        "words": data.get("words", []),
        "todos": data.get("todos", []),
        "countdowns": data.get("countdowns", []),
        "habits": data.get("habits", []),
        "layout": data.get("layout", {}),
        "updated_at": data.get("updated_at", ""),
        "weather_sig": weather_fingerprint(weather_data) if weather_data else "",
        "bat_sig": bat_sig,
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def ensure_screen_rendered(data=None, force=False, force_weather=False):
    """按需渲染看板图片：仅当内容、日期或粗粒度天气变化（或文件不存在）时才重绘。"""
    global LAST_RENDERED_VERSION
    if data is None:
        data = load_data()
    weather_data = get_active_weather(data, force=force_weather)
    ver = compute_content_version(data, weather_data)
    if force or (not os.path.exists(SCREEN_IMAGE_PATH)) or (LAST_RENDERED_VERSION != ver):
        try:
            render_dashboard(data, SCREEN_IMAGE_PATH, weather_data=weather_data)
            LAST_RENDERED_VERSION = ver
        except Exception as e:
            print(f"Render error: {e}", file=sys.stderr)
    return ver, weather_data


def save_data(data, force_weather=False):
    data = normalize_data(data)
    data["updated_at"] = datetime.now(CST).strftime("%Y-%m-%d %H:%M")
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    ensure_screen_rendered(data, force=True, force_weather=force_weather)
    return data


def build_client_payload(data, weather_data=None, extra=None):
    """Return data enriched with current weather snapshot and vocab catalog/progress for Web UI."""
    if weather_data is None:
        weather_data = get_weather_data(data.get("weather") or {}, WEATHER_CACHE_PATH, force=False)
    out = copy.deepcopy(data)
    out["weather_live"] = weather_data
    out["today"] = datetime.now(CST).strftime("%Y-%m-%d")
    out["vocab_catalog"] = get_catalog()
    out["vocab_progress"] = get_vocab_progress(data)
    if extra:
        out.update(extra)
    return out


def fetch_word_definition(word):
    """Fetches word phonetic, translation, and example. Checks built-in PEP vocab first, then Youdao API."""
    clean_word = word.strip().lower()
    builtin = lookup_builtin_word(clean_word)
    if builtin:
        return builtin

    try:
        url = f"https://dict.youdao.com/suggest?q={urllib.parse.quote(clean_word)}&num=1&doctype=json"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            entries = data.get("data", {}).get("entries", [])
            if entries:
                entry = entries[0]
                explain = entry.get("explain", "")
                return {
                    "word": clean_word,
                    "phonetic": "",
                    "pos": "",
                    "trans": clean_trans(explain),
                    "example": "",
                    "example_cn": "",
                }
    except Exception:
        pass

    return {
        "word": clean_word,
        "phonetic": "",
        "pos": "",
        "trans": "",
        "example": "",
        "example_cn": "",
    }


# Ensure screen image exists on launch
ensure_screen_rendered(load_data(), force=not os.path.exists(SCREEN_IMAGE_PATH))

HTML_PAGE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <title>Kindle 同步看板 · 模块化管理中心</title>
  <style>
    :root {
      --bg: #f4f6f8;
      --card-bg: #ffffff;
      --text-main: #111827;
      --text-sub: #6b7280;
      --primary: #111827;
      --border: #e5e7eb;
      --accent: #2563eb;
      --radius: 14px;
      --danger: #ef4444;
      --success: #10b981;
    }
    * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
    html { scroll-behavior: smooth; }
    body {
      margin: 0;
      padding: 0;
      background: var(--bg);
      color: var(--text-main);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
      padding-bottom: 80px;
    }
    .header {
      background: #111827;
      color: #fff;
      padding: 16px 18px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      position: sticky;
      top: 0;
      z-index: 100;
      box-shadow: 0 2px 10px rgba(0,0,0,0.1);
    }
    .header h1 { margin: 0; font-size: 18px; font-weight: 700; display: flex; align-items: center; gap: 8px; }
    .header .badge { background: #374151; font-size: 11px; padding: 3px 8px; border-radius: 20px; color: #d1d5db; }

    .nav-strip {
      position: sticky;
      top: 56px;
      z-index: 90;
      background: rgba(244, 246, 248, 0.96);
      backdrop-filter: blur(6px);
      border-bottom: 1px solid var(--border);
      display: flex;
      gap: 8px;
      padding: 10px 14px;
      overflow-x: auto;
      scrollbar-width: none;
    }
    .nav-strip::-webkit-scrollbar { display: none; }
    .nav-pill {
      padding: 6px 12px;
      border-radius: 20px;
      background: #fff;
      border: 1px solid var(--border);
      color: #374151;
      font-size: 13px;
      font-weight: 600;
      text-decoration: none;
      white-space: nowrap;
      flex-shrink: 0;
    }
    .nav-pill:active { background: #111827; color: #fff; }

    .container { max-width: 640px; margin: 0 auto; padding: 14px; }

    .card {
      background: var(--card-bg);
      border-radius: var(--radius);
      padding: 16px;
      margin-bottom: 14px;
      box-shadow: 0 1px 3px rgba(0,0,0,0.05);
      border: 1px solid var(--border);
      scroll-margin-top: 116px;
    }
    .card-title {
      font-size: 16px;
      font-weight: 700;
      margin-bottom: 12px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
    }
    .action-btn {
      font-size: 13px;
      font-weight: 600;
      color: var(--accent);
      cursor: pointer;
      background: none;
      border: none;
      padding: 4px 8px;
    }

    /* Form controls */
    .input-row { display: flex; gap: 8px; margin-bottom: 10px; flex-wrap: wrap; }
    input[type="text"], input[type="date"], input[type="password"], select {
      flex: 1;
      min-width: 110px;
      padding: 10px 12px;
      border: 1px solid var(--border);
      border-radius: 10px;
      font-size: 14px;
      background: #fff;
      color: var(--text-main);
      outline: none;
    }
    input:focus, select:focus { border-color: var(--primary); }
    .btn {
      padding: 10px 14px;
      background: var(--primary);
      color: #fff;
      border: none;
      border-radius: 10px;
      font-size: 14px;
      font-weight: 600;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 4px;
      white-space: nowrap;
    }
    .btn-secondary { background: #e5e7eb; color: #374151; }
    .btn-sm { padding: 6px 10px; font-size: 12px; border-radius: 8px; }

    /* Presets & toggles */
    .preset-row { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }
    .preset-btn {
      padding: 7px 12px;
      border-radius: 999px;
      border: 1px solid #d1d5db;
      background: #f9fafb;
      color: #1f2937;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
    }
    .preset-btn:hover { background: #111827; color: #fff; border-color: #111827; }

    .chip-row { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }
    .toggle-chip {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 7px 11px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: #f9fafb;
      font-size: 13px;
      cursor: pointer;
      user-select: none;
    }
    .toggle-chip.active { background: #111827; color: #fff; border-color: #111827; }

    /* Widget layout list */
    .widget-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding: 10px 12px;
      border: 1px solid #d1d5db;
      border-radius: 10px;
      margin-bottom: 8px;
      background: #fff;
    }
    .widget-left { display: flex; align-items: center; gap: 10px; flex: 1; }
    .widget-order {
      width: 22px;
      height: 22px;
      border-radius: 6px;
      background: #111827;
      color: #fff;
      font-size: 12px;
      font-weight: 700;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }
    .widget-name { font-size: 14px; font-weight: 600; }
    .widget-controls { display: flex; align-items: center; gap: 6px; }
    .icon-btn {
      width: 30px;
      height: 30px;
      border-radius: 8px;
      border: 1px solid #d1d5db;
      background: #fff;
      color: #374151;
      font-size: 13px;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
    }
    .icon-btn:disabled { opacity: 0.35; cursor: not-allowed; }
    .icon-btn.remove-btn { color: #ef4444; border-color: #fecaca; background: #fef2f2; }
    .add-pool { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 6px; }
    .add-widget-btn {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 8px 12px;
      border-radius: 10px;
      border: 1px dashed #9ca3af;
      background: #f9fafb;
      color: #111827;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
    }
    .add-widget-btn:hover { background: #111827; color: #fff; border-style: solid; border-color: #111827; }
    .hidden-card { display: none !important; }

    /* Weather summary */
    .weather-banner {
      background: #f9fafb;
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px 14px;
      margin-bottom: 12px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
    }
    .city-chips { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 10px; }
    .city-chip {
      padding: 4px 10px;
      border-radius: 999px;
      background: #f3f4f6;
      border: 1px solid #e5e7eb;
      font-size: 12px;
      cursor: pointer;
    }

    /* Countdown items */
    .cd-item {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 10px 12px;
      border: 1px solid #e5e7eb;
      border-radius: 10px;
      margin-bottom: 8px;
      background: #f9fafb;
      gap: 10px;
    }
    .cd-badge {
      background: #111827;
      color: #fff;
      font-size: 11px;
      padding: 2px 7px;
      border-radius: 6px;
      margin-right: 6px;
    }

    /* Habits */
    .habit-item {
      border: 1px solid #e5e7eb;
      border-radius: 10px;
      padding: 12px;
      margin-bottom: 10px;
      background: #f9fafb;
    }
    .habit-top {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      margin-bottom: 10px;
    }
    .habit-dots {
      display: grid;
      grid-template-columns: repeat(7, 1fr);
      gap: 6px;
    }
    .habit-day-btn {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 4px;
      padding: 6px 2px;
      border-radius: 8px;
      border: 1px solid #e5e7eb;
      background: #fff;
      cursor: pointer;
      font-size: 11px;
      color: #4b5563;
    }
    .habit-day-btn.checked {
      background: #111827;
      border-color: #111827;
      color: #fff;
    }
    .habit-dot-circle {
      width: 18px;
      height: 18px;
      border-radius: 50%;
      border: 2px solid #9ca3af;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 11px;
      font-weight: 700;
    }
    .habit-day-btn.checked .habit-dot-circle {
      border-color: #fff;
      background: #fff;
      color: #111827;
    }

    /* Todo items */
    .todo-item {
      display: flex;
      align-items: center;
      padding: 10px 4px;
      border-bottom: 1px solid #f3f4f6;
      gap: 12px;
    }
    .todo-item:last-child { border-bottom: none; }
    .todo-checkbox {
      width: 24px;
      height: 24px;
      border-radius: 6px;
      border: 2px solid #d1d5db;
      display: flex;
      align-items: center;
      justify-content: center;
      cursor: pointer;
      flex-shrink: 0;
    }
    .todo-checkbox.checked { background: var(--primary); border-color: var(--primary); color: #fff; }
    .todo-text { flex: 1; font-size: 15px; line-height: 1.4; word-break: break-all; }
    .todo-text.done { text-decoration: line-through; color: var(--text-sub); }
    .del-btn { color: #9ca3af; cursor: pointer; background: none; border: none; padding: 6px; font-size: 16px; }
    .del-btn:hover { color: var(--danger); }

    /* Word card */
    .word-card {
      background: #f9fafb;
      border-radius: 10px;
      padding: 12px 14px;
      margin-bottom: 8px;
      border: 1px solid #e5e7eb;
      position: relative;
    }
    .word-header { display: flex; align-items: baseline; gap: 8px; margin-bottom: 4px; }
    .word-title { font-size: 19px; font-weight: 700; color: #111827; }
    .word-phonetic { font-size: 13px; color: #6b7280; font-family: monospace; }
    .word-trans { font-size: 14px; color: #1f2937; font-weight: 500; }
    .word-delete { position: absolute; top: 8px; right: 8px; }
    .vocab-panel {
      background: #f9fafb;
      border: 1px solid #e5e7eb;
      border-radius: 12px;
      padding: 12px;
      margin-bottom: 12px;
    }
    .vocab-meta-row {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 8px;
      font-size: 13px;
      color: #374151;
      margin: 8px 0 10px 0;
    }

    /* Preview */
    .preview-box { text-align: center; padding: 6px 0; }
    .preview-img {
      max-width: 100%;
      height: auto;
      border-radius: 8px;
      border: 2px solid #374151;
      box-shadow: 0 4px 12px rgba(0,0,0,0.14);
      background: #fff;
    }

    .toast {
      position: fixed;
      top: 18px;
      left: 50%;
      transform: translateX(-50%);
      background: rgba(17, 24, 39, 0.92);
      color: #fff;
      padding: 10px 20px;
      border-radius: 30px;
      font-size: 14px;
      z-index: 3000;
      opacity: 0;
      transition: opacity 0.25s;
      pointer-events: none;
    }
    .toast.show { opacity: 1; }

    .modal-overlay {
      position: fixed;
      inset: 0;
      background: rgba(17, 24, 39, 0.7);
      backdrop-filter: blur(4px);
      z-index: 2000;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 20px;
    }
    .modal-card {
      background: #fff;
      border-radius: 16px;
      padding: 26px 22px;
      width: 100%;
      max-width: 360px;
      text-align: center;
      box-shadow: 0 10px 25px rgba(0,0,0,0.25);
    }
  </style>
</head>
<body>
  <div class="header">
    <h1>📖 Kindle 同步看板</h1>
    <div style="display: flex; align-items: center; gap: 8px;">
      <span class="badge" id="kindleBatBadge">模块化低功耗 v2</span>
      <button class="action-btn" style="color: #d1d5db; font-size: 13px; padding: 2px 6px;" onclick="lockDashboard()">🔒 锁定</button>
    </div>
  </div>

  <div class="nav-strip" id="navStrip">
    <a class="nav-pill" href="#sec-layout">🧩 组合模块</a>
    <a class="nav-pill" href="#sec-preview">📱 实时预览</a>
  </div>

  <div class="container">
    <!-- 0. 模块化自定义布局 -->
    <div class="card" id="sec-layout">
      <div class="card-title">
        <span>🧩 自定义看板模块组合</span>
        <span style="font-size:12px; color:#6b7280; font-weight:400;">只显示你选中的功能</span>
      </div>
      <div style="font-size:12px; color:#6b7280; margin-bottom:6px;">一键预设灵感：</div>
      <div class="preset-row">
        <button class="preset-btn" onclick="applyPreset('daily')">🏠 日常桌面</button>
        <button class="preset-btn" onclick="applyPreset('study')">📚 学习背词</button>
        <button class="preset-btn" onclick="applyPreset('classic')">📄 经典极简</button>
        <button class="preset-btn" onclick="applyPreset('all')">✨ 全能展示</button>
      </div>

      <div style="font-size:12px; color:#6b7280; margin-bottom:6px;">顶部 / 底部配件：</div>
      <div class="chip-row" id="headerFooterChips"></div>

      <div style="font-size:12px; color:#6b7280; margin-bottom:6px;">已添加到看板的模块（从上到下显示）：</div>
      <div id="activeWidgetList"></div>

      <div id="addPoolWrap" style="margin-top: 12px;">
        <div style="font-size:12px; color:#6b7280; margin-bottom:6px;">点击添加更多模块到看板：</div>
        <div class="add-pool" id="availableWidgetPool"></div>
      </div>
    </div>

    <!-- 1. 天气设置（仅启用天气模块或顶部迷你天气时显示） -->
    <div class="card" id="sec-weather">
      <div class="card-title">
        <span>🌦️ 天气预报设置</span>
        <button class="action-btn" onclick="refreshWeatherNow()">🔄 立即刷新</button>
      </div>
      <div class="weather-banner" id="weatherBanner">正在加载天气状态...</div>
      <div class="city-chips">
        <span class="city-chip" onclick="quickCity('上海')">上海</span>
        <span class="city-chip" onclick="quickCity('北京')">北京</span>
        <span class="city-chip" onclick="quickCity('深圳')">深圳</span>
        <span class="city-chip" onclick="quickCity('杭州')">杭州</span>
        <span class="city-chip" onclick="quickCity('广州')">广州</span>
        <span class="city-chip" onclick="quickCity('成都')">成都</span>
        <span class="city-chip" onclick="quickCity('南京')">南京</span>
        <span class="city-chip" onclick="quickCity('武汉')">武汉</span>
      </div>
      <div class="input-row">
        <input type="text" id="weatherCityInput" placeholder="输入城市名（如 上海、杭州、苏州）..." onkeydown="if(event.key==='Enter') saveWeatherCity()">
        <select id="weatherTtlSelect" style="max-width:125px;">
          <option value="3600">1小时缓存</option>
          <option value="7200">2小时缓存</option>
          <option value="10800">3小时缓存</option>
          <option value="21600">6小时缓存</option>
        </select>
        <button class="btn" onclick="saveWeatherCity()">保存</button>
      </div>
    </div>

    <!-- 2. 倒数日管理 -->
    <div class="card" id="sec-countdown">
      <div class="card-title">
        <span>⏳ 倒数日与纪念日</span>
        <span style="font-size:12px; color:#6b7280; font-weight:400;">最多并排展示 3 项</span>
      </div>
      <div class="input-row">
        <input type="text" id="cdTitleInput" placeholder="事件名（如 考研、放假、早起）..." style="flex:1.4;">
        <input type="date" id="cdDateInput" style="flex:1;">
      </div>
      <div class="input-row">
        <select id="cdModeSelect">
          <option value="countdown">倒数日（距离目标还有 X 天）</option>
          <option value="countup">正数纪念（已坚持 / 已过去 X 天）</option>
        </select>
        <button class="btn" onclick="addCountdown()">添加事件</button>
      </div>
      <div id="countdownList"></div>
    </div>

    <!-- 3. 每日习惯打卡 -->
    <div class="card" id="sec-habits">
      <div class="card-title">
        <span>✅ 每日习惯打卡</span>
        <span style="font-size:12px; color:#6b7280; font-weight:400;">点圆点可打卡/补签</span>
      </div>
      <div class="input-row">
        <input type="text" id="habitInput" placeholder="添加习惯（如 背词、运动30分、早睡）..." onkeydown="if(event.key==='Enter') addHabit()">
        <button class="btn" onclick="addHabit()">添加</button>
      </div>
      <div id="habitList"></div>
    </div>

    <!-- 4. 待办事项模块 -->
    <div class="card" id="sec-todos">
      <div class="card-title">
        <span>📋 待办事项清单</span>
        <button class="action-btn" onclick="clearCompleted()">清理已完成</button>
      </div>
      <div class="input-row">
        <input type="text" id="todoInput" placeholder="输入新的待办事项..." onkeydown="if(event.key==='Enter') addTodo()">
        <button class="btn" onclick="addTodo()">添加</button>
      </div>
      <div id="todoList"></div>
    </div>

    <!-- 5. 重点生词模块 -->
    <div class="card" id="sec-words">
      <div class="card-title">
        <span>🔤 重点生词管理</span>
        <span style="font-size:12px; color:#6b7280; font-weight:400;">人教版分级词库</span>
      </div>
      <div class="vocab-panel">
        <div class="input-row" style="margin-bottom:8px;">
          <select id="vocabBookSelect" onchange="onVocabBookChange()"></select>
          <select id="vocabUnitSelect" onchange="saveVocabScope()"></select>
        </div>
        <div class="vocab-meta-row">
          <label style="display:inline-flex; align-items:center; gap:6px; cursor:pointer; font-weight:600;">
            <input type="checkbox" id="vocabNoRepeat" onchange="saveVocabScope()" style="width:16px; height:16px; accent-color:#111827;">
            <span>随机不重复</span>
          </label>
          <div style="display:flex; align-items:center; gap:8px;">
            <span id="vocabProgressText" style="color:#6b7280; font-size:12px;">已学 0 / 0 词</span>
            <button class="action-btn" style="padding:2px 6px; font-size:12px;" onclick="resetVocabProgress()">重置进度</button>
          </div>
        </div>
        <div class="input-row" style="margin-bottom:0;">
          <button class="btn" style="flex:1.6;" onclick="shuffleWordBatch()">🎲 换一批 (6个不重复)</button>
          <button class="btn btn-secondary" style="flex:1;" onclick="addRandomWord()">＋ 抽 1 个</button>
        </div>
      </div>
      <div class="input-row">
        <input type="text" id="wordInput" placeholder="也可手动输入英文单词添加..." onkeydown="if(event.key==='Enter') addWord()">
        <button class="btn" onclick="addWord()">添加</button>
      </div>
      <div id="wordList"></div>
    </div>

    <!-- 6. 便签与鼓励语 -->
    <div class="card" id="sec-note">
      <div class="card-title">
        <span>💡 底部便签 / 鼓励语</span>
        <button class="action-btn" onclick="saveNote()">保存便签</button>
      </div>
      <div class="input-row">
        <input type="text" id="noteInput" placeholder="写一句鼓励语或备忘..." onkeydown="if(event.key==='Enter') saveNote()">
        <button class="btn btn-secondary" onclick="saveNote()">更新</button>
      </div>
    </div>

    <!-- 7. Kindle 墨水屏实时效果预览 -->
    <div class="card" id="sec-preview">
      <div class="card-title">
        <span>📱 Kindle 墨水屏实时呈现效果</span>
        <button class="action-btn" onclick="refreshPreview(true)">强制刷新预览</button>
      </div>
      <div class="preview-box">
        <img id="screenPreview" class="preview-img" src="./screen.png" alt="Kindle 墨水屏预览">
      </div>
    </div>
  </div>

  <div id="toast" class="toast">操作成功</div>

  <!-- 管理密码验证弹窗 -->
  <div id="authModal" class="modal-overlay" style="display: none;">
    <div class="modal-card">
      <div style="font-size:36px; margin-bottom:8px;">🔐</div>
      <h2 style="margin: 0 0 6px 0; font-size: 18px;">Kindle 看板管理验证</h2>
      <p style="color: #6b7280; font-size: 13px; margin: 0 0 16px 0;">请输入管理密码以查看与修改看板内容</p>
      <input type="password" id="authPasswordInput" placeholder="输入管理密码..." style="width: 100%; margin-bottom: 6px;" onkeydown="if(event.key==='Enter') submitAuth()">
      <div id="authError" style="color: #ef4444; font-size: 13px; min-height: 18px; margin-bottom: 10px;"></div>
      <button class="btn" style="width: 100%;" onclick="submitAuth()">验证并解锁</button>
    </div>
  </div>

  <script>
    const TOKEN_KEY = 'kindle_board_token';
    const WIDGET_LABELS = {
      weather: { icon: '🌦️', name: '天气预报卡片', maxOpts: null },
      countdown: { icon: '⏳', name: '倒数日与纪念日', maxOpts: [1, 2, 3] },
      habits: { icon: '✅', name: '每日习惯打卡', maxOpts: [2, 3, 4, 5] },
      words: { icon: '🔤', name: '今日重点生词', maxOpts: [2, 4, 6] },
      todos: { icon: '📋', name: '待办事项清单', maxOpts: [3, 4, 5, 6, 8] }
    };

    let appData = { todos: [], words: [], note: '', countdowns: [], habits: [], weather: {}, layout: { header: {}, widgets: [], footer: {} } };

    function getAuthToken() { return localStorage.getItem(TOKEN_KEY) || ''; }
    function showAuthModal(errMsg = '') {
      document.getElementById('authError').innerText = errMsg;
      document.getElementById('authModal').style.display = 'flex';
      setTimeout(() => { const el = document.getElementById('authPasswordInput'); if (el) el.focus(); }, 100);
    }
    function hideAuthModal() {
      document.getElementById('authModal').style.display = 'none';
      document.getElementById('authError').innerText = '';
      document.getElementById('authPasswordInput').value = '';
    }
    function lockDashboard() {
      localStorage.removeItem(TOKEN_KEY);
      showAuthModal();
      showToast('已锁定管理面板');
    }

    async function submitAuth() {
      const password = document.getElementById('authPasswordInput').value.trim();
      if (!password) { document.getElementById('authError').innerText = '请输入管理密码'; return; }
      try {
        const res = await fetch('./api/auth', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({ password })
        });
        const data = await res.json();
        if (res.ok && data.ok) {
          localStorage.setItem(TOKEN_KEY, data.token || password);
          hideAuthModal();
          showToast('验证通过，已解锁');
          await loadData();
        } else {
          document.getElementById('authError').innerText = data.error || '密码错误，请重试';
        }
      } catch (e) {
        document.getElementById('authError').innerText = '网络连接失败，请重试';
      }
    }

    async function apiRequest(url, method = 'GET', body = null) {
      const token = getAuthToken();
      const headers = {'Content-Type': 'application/json'};
      if (token) headers['X-Auth-Token'] = token;
      const opts = { method, headers };
      if (body) opts.body = JSON.stringify(body);
      const res = await fetch(url, opts);
      if (res.status === 401) {
        showAuthModal('密码未设置或已失效，请重新输入');
        throw new Error('Unauthorized');
      }
      const json = await res.json();
      if (!res.ok) throw new Error(json.error || '请求失败');
      return json;
    }

    function showToast(msg) {
      const toast = document.getElementById('toast');
      toast.innerText = msg;
      toast.classList.add('show');
      setTimeout(() => toast.classList.remove('show'), 2200);
    }

    function escapeHtml(str) {
      return String(str || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    }

    async function loadData() {
      if (!getAuthToken()) { showAuthModal(); return; }
      try {
        appData = await apiRequest('./api/data');
        hideAuthModal();
        renderUI();
      } catch (e) { console.error(e); }
    }

    function getRecent7Days() {
      const baseStr = appData.today || new Date().toISOString().slice(0, 10);
      const parts = baseStr.split('-').map(Number);
      const baseDate = new Date(parts[0], parts[1] - 1, parts[2]);
      const wd = ['日', '一', '二', '三', '四', '五', '六'];
      const arr = [];
      for (let i = 6; i >= 0; i--) {
        const d = new Date(baseDate);
        d.setDate(baseDate.getDate() - i);
        const y = d.getFullYear();
        const m = String(d.getMonth() + 1).padStart(2, '0');
        const day = String(d.getDate()).padStart(2, '0');
        arr.push({ str: `${y}-${m}-${day}`, label: i === 0 ? '今' : wd[d.getDay()] });
      }
      return arr;
    }

    function renderUI() {
      const ks = appData.kindle_status || {};
      const batBadge = document.getElementById('kindleBatBadge');
      if (batBadge) {
        if (ks.battery !== undefined && ks.battery !== null) {
          batBadge.innerText = `🔋 Kindle ${ks.battery}%`;
          batBadge.title = ks.last_seen ? `上次同步：${ks.last_seen}` : '';
        } else {
          batBadge.innerText = '模块化低功耗 v2';
        }
      }
      renderLayoutUI();
      renderWeatherUI();
      renderCountdownsUI();
      renderHabitsUI();
      renderTodosUI();
      renderWordsUI();
      document.getElementById('noteInput').value = appData.note || '';
      refreshPreview(false);
    }

    function renderLayoutUI() {
      const layout = appData.layout || { header: {}, widgets: [], footer: {} };
      const hdr = layout.header || {};
      const ftr = layout.footer || {};

      const chips = [
        { key: 'show_lunar', scope: 'header', label: '📅 农历/节气', val: !!hdr.show_lunar },
        { key: 'show_year_progress', scope: 'header', label: '📊 年度进度条', val: !!hdr.show_year_progress },
        { key: 'show_mini_weather', scope: 'header', label: '🌤️ 顶部迷你天气', val: !!hdr.show_mini_weather },
        { key: 'show_note', scope: 'footer', label: '💡 底部便签', val: ftr.show_note !== false }
      ];
      document.getElementById('headerFooterChips').innerHTML = chips.map(c => `
        <div class="toggle-chip ${c.val ? 'active' : ''}" onclick="toggleChrome('${c.scope}', '${c.key}')">
          <span>${c.val ? '✓' : '○'}</span><span>${c.label}</span>
        </div>
      `).join('');

      const widgets = layout.widgets || [];
      const activeList = widgets.map((w, idx) => ({ w, idx })).filter(x => x.w.enabled);
      const inactiveList = widgets.map((w, idx) => ({ w, idx })).filter(x => !x.w.enabled);

      // 1. Render active widgets in display order
      const activeEl = document.getElementById('activeWidgetList');
      if (!activeList.length) {
        activeEl.innerHTML = '<div style="color:#9ca3af; font-size:13px; text-align:center; padding:12px; border:1px dashed #d1d5db; border-radius:10px;">尚未添加模块，请从下方点击添加你想要显示的功能</div>';
      } else {
        activeEl.innerHTML = activeList.map((item, pos) => {
          const w = item.w;
          const meta = WIDGET_LABELS[w.id] || { icon: '📦', name: w.id, maxOpts: null };
          const maxSel = meta.maxOpts ? `
            <select style="width:74px; min-width:74px; padding:5px 6px; font-size:12px;" onchange="changeWidgetMax('${w.id}', this.value)">
              ${meta.maxOpts.map(n => `<option value="${n}" ${Number(w.max_items) === n ? 'selected' : ''}>${n} 条</option>`).join('')}
            </select>
          ` : '';
          return `
            <div class="widget-row">
              <div class="widget-left">
                <span class="widget-order">${pos + 1}</span>
                <span class="widget-name">${meta.icon} ${meta.name}</span>
              </div>
              <div class="widget-controls">
                ${maxSel}
                <button class="icon-btn" onclick="moveActiveWidget('${w.id}', -1)" ${pos === 0 ? 'disabled' : ''} title="上移">↑</button>
                <button class="icon-btn" onclick="moveActiveWidget('${w.id}', 1)" ${pos === activeList.length - 1 ? 'disabled' : ''} title="下移">↓</button>
                <button class="icon-btn remove-btn" onclick="setWidgetEnabled('${w.id}', false)" title="从看板移除">✕</button>
              </div>
            </div>
          `;
        }).join('');
      }

      // 2. Render available (unselected) widgets pool
      const poolWrap = document.getElementById('addPoolWrap');
      const poolEl = document.getElementById('availableWidgetPool');
      if (!inactiveList.length) {
        poolWrap.style.display = 'none';
      } else {
        poolWrap.style.display = 'block';
        poolEl.innerHTML = inactiveList.map(({ w }) => {
          const meta = WIDGET_LABELS[w.id] || { icon: '📦', name: w.id };
          return `<button class="add-widget-btn" onclick="setWidgetEnabled('${w.id}', true)"><span>＋</span><span>${meta.icon} ${meta.name}</span></button>`;
        }).join('');
      }

      // 3. Dynamically show ONLY the editor cards & nav links for enabled widgets/accessories
      const enabledSet = new Set(activeList.map(x => x.w.id));
      const needWeather = enabledSet.has('weather') || !!hdr.show_mini_weather;
      const needNote = ftr.show_note !== false;

      const secMap = {
        weather: { elId: 'sec-weather', show: needWeather, nav: '🌦️ 天气' },
        countdown: { elId: 'sec-countdown', show: enabledSet.has('countdown'), nav: '⏳ 倒数日' },
        habits: { elId: 'sec-habits', show: enabledSet.has('habits'), nav: '✅ 习惯打卡' },
        todos: { elId: 'sec-todos', show: enabledSet.has('todos'), nav: '📋 待办' },
        words: { elId: 'sec-words', show: enabledSet.has('words'), nav: '🔤 生词' },
        note: { elId: 'sec-note', show: needNote, nav: '💡 便签' }
      };

      const container = document.querySelector('.container');
      const previewCard = document.getElementById('sec-preview');

      // Reorder active editor cards to match the user's chosen widget order!
      const orderedKeys = [];
      activeList.forEach(({ w }) => {
        if (secMap[w.id] && !orderedKeys.includes(w.id)) orderedKeys.push(w.id);
      });
      if (needWeather && !orderedKeys.includes('weather')) orderedKeys.unshift('weather');
      if (needNote) orderedKeys.push('note');

      Object.keys(secMap).forEach(k => {
        const el = document.getElementById(secMap[k].elId);
        if (!el) return;
        if (secMap[k].show) el.classList.remove('hidden-card');
        else el.classList.add('hidden-card');
      });

      orderedKeys.forEach(k => {
        const el = document.getElementById(secMap[k].elId);
        if (el && container && previewCard) {
          container.insertBefore(el, previewCard);
        }
      });

      // Rebuild top nav pills to only include currently visible sections
      const navLinks = ['<a class="nav-pill" href="#sec-layout">🧩 组合模块</a>'];
      orderedKeys.forEach(k => {
        navLinks.push(`<a class="nav-pill" href="#${secMap[k].elId}">${secMap[k].nav}</a>`);
      });
      navLinks.push('<a class="nav-pill" href="#sec-preview">📱 实时预览</a>');
      document.getElementById('navStrip').innerHTML = navLinks.join('');
    }

    async function saveLayout(newLayout, msg = '布局已更新') {
      appData = await apiRequest('./api/layout', 'POST', { action: 'update', layout: newLayout });
      renderUI();
      showToast(msg);
    }

    async function applyPreset(presetName) {
      appData = await apiRequest('./api/layout', 'POST', { action: 'preset', preset: presetName });
      renderUI();
      showToast('已套用预设组合');
    }

    function toggleChrome(scope, key) {
      const nl = JSON.parse(JSON.stringify(appData.layout));
      nl[scope] = nl[scope] || {};
      nl[scope][key] = !nl[scope][key];
      saveLayout(nl);
    }

    function setWidgetEnabled(wid, enabled) {
      const nl = JSON.parse(JSON.stringify(appData.layout));
      const idx = nl.widgets.findIndex(w => w.id === wid);
      if (idx === -1) return;
      const [item] = nl.widgets.splice(idx, 1);
      item.enabled = !!enabled;
      if (enabled) {
        // Place newly added widget at the end of enabled widgets
        const lastEnabledIdx = nl.widgets.reduce((acc, w, i) => w.enabled ? i : acc, -1);
        nl.widgets.splice(lastEnabledIdx + 1, 0, item);
      } else {
        nl.widgets.push(item);
      }
      saveLayout(nl, enabled ? '已添加到看板' : '已从看板移除');
    }

    function changeWidgetMax(wid, val) {
      const nl = JSON.parse(JSON.stringify(appData.layout));
      const target = nl.widgets.find(w => w.id === wid);
      if (!target) return;
      target.max_items = parseInt(val, 10);
      saveLayout(nl);
    }

    function moveActiveWidget(wid, delta) {
      const nl = JSON.parse(JSON.stringify(appData.layout));
      const enabledWidgets = nl.widgets.filter(w => w.enabled);
      const disabledWidgets = nl.widgets.filter(w => !w.enabled);
      const pos = enabledWidgets.findIndex(w => w.id === wid);
      const nextPos = pos + delta;
      if (pos === -1 || nextPos < 0 || nextPos >= enabledWidgets.length) return;
      const tmp = enabledWidgets[pos];
      enabledWidgets[pos] = enabledWidgets[nextPos];
      enabledWidgets[nextPos] = tmp;
      nl.widgets = enabledWidgets.concat(disabledWidgets);
      saveLayout(nl, '模块顺序已调整');
    }

    function renderWeatherUI() {
      const wCfg = appData.weather || { city: '上海', cache_ttl: 7200 };
      const wLive = appData.weather_live || {};
      document.getElementById('weatherCityInput').value = wCfg.city || '上海';
      document.getElementById('weatherTtlSelect').value = String(wCfg.cache_ttl || 7200);

      const banner = document.getElementById('weatherBanner');
      if (wLive.ok) {
        banner.innerHTML = `
          <div>
            <div style="font-size:17px; font-weight:700;">${escapeHtml(wLive.city)} · ${wLive.temp}°C ${escapeHtml(wLive.desc)}</div>
            <div style="font-size:12px; color:#6b7280; margin-top:3px;">今日 ${wLive.today_min}°~${wLive.today_max}° · 湿度 ${wLive.humidity}% · 降水 ${wLive.rain_prob}%</div>
          </div>
          <div style="font-size:12px; color:#6b7280;">缓存于 ${escapeHtml(wLive.fetched_str || '--')}</div>
        `;
      } else {
        banner.innerHTML = `<span style="color:#ef4444; font-size:13px;">${escapeHtml(wLive.error || '尚未拉取天气数据')}</span>`;
      }
    }

    function quickCity(city) {
      document.getElementById('weatherCityInput').value = city;
      saveWeatherCity();
    }

    async function saveWeatherCity() {
      const city = document.getElementById('weatherCityInput').value.trim();
      const cache_ttl = parseInt(document.getElementById('weatherTtlSelect').value, 10) || 7200;
      if (!city) return;
      showToast('正在获取城市天气...');
      try {
        appData = await apiRequest('./api/weather', 'POST', { action: 'set_city', city, cache_ttl });
        renderUI();
        showToast(`已切换至「${city}」`);
      } catch (e) {
        showToast(e.message || '城市天气获取失败');
      }
    }

    async function refreshWeatherNow() {
      showToast('正在刷新天气...');
      appData = await apiRequest('./api/weather', 'POST', { action: 'refresh' });
      renderUI();
      showToast('天气已刷新');
    }

    function renderCountdownsUI() {
      const list = document.getElementById('countdownList');
      const rawItems = appData.countdowns || [];
      if (!rawItems.length) {
        list.innerHTML = '<div style="color:#9ca3af; font-size:13px; text-align:center; padding:12px 0;">暂无倒数日事件</div>';
        return;
      }
      const todayStr = appData.today || new Date().toISOString().slice(0, 10);
      const todayMs = new Date(todayStr + 'T00:00:00').getTime();
      const getSortScore = (c) => {
        const targetMs = new Date((c.date || todayStr) + 'T00:00:00').getTime();
        const diff = Math.round((targetMs - todayMs) / 86400000);
        if (c.mode === 'countup') return [1, diff];
        if (diff >= 0) return [0, diff];
        return [2, Math.abs(diff)];
      };
      const items = [...rawItems].sort((a, b) => {
        const sa = getSortScore(a), sb = getSortScore(b);
        return sa[0] !== sb[0] ? sa[0] - sb[0] : sa[1] - sb[1];
      });
      list.innerHTML = items.map(c => {
        const targetMs = new Date((c.date || todayStr) + 'T00:00:00').getTime();
        const diff = Math.round((targetMs - todayMs) / 86400000);
        let badge = '还有', days = diff;
        if (c.mode === 'countup') { badge = '已坚持'; days = Math.max(0, -diff); }
        else if (diff === 0) { badge = '就是今天'; days = 0; }
        else if (diff < 0) { badge = '已过去'; days = Math.abs(diff); }
        return `
          <div class="cd-item">
            <div>
              <div><span class="cd-badge">${badge}</span><strong>${escapeHtml(c.title)}</strong></div>
              <div style="font-size:12px; color:#6b7280; margin-top:3px;">${escapeHtml(c.date)}</div>
            </div>
            <div style="display:flex; align-items:center; gap:10px;">
              <span style="font-size:20px; font-weight:800;">${days}<span style="font-size:12px; font-weight:500;"> 天</span></span>
              <button class="del-btn" onclick="deleteCountdown('${c.id}')">✕</button>
            </div>
          </div>
        `;
      }).join('');
    }

    async function addCountdown() {
      const title = document.getElementById('cdTitleInput').value.trim();
      const date = document.getElementById('cdDateInput').value;
      const mode = document.getElementById('cdModeSelect').value;
      if (!title || !date) { showToast('请填写事件名和日期'); return; }
      document.getElementById('cdTitleInput').value = '';
      appData = await apiRequest('./api/countdown', 'POST', { action: 'add', title, date, mode });
      renderUI();
      showToast('已添加倒数日');
    }

    async function deleteCountdown(id) {
      appData = await apiRequest('./api/countdown', 'POST', { action: 'delete', id });
      renderUI();
      showToast('已删除倒数日');
    }

    function renderHabitsUI() {
      const list = document.getElementById('habitList');
      const items = appData.habits || [];
      if (!items.length) {
        list.innerHTML = '<div style="color:#9ca3af; font-size:13px; text-align:center; padding:12px 0;">暂无习惯项，添加一个开始坚持吧</div>';
        return;
      }
      const days7 = getRecent7Days();
      const todayStr = days7[6].str;
      list.innerHTML = items.map(h => {
        const recSet = new Set(h.records || []);
        const doneToday = recSet.has(todayStr);
        return `
          <div class="habit-item">
            <div class="habit-top">
              <strong style="font-size:15px;">${escapeHtml(h.name)}</strong>
              <div style="display:flex; align-items:center; gap:6px;">
                <button class="btn btn-sm ${doneToday ? '' : 'btn-secondary'}" onclick="toggleHabit('${h.id}', '${todayStr}')">
                  ${doneToday ? '✓ 今日已打卡' : '今日打卡'}
                </button>
                <button class="del-btn" onclick="deleteHabit('${h.id}')">✕</button>
              </div>
            </div>
            <div class="habit-dots">
              ${days7.map(d => {
                const ck = recSet.has(d.str);
                return `
                  <div class="habit-day-btn ${ck ? 'checked' : ''}" onclick="toggleHabit('${h.id}', '${d.str}')">
                    <span>${d.label}</span>
                    <div class="habit-dot-circle">${ck ? '✓' : ''}</div>
                  </div>
                `;
              }).join('')}
            </div>
          </div>
        `;
      }).join('');
    }

    async function addHabit() {
      const inp = document.getElementById('habitInput');
      const name = inp.value.trim();
      if (!name) return;
      inp.value = '';
      appData = await apiRequest('./api/habit', 'POST', { action: 'add', name });
      renderUI();
      showToast('已添加习惯');
    }

    async function toggleHabit(id, dateStr) {
      appData = await apiRequest('./api/habit', 'POST', { action: 'toggle', id, date: dateStr });
      renderUI();
      showToast('打卡状态已更新');
    }

    async function deleteHabit(id) {
      appData = await apiRequest('./api/habit', 'POST', { action: 'delete', id });
      renderUI();
      showToast('已删除习惯');
    }

    function renderTodosUI() {
      const todoList = document.getElementById('todoList');
      if (!appData.todos || !appData.todos.length) {
        todoList.innerHTML = '<div style="color:#9ca3af; font-size:13px; text-align:center; padding:12px 0;">当前暂无待办事项</div>';
        return;
      }
      todoList.innerHTML = appData.todos.map(t => `
        <div class="todo-item">
          <div class="todo-checkbox ${t.done ? 'checked' : ''}" onclick="toggleTodo('${t.id}')">${t.done ? '✓' : ''}</div>
          <div class="todo-text ${t.done ? 'done' : ''}">${escapeHtml(t.text)}</div>
          <button class="del-btn" onclick="deleteTodo('${t.id}')">✕</button>
        </div>
      `).join('');
    }

    function renderWordsUI() {
      // 1. Render book & unit selectors
      const catalog = appData.vocab_catalog || [];
      const vs = appData.vocab_state || { book: 'pep_3a', unit: 'all', no_repeat: true };
      const prog = appData.vocab_progress || { seen: 0, total: 0 };

      const bookSel = document.getElementById('vocabBookSelect');
      const unitSel = document.getElementById('vocabUnitSelect');
      if (bookSel && catalog.length) {
        bookSel.innerHTML = catalog.map(b =>
          `<option value="${escapeHtml(b.id)}" ${b.id === vs.book ? 'selected' : ''}>${escapeHtml(b.name)} (${b.count}词)</option>`
        ).join('');

        const curBook = catalog.find(b => b.id === vs.book) || catalog[0];
        if (unitSel && curBook) {
          const opts = [`<option value="all" ${vs.unit === 'all' ? 'selected' : ''}>整册随机 (${curBook.count}词)</option>`];
          (curBook.units || []).forEach(u => {
            opts.push(`<option value="${escapeHtml(u.id)}" ${u.id === vs.unit ? 'selected' : ''}>${escapeHtml(u.name)} (${u.count}词)</option>`);
          });
          unitSel.innerHTML = opts.join('');
        }
      }

      const nrCb = document.getElementById('vocabNoRepeat');
      if (nrCb) nrCb.checked = vs.no_repeat !== false;
      const progEl = document.getElementById('vocabProgressText');
      if (progEl) {
        progEl.innerText = vs.no_repeat !== false
          ? `本范围已学 ${prog.seen} / ${prog.total} 词`
          : `本范围共 ${prog.total} 词 (纯随机)`;
      }

      // 2. Render current words list
      const wordList = document.getElementById('wordList');
      if (!appData.words || !appData.words.length) {
        wordList.innerHTML = '<div style="color:#9ca3af; font-size:13px; text-align:center; padding:12px 0;">暂无生词，点击上方“换一批”或手动输入添加</div>';
        return;
      }
      wordList.innerHTML = appData.words.map((w, index) => `
        <div class="word-card">
          <button class="del-btn word-delete" onclick="deleteWord(${index})">✕</button>
          <div class="word-header">
            <span class="word-title">${escapeHtml(w.word)}</span>
            <span class="word-phonetic">${escapeHtml(w.phonetic || '')}</span>
          </div>
          <div class="word-trans">${escapeHtml(w.pos || '')} ${escapeHtml(w.trans || '')}</div>
        </div>
      `).join('');
    }

    async function onVocabBookChange() {
      const book = document.getElementById('vocabBookSelect').value;
      const no_repeat = document.getElementById('vocabNoRepeat').checked;
      appData = await apiRequest('./api/word', 'POST', { action: 'set_scope', book, unit: 'all', no_repeat });
      renderUI();
      showToast('已切换词库范围');
    }

    async function saveVocabScope() {
      const book = document.getElementById('vocabBookSelect').value;
      const unit = document.getElementById('vocabUnitSelect').value;
      const no_repeat = document.getElementById('vocabNoRepeat').checked;
      appData = await apiRequest('./api/word', 'POST', { action: 'set_scope', book, unit, no_repeat });
      renderUI();
    }

    async function shuffleWordBatch() {
      const book = document.getElementById('vocabBookSelect').value;
      const unit = document.getElementById('vocabUnitSelect').value;
      const no_repeat = document.getElementById('vocabNoRepeat').checked;
      const res = await apiRequest('./api/word', 'POST', { action: 'shuffle_batch', book, unit, no_repeat, count: 6 });
      appData = res;
      renderUI();
      if (res.round_completed) {
        showToast('🎉 本范围已学完一轮，已自动开启新一轮！');
      } else {
        showToast('已换一批 6 个新单词');
      }
    }

    async function resetVocabProgress() {
      const book = document.getElementById('vocabBookSelect').value;
      const unit = document.getElementById('vocabUnitSelect').value;
      appData = await apiRequest('./api/word', 'POST', { action: 'reset_progress', book, unit });
      renderUI();
      showToast('已重置当前范围学习进度');
    }

    async function addTodo() {
      const inp = document.getElementById('todoInput');
      const text = inp.value.trim();
      if (!text) return;
      inp.value = '';
      appData = await apiRequest('./api/todo', 'POST', { action: 'add', text });
      renderUI();
      showToast('已添加待办并同步');
    }
    async function toggleTodo(id) {
      appData = await apiRequest('./api/todo', 'POST', { action: 'toggle', id });
      renderUI();
    }
    async function deleteTodo(id) {
      appData = await apiRequest('./api/todo', 'POST', { action: 'delete', id });
      renderUI();
      showToast('已删除待办');
    }
    async function clearCompleted() {
      appData = await apiRequest('./api/todo', 'POST', { action: 'clear_done' });
      renderUI();
      showToast('已清理已完成事项');
    }

    async function addWord() {
      const inp = document.getElementById('wordInput');
      const word = inp.value.trim();
      if (!word) return;
      inp.value = '';
      showToast('正在联网解析单词...');
      appData = await apiRequest('./api/word', 'POST', { action: 'add', word });
      renderUI();
      showToast('单词添加成功');
    }
    async function addRandomWord() {
      const book = document.getElementById('vocabBookSelect')?.value;
      const unit = document.getElementById('vocabUnitSelect')?.value;
      const no_repeat = document.getElementById('vocabNoRepeat')?.checked;
      const res = await apiRequest('./api/word', 'POST', { action: 'random', book, unit, no_repeat });
      appData = res;
      renderUI();
      showToast(res.round_completed ? '🎉 已学完一轮并抽取新词' : '已抽取 1 个新单词');
    }
    async function deleteWord(index) {
      appData = await apiRequest('./api/word', 'POST', { action: 'delete', index });
      renderUI();
      showToast('生词已移除');
    }

    async function saveNote() {
      const note = document.getElementById('noteInput').value.trim();
      appData = await apiRequest('./api/note', 'POST', { note });
      renderUI();
      showToast('便签已保存');
    }

    function refreshPreview(force = false) {
      const img = document.getElementById('screenPreview');
      img.src = `./screen.png?t=${Date.now()}${force ? '&force=1' : ''}`;
    }

    // Set default date picker to 30 days ahead
    const d30 = new Date(Date.now() + 30 * 86400000);
    document.getElementById('cdDateInput').value = d30.toISOString().slice(0, 10);

    loadData();
  </script>
</body>
</html>
"""


class KindleDashboardHandler(BaseHTTPRequestHandler):
    def do_HEAD(self):
        self._handle_get(send_body=False)

    def do_GET(self):
        self._handle_get(send_body=True)

    def log_message(self, format, *args):
        sys.stderr.write("%s - - [%s] %s\n" % (self.address_string(), self.log_date_time_string(), format % args))

    def is_authenticated(self):
        token = self.headers.get("X-Auth-Token")
        if not token:
            auth = self.headers.get("Authorization", "")
            if auth.startswith("Bearer "):
                token = auth[7:].strip()
        if not token:
            url = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(url.query)
            if "token" in q and q["token"]:
                token = q["token"][0]
        return token == ADMIN_PASSWORD

    def _send_unauthorized(self):
        body = json.dumps({"ok": False, "error": "Unauthorized", "message": "需要输入管理密码"}).encode("utf-8")
        self.send_response(401)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _normalize_path(self):
        url = urllib.parse.urlparse(self.path)
        raw_path = url.path
        if raw_path.startswith("/kindle/"):
            path = raw_path[len("/kindle"):]
        elif raw_path == "/kindle":
            path = ""
        else:
            path = raw_path
        return path.rstrip("/"), urllib.parse.parse_qs(url.query)

    def _handle_get(self, send_body=True):
        path, query = self._normalize_path()

        if path in ("", "/index.html"):
            body = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            if send_body:
                self.wfile.write(body)
            return

        elif path in ("/view", "/k"):
            view_html = """<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>Kindle Board</title>
  <style>
    html, body { margin:0; padding:0; width:100%; height:100%; background:#fff; overflow:hidden; }
    img { width:100%; height:100%; object-fit:contain; display:block; }
  </style>
</head>
<body>
  <img id="screen" src="./screen.png">
  <script>
    var lastVer = '';
    setInterval(function() {
      var xhr = new XMLHttpRequest();
      xhr.open('GET', './version?t=' + new Date().getTime(), true);
      xhr.onreadystatechange = function() {
        if (xhr.readyState === 4 && xhr.status === 200) {
          var v = (xhr.responseText || '').trim();
          if (v && v !== lastVer) {
            lastVer = v;
            document.getElementById('screen').src = './screen.png?v=' + encodeURIComponent(v);
          }
        }
      };
      xhr.send();
    }, 60000);
  </script>
</body>
</html>"""
            body = view_html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            if send_body:
                self.wfile.write(body)
            return

        elif path == "/version":
            data = load_data()
            data, _ = record_kindle_battery(data, query)
            weather_data = get_active_weather(data, force=False)
            ver = compute_content_version(data, weather_data)
            body = (ver + "\n").encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("ETag", f'"{ver}"')
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.end_headers()
            if send_body:
                self.wfile.write(body)
            return

        elif path == "/api/version":
            data = load_data()
            data, _ = record_kindle_battery(data, query)
            weather_data = get_active_weather(data, force=False)
            ver = compute_content_version(data, weather_data)
            payload = {
                "version": ver,
                "date": datetime.now(CST).strftime("%Y-%m-%d"),
                "updated_at": data.get("updated_at", ""),
                "battery": (data.get("kindle_status") or {}).get("battery"),
            }
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("ETag", f'"{ver}"')
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.end_headers()
            if send_body:
                self.wfile.write(body)
            return

        elif path in ("/screen.png", "/dashboard.png"):
            force = "force" in query
            data = load_data()
            data, bat_changed = record_kindle_battery(data, query)
            ver, _ = ensure_screen_rendered(data, force=force or bat_changed)
            etag = f'"{ver}"'

            if not force:
                inm = (self.headers.get("If-None-Match") or "").strip()
                if inm and inm.strip('"').replace("W/", "").strip('"') == ver:
                    self.send_response(304)
                    self.send_header("ETag", etag)
                    self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                    self.end_headers()
                    return

            try:
                with open(SCREEN_IMAGE_PATH, "rb") as f:
                    content = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(content)))
                self.send_header("ETag", etag)
                self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                self.end_headers()
                if send_body:
                    self.wfile.write(content)
            except Exception as e:
                self.send_error(500, f"Image read error: {e}")
            return

        elif path == "/kindle-files.zip":
            zip_path = os.path.join(DATA_DIR, "kindle-files.zip")
            if not os.path.exists(zip_path):
                zip_path = os.path.join(BASE_DIR, "kindle-files.zip")
            if os.path.exists(zip_path):
                with open(zip_path, "rb") as f:
                    content = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", 'attachment; filename="kindle-files.zip"')
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                if send_body:
                    self.wfile.write(content)
            else:
                self.send_error(404, "Zip Not Found")
            return

        elif path == "/api/data":
            if not self.is_authenticated():
                self._send_unauthorized()
                return
            data = load_data()
            payload = build_client_payload(data)
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            if send_body:
                self.wfile.write(body)
            return

        else:
            self.send_error(404, "Not Found")

    def do_POST(self):
        path, _ = self._normalize_path()

        content_len = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_len).decode("utf-8") if content_len > 0 else ""
        try:
            req_json = json.loads(body) if body else {}
        except Exception:
            req_json = {}

        if path == "/api/auth":
            submitted_pass = req_json.get("password", "")
            if submitted_pass == ADMIN_PASSWORD:
                self._send_json({"ok": True, "token": ADMIN_PASSWORD})
            else:
                self._send_json({"ok": False, "error": "管理密码错误"}, status=401)
            return

        protected = ("/api/todo", "/api/word", "/api/note", "/api/layout", "/api/weather", "/api/countdown", "/api/habit")
        if path in protected:
            if not self.is_authenticated():
                self._send_unauthorized()
                return

        data = load_data()

        if path == "/api/layout":
            action = req_json.get("action")
            if action == "preset":
                preset_key = req_json.get("preset")
                if preset_key in LAYOUT_PRESETS:
                    data["layout"] = copy.deepcopy(LAYOUT_PRESETS[preset_key]["layout"])
            elif action == "update":
                if isinstance(req_json.get("layout"), dict):
                    data["layout"] = normalize_layout(req_json["layout"])
            data = save_data(data)
            self._send_json(build_client_payload(data))
            return

        elif path == "/api/weather":
            action = req_json.get("action")
            if action == "set_city":
                city = str(req_json.get("city", "")).strip()
                if not city:
                    self._send_json({"ok": False, "error": "城市名称不能为空"}, status=400)
                    return
                resolved = resolve_city(city)
                if not resolved:
                    self._send_json({"ok": False, "error": f"未找到城市「{city}」，请尝试标准中文地名"}, status=400)
                    return
                lat, lon, display_name = resolved
                ttl = int(req_json.get("cache_ttl") or data["weather"].get("cache_ttl") or 7200)
                data["weather"] = {
                    "city": display_name,
                    "lat": lat,
                    "lon": lon,
                    "cache_ttl": max(600, min(86400, ttl)),
                }
                w_live = get_weather_data(data["weather"], WEATHER_CACHE_PATH, force=True)
                data = save_data(data, force_weather=False)
                self._send_json(build_client_payload(data, weather_data=w_live))
                return
            elif action == "refresh":
                w_live = get_weather_data(data["weather"], WEATHER_CACHE_PATH, force=True)
                ensure_screen_rendered(data, force=True, force_weather=False)
                self._send_json(build_client_payload(data, weather_data=w_live))
                return

        elif path == "/api/countdown":
            action = req_json.get("action")
            if action == "add":
                title = str(req_json.get("title", "")).strip()
                date_val = str(req_json.get("date", "")).strip()
                mode = req_json.get("mode", "countdown")
                if mode not in ("countdown", "countup"):
                    mode = "countdown"
                if title and date_val:
                    data["countdowns"].insert(0, {
                        "id": str(uuid.uuid4())[:8],
                        "title": title[:20],
                        "date": date_val,
                        "mode": mode,
                    })
                    data["countdowns"] = data["countdowns"][:6]
            elif action == "delete":
                cid = req_json.get("id")
                data["countdowns"] = [c for c in data["countdowns"] if c.get("id") != cid]

            data = save_data(data)
            self._send_json(build_client_payload(data))
            return

        elif path == "/api/habit":
            action = req_json.get("action")
            if action == "add":
                name = str(req_json.get("name", "")).strip()
                if name:
                    data["habits"].append({
                        "id": str(uuid.uuid4())[:8],
                        "name": name[:18],
                        "records": [],
                    })
                    data["habits"] = data["habits"][:8]
            elif action == "toggle":
                hid = req_json.get("id")
                target_date = str(req_json.get("date") or datetime.now(CST).strftime("%Y-%m-%d")).strip()
                for hb in data["habits"]:
                    if hb.get("id") == hid:
                        recs = list(hb.get("records") or [])
                        if target_date in recs:
                            recs.remove(target_date)
                        else:
                            recs.append(target_date)
                        # Keep last 90 days sorted to avoid unbounded growth
                        recs = sorted(set(recs))[-90:]
                        hb["records"] = recs
                        break
            elif action == "delete":
                hid = req_json.get("id")
                data["habits"] = [h for h in data["habits"] if h.get("id") != hid]

            data = save_data(data)
            self._send_json(build_client_payload(data))
            return

        elif path == "/api/todo":
            action = req_json.get("action")
            if action == "add":
                text = req_json.get("text", "").strip()
                if text:
                    data["todos"].insert(0, {
                        "id": str(uuid.uuid4())[:8],
                        "text": text,
                        "done": False,
                    })
            elif action == "toggle":
                tid = req_json.get("id")
                for t in data["todos"]:
                    if t["id"] == tid:
                        t["done"] = not t["done"]
                        break
            elif action == "delete":
                tid = req_json.get("id")
                data["todos"] = [t for t in data["todos"] if t["id"] != tid]
            elif action == "clear_done":
                data["todos"] = [t for t in data["todos"] if not t.get("done", False)]

            data = save_data(data)
            self._send_json(build_client_payload(data))
            return

        elif path == "/api/word":
            action = req_json.get("action")
            vs = data["vocab_state"]
            if "book" in req_json and req_json["book"]:
                vs["book"] = str(req_json["book"])
            if "unit" in req_json and req_json["unit"]:
                vs["unit"] = str(req_json["unit"])
            if "no_repeat" in req_json:
                vs["no_repeat"] = bool(req_json["no_repeat"])

            extra = {}
            if action == "set_scope":
                # Persist selected book/unit/no_repeat without changing current words
                with open(DATA_FILE, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                self._send_json(build_client_payload(data))
                return
            elif action == "reset_progress":
                scope = _vocab_scope_key(vs)
                (vs.get("seen_map") or {}).pop(scope, None)
                with open(DATA_FILE, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                self._send_json(build_client_payload(data))
                return
            elif action == "shuffle_batch":
                count = int(req_json.get("count") or 6)
                _, round_done = draw_words_from_scope(data, count=count, replace_all=True)
                extra["round_completed"] = round_done
            elif action == "add":
                raw_word = req_json.get("word", "").strip()
                if raw_word:
                    parsed = fetch_word_definition(raw_word)
                    data["words"].insert(0, parsed)
                    data["words"] = data["words"][:6]
            elif action == "random":
                _, round_done = draw_words_from_scope(data, count=1, replace_all=False)
                extra["round_completed"] = round_done
            elif action == "delete":
                idx = req_json.get("index", 0)
                if 0 <= idx < len(data["words"]):
                    data["words"].pop(idx)

            data = save_data(data)
            self._send_json(build_client_payload(data, extra=extra))
            return

        elif path == "/api/note":
            note = req_json.get("note", "").strip()
            data["note"] = note
            data = save_data(data)
            self._send_json(build_client_payload(data))
            return

        self.send_error(404, "Not Found")


def run_server(port=8085):
    server = HTTPServer(("127.0.0.1", port), KindleDashboardHandler)
    print(f"Kindle Dashboard Server listening on 127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8085
    run_server(port)
