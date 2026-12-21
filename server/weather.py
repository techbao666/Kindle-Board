"""
Low-power friendly Weather Provider powered by Open-Meteo (free, no API key required).
Features local file caching, built-in major Chinese city coordinates fallback,
and stable coarse-grained fingerprint to avoid unnecessary Kindle screen refreshes.
"""

import json
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

CST = timezone(timedelta(hours=8))

# 常见城市坐标内置兜底，离线或地理编码接口限流时依然可用
BUILTIN_CITIES = {
    "北京": (39.9042, 116.4074, "北京"),
    "上海": (31.2304, 121.4737, "上海"),
    "广州": (23.1291, 113.2644, "广州"),
    "深圳": (22.5431, 114.0579, "深圳"),
    "杭州": (30.2741, 120.1551, "杭州"),
    "南京": (32.0603, 118.7969, "南京"),
    "苏州": (31.2990, 120.5853, "苏州"),
    "成都": (30.5728, 104.0668, "成都"),
    "重庆": (29.5630, 106.5516, "重庆"),
    "武汉": (30.5928, 114.3055, "武汉"),
    "西安": (34.3416, 108.9398, "西安"),
    "天津": (39.0842, 117.2009, "天津"),
    "长沙": (28.2282, 112.9388, "长沙"),
    "郑州": (34.7466, 113.6253, "郑州"),
    "青岛": (36.0671, 120.3826, "青岛"),
    "厦门": (24.4798, 118.0894, "厦门"),
    "宁波": (29.8683, 121.5440, "宁波"),
    "合肥": (31.8206, 117.2272, "合肥"),
    "福州": (26.0745, 119.2965, "福州"),
    "济南": (36.6512, 117.1201, "济南"),
    "大连": (38.9140, 121.6147, "大连"),
    "沈阳": (41.8057, 123.4315, "沈阳"),
    "哈尔滨": (45.8038, 126.5349, "哈尔滨"),
    "昆明": (25.0389, 102.7183, "昆明"),
    "南宁": (22.8170, 108.3665, "南宁"),
    "南昌": (28.6829, 115.8582, "南昌"),
    "石家庄": (38.0428, 114.5149, "石家庄"),
    "太原": (37.8706, 112.5489, "太原"),
    "长春": (43.8171, 125.3235, "长春"),
    "贵阳": (26.6470, 106.6302, "贵阳"),
    "兰州": (36.0611, 103.8343, "兰州"),
    "海口": (20.0440, 110.1999, "海口"),
    "三亚": (18.2528, 109.5119, "三亚"),
    "香港": (22.3193, 114.1694, "香港"),
    "澳门": (22.1987, 113.5439, "澳门"),
    "台北": (25.0330, 121.5654, "台北"),
    "无锡": (31.4912, 120.3119, "无锡"),
    "佛山": (23.0215, 113.1214, "佛山"),
    "东莞": (23.0207, 113.7518, "东莞"),
    "温州": (27.9943, 120.6994, "温州"),
    "珠海": (22.2707, 113.5767, "珠海"),
    "泉州": (24.8741, 118.6757, "泉州"),
    "常州": (31.8112, 119.9741, "常州"),
}

# WMO Weather interpretation codes -> (中文描述, 图标类别)
WMO_CODE_MAP = {
    0: ("晴", "sun"),
    1: ("大部晴朗", "sun"),
    2: ("多云", "partly_cloudy"),
    3: ("阴", "cloudy"),
    45: ("雾", "fog"),
    48: ("冻雾", "fog"),
    51: ("毛毛雨", "rain"),
    53: ("小雨", "rain"),
    55: ("细雨", "rain"),
    56: ("冻毛雨", "rain"),
    57: ("冻雨", "rain"),
    61: ("小雨", "rain"),
    63: ("中雨", "rain"),
    65: ("大雨", "rain"),
    66: ("冻雨", "rain"),
    67: ("大冻雨", "rain"),
    71: ("小雪", "snow"),
    73: ("中雪", "snow"),
    75: ("大雪", "snow"),
    77: ("雪粒", "snow"),
    80: ("阵雨", "rain"),
    81: ("中阵雨", "rain"),
    82: ("强阵雨", "rain"),
    85: ("阵雪", "snow"),
    86: ("强阵雪", "snow"),
    95: ("雷阵雨", "storm"),
    96: ("雷阵雨", "storm"),
    99: ("强雷暴", "storm"),
}


def decode_wmo(code):
    try:
        c = int(code)
    except Exception:
        c = -1
    return WMO_CODE_MAP.get(c, ("多云", "partly_cloudy"))


def _http_get_json(url, timeout=6):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "KindleBoard/2.0 (Low-Power Dashboard)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def resolve_city(city_name: str):
    """Resolve city name to (lat, lon, display_name). Uses built-in table first, then Open-Meteo geocoding."""
    clean = (city_name or "").strip()
    if not clean:
        clean = "上海"
    short_key = clean.rstrip("市县区")
    if clean in BUILTIN_CITIES:
        return BUILTIN_CITIES[clean]
    if short_key in BUILTIN_CITIES:
        return BUILTIN_CITIES[short_key]

    try:
        q = urllib.parse.quote(clean)
        url = f"https://geocoding-api.open-meteo.com/v1/search?name={q}&count=1&language=zh&format=json"
        res = _http_get_json(url, timeout=5)
        results = res.get("results") or []
        if results:
            item = results[0]
            return (
                float(item["latitude"]),
                float(item["longitude"]),
                item.get("name") or clean,
            )
    except Exception:
        pass
    return None


def build_weather_tip(cur_temp, min_t, max_t, rain_prob, icon):
    if icon == "storm":
        return "注意雷雨大风，尽量减少外出"
    if icon == "snow":
        return "雨雪路滑，注意防寒保暖"
    if icon == "rain" or (rain_prob is not None and rain_prob >= 50):
        return f"降水概率 {rain_prob}%，出门记得带伞"
    if cur_temp is not None:
        if cur_temp <= 5:
            return "气温较低，注意添衣保暖"
        if cur_temp >= 32:
            return "天气炎热，注意防晒补水"
    if max_t is not None and min_t is not None and (max_t - min_t) >= 10:
        return f"昼夜温差 {max_t - min_t}℃，早晚注意加衣"
    if icon == "fog":
        return "能见度偏低，出行注意安全"
    return "天气舒适，适宜出行与安排计划"


def _load_cache(cache_path):
    if not cache_path or not os.path.exists(cache_path):
        return {}
    try:
        with open(cache_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_cache(cache_path, cache_obj):
    if not cache_path:
        return
    try:
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(cache_obj, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def get_weather_data(weather_cfg: dict, cache_path: str, force: bool = False) -> dict:
    """
    Fetch weather data with caching (default TTL 7200s = 2 hours).
    Returns normalized dict ready for rendering, or cached fallback on error.
    """
    cfg = weather_cfg or {}
    city = (cfg.get("city") or "上海").strip() or "上海"
    ttl = int(cfg.get("cache_ttl") or 7200)
    if ttl < 600:
        ttl = 600

    cache = _load_cache(cache_path)
    now_ts = time.time()

    # Use cache if city matches and TTL not expired
    if (
        not force
        and cache
        and cache.get("city_query") == city
        and (now_ts - float(cache.get("fetched_at", 0))) < ttl
        and cache.get("ok")
    ):
        return cache

    lat = cfg.get("lat")
    lon = cfg.get("lon")
    display_name = city

    if lat is None or lon is None or cache.get("city_query") != city:
        resolved = resolve_city(city)
        if resolved:
            lat, lon, display_name = resolved
        elif cache and cache.get("ok"):
            return cache
        else:
            return {
                "ok": False,
                "city": city,
                "city_query": city,
                "error": f"未找到城市「{city}」",
            }

    url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat:.4f}&longitude={lon:.4f}"
        f"&current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m"
        f"&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
        f"&timezone=Asia%2FShanghai&forecast_days=3"
    )

    try:
        raw = _http_get_json(url, timeout=6)
        cur = raw.get("current") or {}
        daily = raw.get("daily") or {}

        cur_temp = round(float(cur.get("temperature_2m", 0)))
        apparent = round(float(cur.get("apparent_temperature", cur_temp)))
        humidity = round(float(cur.get("relative_humidity_2m", 0)))
        wind = round(float(cur.get("wind_speed_10m", 0)))
        cur_code = int(cur.get("weather_code", 0))
        cur_desc, cur_icon = decode_wmo(cur_code)

        dates = daily.get("time") or []
        codes = daily.get("weather_code") or []
        maxs = daily.get("temperature_2m_max") or []
        mins = daily.get("temperature_2m_min") or []
        probs = daily.get("precipitation_probability_max") or []

        day_labels = ["今天", "明天", "后天"]
        forecast = []
        for i in range(min(3, len(dates))):
            d_desc, d_icon = decode_wmo(codes[i] if i < len(codes) else 0)
            t_max = round(float(maxs[i])) if i < len(maxs) and maxs[i] is not None else cur_temp
            t_min = round(float(mins[i])) if i < len(mins) and mins[i] is not None else cur_temp
            p_rain = round(float(probs[i])) if i < len(probs) and probs[i] is not None else 0
            forecast.append({
                "label": day_labels[i] if i < len(day_labels) else dates[i][5:],
                "date": dates[i],
                "desc": d_desc,
                "icon": d_icon,
                "min": t_min,
                "max": t_max,
                "rain_prob": p_rain,
            })

        today_fc = forecast[0] if forecast else {"min": cur_temp, "max": cur_temp, "rain_prob": 0}
        tip = build_weather_tip(cur_temp, today_fc["min"], today_fc["max"], today_fc["rain_prob"], cur_icon)

        result = {
            "ok": True,
            "city": display_name,
            "city_query": city,
            "lat": lat,
            "lon": lon,
            "temp": cur_temp,
            "apparent": apparent,
            "humidity": humidity,
            "wind": wind,
            "code": cur_code,
            "desc": cur_desc,
            "icon": cur_icon,
            "today_min": today_fc["min"],
            "today_max": today_fc["max"],
            "rain_prob": today_fc["rain_prob"],
            "tip": tip,
            "forecast": forecast,
            "fetched_at": now_ts,
            "fetched_str": datetime.now(CST).strftime("%H:%M"),
        }
        _save_cache(cache_path, result)
        return result
    except Exception as e:
        if cache and cache.get("ok") and cache.get("city_query") == city:
            return cache
        return {
            "ok": False,
            "city": display_name,
            "city_query": city,
            "error": f"天气获取失败: {e}",
        }


def weather_fingerprint(w: dict) -> str:
    """
    Coarse-grained weather signature for low-power ETag hashing.
    Ignores minor wind/humidity/timestamp jitter so Kindle won't refresh unnecessarily.
    """
    if not w or not w.get("ok"):
        return f"err:{(w or {}).get('city', '')}"
    fc_sig = ",".join(
        f"{d.get('icon')}:{d.get('min')}-{d.get('max')}"
        for d in (w.get("forecast") or [])[:3]
    )
    return f"{w.get('city')}|{w.get('icon')}|{w.get('temp')}|{w.get('rain_prob')}|{fc_sig}"
