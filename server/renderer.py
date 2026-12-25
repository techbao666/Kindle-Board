"""
Modular High-Contrast E-Ink Dashboard Renderer (1072 x 1448)
Supports customizable widget combinations:
  - Header: Date, Weekday, Lunar Calendar, Solar Term/Festival, Year Progress Bar, Mini Weather
  - Widgets (reorderable & toggleable):
      1. weather   : Current conditions + 3-day forecast + clothing/umbrella tip
      2. countdown : Countdown / Countup milestone cards (up to 3 side-by-side)
      3. habits    : Daily habit tracker with 7-day dot matrix & streak count
      4. words     : Key English vocabulary 2-column cards (2 / 4 / 6 items)
      5. todos     : Todo checklist with elastic height allocation
  - Footer: Last updated timestamp + custom note/quote
"""

import math
import os
import re
from datetime import date, datetime, timedelta, timezone
from PIL import Image, ImageDraw, ImageFont

try:
    from lunar import solar_to_lunar, get_year_progress
except ImportError:
    from .lunar import solar_to_lunar, get_year_progress

CST = timezone(timedelta(hours=8))

CJK_FONT_PATHS = [
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
]

CJK_BOLD_FONT_PATHS = [
    "C:/Windows/Fonts/msyhbd.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "C:/Windows/Fonts/simhei.ttf",
]

PHONETIC_FONT_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/msyh.ttc",
]

_FONT_CACHE = {}


def get_font(size, bold=False):
    key = ("bold" if bold else "reg", int(size))
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    paths = CJK_BOLD_FONT_PATHS if bold else CJK_FONT_PATHS
    for path in paths:
        if os.path.exists(path):
            try:
                f = ImageFont.truetype(path, int(size))
                _FONT_CACHE[key] = f
                return f
            except Exception:
                continue
    f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def get_phonetic_font(size):
    key = ("phonetic", int(size))
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    for path in PHONETIC_FONT_PATHS:
        if os.path.exists(path):
            try:
                f = ImageFont.truetype(path, int(size))
                _FONT_CACHE[key] = f
                return f
            except Exception:
                continue
    return get_font(size)


def clean_trans(trans_text):
    if not trans_text:
        return ""
    t = re.sub(r"（[^）]*）", "", trans_text)
    t = re.sub(r"\([^)]*\)", "", t)
    raw_parts = [p.strip() for p in re.split(r"[;；]", t) if p.strip()]
    if not raw_parts:
        raw_parts = [p.strip() for p in re.split(r"[,，]", t) if p.strip()]
    seen = set()
    parts = []
    for p in raw_parts:
        core = re.sub(r"^[a-z]+\.\s*", "", p)
        if core not in seen and core:
            seen.add(core)
            parts.append(p)
    if not parts:
        return trans_text.strip()[:24]
    return "；".join(parts[:2]).strip()


def text_size(draw, text, font):
    if not text:
        return 0, 0
    bb = draw.textbbox((0, 0), text, font=font)
    return bb[2] - bb[0], bb[3] - bb[1]


def draw_text_vcenter(draw, x, cy, text, font, fill=0):
    """Draw text vertically centered around cy using exact glyph bounding box."""
    if not text:
        return 0
    bb = draw.textbbox((0, 0), text, font=font)
    gh = bb[3] - bb[1]
    ty = cy - gh / 2 - bb[1]
    draw.text((x - bb[0], ty), text, font=font, fill=fill)
    return bb[2] - bb[0]


def draw_text_hcenter_vcenter(draw, cx, cy, text, font, fill=0):
    """Draw text centered both horizontally and vertically around (cx, cy)."""
    if not text:
        return
    bb = draw.textbbox((0, 0), text, font=font)
    gw = bb[2] - bb[0]
    gh = bb[3] - bb[1]
    draw.text((cx - gw / 2 - bb[0], cy - gh / 2 - bb[1]), text, font=font, fill=fill)


def fit_text(draw, text, font, max_w):
    if not text:
        return ""
    w, _ = text_size(draw, text, font)
    if w <= max_w:
        return text
    s = text
    while len(s) > 1:
        s = s[:-1]
        cand = s.rstrip() + "…"
        cw, _ = text_size(draw, cand, font)
        if cw <= max_w:
            return cand
    return s


def draw_section_bar(draw, x, y, w, h, title, right_text="", font=None, right_font=None):
    """Draw a high-contrast pure-black section header bar with white text."""
    font = font or get_font(28, bold=True)
    right_font = right_font or get_font(22)
    draw.rounded_rectangle([(x, y), (x + w, y + h)], radius=8, fill=0)
    cy = y + h / 2
    draw_text_vcenter(draw, x + 18, cy, title, font, fill=255)
    if right_text:
        rw, _ = text_size(draw, right_text, right_font)
        draw_text_vcenter(draw, x + w - rw - 18, cy, right_text, right_font, fill=255)


# ==============================================================================
# Pure-black vector weather icons (OS/font independent, crisp on 300 PPI e-ink)
# ==============================================================================

def _draw_sun(draw, cx, cy, r, lw):
    draw.ellipse([(cx - r, cy - r), (cx + r, cy + r)], outline=0, width=lw, fill=255)
    r1 = r + lw + 2
    r2 = r + max(7, int(r * 0.55))
    for deg in range(0, 360, 45):
        rad = math.radians(deg)
        x1 = cx + math.cos(rad) * r1
        y1 = cy + math.sin(rad) * r1
        x2 = cx + math.cos(rad) * r2
        y2 = cy + math.sin(rad) * r2
        draw.line([(x1, y1), (x2, y2)], fill=0, width=lw)


def _draw_cloud(draw, cx, cy, s, lw, fill=255):
    # Cloud composed of 3 puffs + rounded base
    base_y = cy + s * 0.28
    left_x = cx - s * 0.42
    right_x = cx + s * 0.42
    r_left = s * 0.24
    r_mid = s * 0.32
    r_right = s * 0.22

    # Outline circles first
    c1 = (cx - s * 0.20, cy + s * 0.04, r_left)
    c2 = (cx + s * 0.02, cy - s * 0.08, r_mid)
    c3 = (cx + s * 0.26, cy + s * 0.07, r_right)

    for ox, oy, rr in (c1, c2, c3):
        draw.ellipse([(ox - rr, oy - rr), (ox + rr, oy + rr)], fill=0)
    draw.rectangle([(left_x + r_left * 0.3, cy + s * 0.02), (right_x - r_right * 0.3, base_y)], fill=0)
    draw.ellipse([(left_x, base_y - r_left * 1.4), (left_x + r_left * 1.4, base_y)], fill=0)
    draw.ellipse([(right_x - r_right * 1.4, base_y - r_right * 1.4), (right_x, base_y)], fill=0)

    # Inner carve for crisp outline look
    for ox, oy, rr in (c1, c2, c3):
        ir = max(1, rr - lw)
        draw.ellipse([(ox - ir, oy - ir), (ox + ir, oy + ir)], fill=fill)
    draw.rectangle(
        [(left_x + r_left * 0.3 + lw * 0.4, cy + s * 0.02), (right_x - r_right * 0.3 - lw * 0.4, base_y - lw)],
        fill=fill,
    )
    draw.ellipse([(left_x + lw, base_y - r_left * 1.4 + lw), (left_x + r_left * 1.4 - lw, base_y - lw)], fill=fill)
    draw.ellipse([(right_x - r_right * 1.4 + lw, base_y - r_right * 1.4 + lw), (right_x - lw, base_y - lw)], fill=fill)


def draw_weather_icon(draw, cx, cy, size, icon_type):
    lw = max(2, int(size * 0.065))
    icon = (icon_type or "partly_cloudy").lower()
    if icon == "sun":
        _draw_sun(draw, cx, cy, size * 0.24, lw)
    elif icon == "partly_cloudy":
        _draw_sun(draw, cx - size * 0.16, cy - size * 0.14, size * 0.17, max(2, lw - 1))
        _draw_cloud(draw, cx + size * 0.07, cy + size * 0.10, size * 0.78, lw, fill=255)
    elif icon == "cloudy":
        _draw_cloud(draw, cx, cy + size * 0.04, size * 0.88, lw, fill=255)
    elif icon == "rain":
        _draw_cloud(draw, cx, cy - size * 0.10, size * 0.78, lw, fill=255)
        y1 = cy + size * 0.24
        y2 = cy + size * 0.44
        for dx in (-0.22, 0.0, 0.22):
            rx = cx + size * dx
            draw.line([(rx + 2, y1), (rx - 4, y2)], fill=0, width=lw)
    elif icon == "storm":
        _draw_cloud(draw, cx, cy - size * 0.12, size * 0.78, lw, fill=255)
        pts = [
            (cx + size * 0.04, cy + size * 0.16),
            (cx - size * 0.08, cy + size * 0.32),
            (cx + size * 0.03, cy + size * 0.32),
            (cx - size * 0.07, cy + size * 0.48),
        ]
        draw.line(pts, fill=0, width=max(3, lw))
    elif icon == "snow":
        _draw_cloud(draw, cx, cy - size * 0.10, size * 0.78, lw, fill=255)
        sy = cy + size * 0.34
        sr = max(3, int(size * 0.07))
        for dx in (-0.22, 0.0, 0.22):
            sx = cx + size * dx
            draw.line([(sx - sr, sy), (sx + sr, sy)], fill=0, width=max(2, lw - 1))
            draw.line([(sx, sy - sr), (sx, sy + sr)], fill=0, width=max(2, lw - 1))
    elif icon == "fog":
        _draw_cloud(draw, cx, cy - size * 0.12, size * 0.72, lw, fill=255)
        for dy in (0.24, 0.36, 0.48):
            fy = cy + size * dy
            draw.line([(cx - size * 0.34, fy), (cx + size * 0.34, fy)], fill=0, width=lw)
    else:
        _draw_cloud(draw, cx, cy, size * 0.82, lw, fill=255)


# ==============================================================================
# Default layout definition (used if data.json has no layout yet)
# ==============================================================================

DEFAULT_LAYOUT = {
    "header": {
        "show_lunar": True,
        "show_year_progress": True,
        "show_mini_weather": False,
    },
    "widgets": [
        {"id": "weather", "enabled": True, "max_items": 3},
        {"id": "words", "enabled": True, "max_items": 6},
        {"id": "todos", "enabled": True, "max_items": 5},
        {"id": "countdown", "enabled": False, "max_items": 3},
        {"id": "habits", "enabled": False, "max_items": 4},
    ],
    "footer": {
        "show_note": True,
    },
}


def draw_battery_badge(draw, right_x, cy, battery):
    """
    Draw a crisp pure-black battery icon + percentage aligned to right_x, centered at cy.
    Returns total width consumed so neighboring pills can sit cleanly to its left.
    """
    try:
        pct = max(0, min(100, int(battery)))
    except Exception:
        return 0

    f_pct = get_font(24, bold=True)
    pct_txt = f"{pct}%" if pct > 20 else f"{pct}%!"
    tw, _ = text_size(draw, pct_txt, f_pct)

    # Battery body geometry
    body_w = 40
    body_h = 22
    tip_w = 4
    tip_h = 10
    gap = 8
    pad_x = 12
    pill_h = 46

    content_w = body_w + tip_w + gap + tw
    pill_w = content_w + pad_x * 2
    px0 = right_x - pill_w
    py0 = cy - pill_h / 2

    # Outer capsule (solid black alert style when <= 15%, crisp outline otherwise)
    low_alert = pct <= 15
    if low_alert:
        draw.rounded_rectangle([(px0, py0), (right_x, py0 + pill_h)], radius=10, fill=0)
        fg = 255
        bg = 0
    else:
        draw.rounded_rectangle([(px0, py0), (right_x, py0 + pill_h)], radius=10, outline=0, width=3)
        fg = 0
        bg = 255

    bx0 = px0 + pad_x
    by0 = cy - body_h / 2
    bx1 = bx0 + body_w
    by1 = by0 + body_h

    # Battery outline + positive terminal tip
    draw.rounded_rectangle([(bx0, by0), (bx1, by1)], radius=4, outline=fg, width=3, fill=bg)
    draw.rectangle([(bx1, cy - tip_h / 2), (bx1 + tip_w, cy + tip_h / 2)], fill=fg)

    # Inner charge fill
    inner_max = body_w - 8
    fill_w = int(round(inner_max * pct / 100.0))
    if pct > 0:
        fill_w = max(3, fill_w)
        draw.rectangle([(bx0 + 4, by0 + 4), (bx0 + 4 + fill_w, by1 - 4)], fill=fg)

    # Percentage text
    draw_text_vcenter(draw, bx1 + tip_w + gap, cy, pct_txt, f_pct, fill=fg)
    return pill_w


# ==============================================================================
# Header & Footer Renderers
# ==============================================================================

def render_header(draw, width, margin, now, header_cfg, weather_data, kindle_status=None):
    usable_w = width - margin * 2
    today = now.date()
    weekdays = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
    date_str = f"{now.month}月{now.day}日 {weekdays[now.weekday()]}"

    lunar_info = solar_to_lunar(today)
    year_prog = get_year_progress(today)

    show_lunar = header_cfg.get("show_lunar", True)
    show_year_prog = header_cfg.get("show_year_progress", True)
    show_mini_weather = header_cfg.get("show_mini_weather", True)

    y = 30
    font_date = get_font(56, bold=True)
    draw.text((margin, y), date_str, font=font_date, fill=0)

    # Top-right: Battery badge (always rightmost when battery has been reported)
    right_cursor = width - margin
    pill_cy = y + 33
    bat_val = (kindle_status or {}).get("battery")
    if bat_val is not None:
        bat_w = draw_battery_badge(draw, right_cursor, pill_cy, bat_val)
        if bat_w > 0:
            right_cursor -= bat_w + 12

    # Next to battery: Mini weather pill OR week pill (only show festival/term here when lunar row is hidden to avoid duplication)
    if show_mini_weather and weather_data and weather_data.get("ok"):
        pill_text = f"{weather_data.get('city', '')} {weather_data.get('temp', '')}° {weather_data.get('desc', '')}"
        f_pill = get_font(24, bold=True)
        tw, _ = text_size(draw, pill_text, f_pill)
        icon_slot = 40
        pill_w = icon_slot + tw + 24
        pill_h = 46
        px0 = right_cursor - pill_w
        py0 = pill_cy - pill_h / 2
        draw.rounded_rectangle([(px0, py0), (right_cursor, py0 + pill_h)], radius=10, outline=0, width=3)
        draw_weather_icon(draw, px0 + 23, pill_cy, 30, weather_data.get("icon"))
        draw_text_vcenter(draw, px0 + icon_slot + 6, pill_cy, pill_text, f_pill, fill=0)
    else:
        top_special = (not show_lunar) and (lunar_info.get("festival") or lunar_info.get("term"))
        badge = top_special if top_special else f"第 {year_prog['week_num']} 周"
        f_badge = get_font(24, bold=True)
        bw, _ = text_size(draw, badge, f_badge)
        pill_h = 46
        px0 = right_cursor - bw - 30
        py0 = pill_cy - pill_h / 2
        if top_special:
            draw.rounded_rectangle([(px0, py0), (right_cursor, py0 + pill_h)], radius=10, fill=0)
            draw_text_hcenter_vcenter(draw, (px0 + right_cursor) / 2, pill_cy, badge, f_badge, fill=255)
        else:
            draw.rounded_rectangle([(px0, py0), (right_cursor, py0 + pill_h)], radius=10, outline=0, width=3)
            draw_text_hcenter_vcenter(draw, (px0 + right_cursor) / 2, pill_cy, badge, f_badge, fill=0)

    y += 72

    # Second row: Lunar calendar info (left) + Year progress bar (right)
    if show_lunar or show_year_prog:
        f_sub = get_font(24)
        f_sub_bold = get_font(24, bold=True)
        row_h = 36

        if show_lunar:
            lunar_parts = [lunar_info.get("text", ""), f"{lunar_info.get('ganzhi', '')}({lunar_info.get('zodiac', '')})"]
            lunar_line = " · ".join([p for p in lunar_parts if p])
            cur_x = margin
            draw.text((cur_x, y + 4), lunar_line, font=f_sub, fill=0)
            lw_t, _ = text_size(draw, lunar_line, f_sub)
            cur_x += lw_t + 12

            tag = lunar_info.get("term") or lunar_info.get("festival")
            if tag:
                tw, th = text_size(draw, tag, f_sub_bold)
                draw.rounded_rectangle([(cur_x, y + 2), (cur_x + tw + 18, y + 34)], radius=6, fill=0)
                draw.text((cur_x + 9, y + 4), tag, font=f_sub_bold, fill=255)

        if show_year_prog:
            prog_label = f"{year_prog['year']}年 {year_prog['percent']:.1f}% (余{year_prog['remaining_days']}天)"
            pl_w, _ = text_size(draw, prog_label, f_sub)
            bar_w = 156 if show_lunar else 360
            bar_h = 18
            bar_x1 = width - margin
            bar_x0 = bar_x1 - bar_w
            bar_y0 = y + 10
            bar_y1 = bar_y0 + bar_h

            # Text on the left of progress bar
            draw.text((bar_x0 - pl_w - 12, y + 4), prog_label, font=f_sub, fill=0)
            # Progress bar frame + solid black fill
            draw.rounded_rectangle([(bar_x0, bar_y0), (bar_x1, bar_y1)], radius=9, outline=0, width=3)
            fill_w = max(8, int((bar_w - 6) * min(100.0, max(0.0, year_prog["percent"])) / 100.0))
            draw.rounded_rectangle(
                [(bar_x0 + 3, bar_y0 + 3), (bar_x0 + 3 + fill_w, bar_y1 - 3)],
                radius=6,
                fill=0,
            )

        y += row_h + 10

    # Strong header bottom divider
    draw.line([(margin, y), (width - margin, y)], fill=0, width=4)
    return y + 16


def render_footer(draw, width, height, margin, now, data, footer_cfg):
    usable_w = width - margin * 2
    line_y = height - 58
    draw.line([(margin, line_y), (width - margin, line_y)], fill=0, width=2)

    font_small = get_font(23)
    updated_at = str(data.get("updated_at", "")).strip()
    if updated_at:
        refresh_info = f"内容更新于: {updated_at}"
    else:
        refresh_info = f"今日日期: {now.strftime('%Y-%m-%d')}"
    draw.text((margin, line_y + 14), refresh_info, font=font_small, fill=0)

    if footer_cfg.get("show_note", True):
        custom_note = str(data.get("note", "")).strip()
        if custom_note:
            left_w, _ = text_size(draw, refresh_info, font_small)
            max_note_w = max(120, usable_w - left_w - 30)
            note_disp = fit_text(draw, custom_note, font_small, max_note_w)
            nw, _ = text_size(draw, note_disp, font_small)
            draw.text((width - margin - nw, line_y + 14), note_disp, font=font_small, fill=0)

    return line_y - 14


# ==============================================================================
# Modular Widget Classes (measure + render)
# ==============================================================================

def measure_weather(data, cfg, weather_data):
    return {"min_h": 152, "pref_h": 176, "flexible": False}


def render_weather(draw, x, y, w, h, data, cfg, weather_data, now):
    compact = h < 164
    card_r = 14
    draw.rounded_rectangle([(x, y), (x + w, y + h)], radius=card_r, outline=0, width=3)

    if not weather_data or not weather_data.get("ok"):
        err = (weather_data or {}).get("error") or "天气数据暂不可用，请在手机端设置城市"
        draw_text_hcenter_vcenter(draw, x + w / 2, y + h / 2, err, get_font(28), fill=0)
        return

    # Unified bottom bar height for both left & right sections so dividers align cleanly
    bot_h = 40 if not compact else 34
    bot_y = y + h - bot_h
    top_h = bot_y - y

    # Left section: Current weather (46% width)
    left_w = int(w * 0.46)
    div_x = x + left_w
    draw.line([(div_x, y + 14), (div_x, y + h - 14)], fill=0, width=2)
    # Aligned horizontal divider across left & right bottom info bars
    draw.line([(x + 18, bot_y), (div_x - 16, bot_y)], fill=0, width=2)
    draw.line([(div_x + 18, bot_y), (x + w - 18, bot_y)], fill=0, width=2)

    top_cy = y + top_h / 2
    bot_cy = bot_y + bot_h / 2

    # 1. Left upper area: large vector icon + bold big temp + city/desc + min~max range
    icon_sz = 76 if not compact else 64
    icon_cx = x + 60
    draw_weather_icon(draw, icon_cx, top_cy, icon_sz, weather_data.get("icon"))

    f_temp = get_font(76 if not compact else 64, bold=True)
    f_city = get_font(34 if not compact else 29, bold=True)
    f_range = get_font(26 if not compact else 23)
    f_meta = get_font(23 if not compact else 21)

    temp_str = f"{weather_data.get('temp', '--')}°"
    tx = x + 114
    bb_t = draw.textbbox((0, 0), temp_str, font=f_temp, stroke_width=1)
    tw_temp = bb_t[2] - bb_t[0]
    th_temp = bb_t[3] - bb_t[1]
    draw.text(
        (tx - bb_t[0], top_cy - th_temp / 2 - bb_t[1]),
        temp_str,
        font=f_temp,
        fill=0,
        stroke_width=1,
        stroke_fill=0,
    )

    info_x = tx + tw_temp + 18
    max_info_w = max(90, div_x - info_x - 14)
    city_desc = fit_text(draw, f"{weather_data.get('city', '')} · {weather_data.get('desc', '')}", f_city, max_info_w)
    bb_c = draw.textbbox((0, 0), city_desc, font=f_city, stroke_width=1)
    ch = bb_c[3] - bb_c[1]
    city_cy = top_cy - (19 if not compact else 16)
    draw.text(
        (info_x - bb_c[0], city_cy - ch / 2 - bb_c[1]),
        city_desc,
        font=f_city,
        fill=0,
        stroke_width=1,
        stroke_fill=0,
    )

    range_str = f"{weather_data.get('today_min', '-')}° ~ {weather_data.get('today_max', '-')}°"
    range_cy = top_cy + (21 if not compact else 18)
    draw_text_vcenter(draw, info_x, range_cy, range_str, f_range, fill=0)

    # 2. Left bottom bar: apparent temp, humidity, rain probability
    meta_line = f"体感 {weather_data.get('apparent', '-')}° · 湿度 {weather_data.get('humidity', '-')}% · 降水 {weather_data.get('rain_prob', 0)}%"
    draw_text_vcenter(draw, x + 20, bot_cy, fit_text(draw, meta_line, f_meta, left_w - 36), f_meta, fill=0)

    # 3. Right upper area: 3-day forecast
    rx = div_x + 18
    rw = x + w - rx - 18
    fc_list = (weather_data.get("forecast") or [])[:3]

    if fc_list:
        col_w = rw // len(fc_list)
        f_day = get_font(25 if not compact else 22, bold=True)
        f_fc_t = get_font(25 if not compact else 22)
        for i, item in enumerate(fc_list):
            cx = rx + i * col_w + col_w // 2
            lbl = item.get("label", "")
            draw_text_hcenter_vcenter(draw, cx, y + (22 if not compact else 18), lbl, f_day, fill=0)

            draw_weather_icon(draw, cx, top_cy + 2, 40 if not compact else 34, item.get("icon"))

            t_txt = f"{item.get('min')}°/{item.get('max')}°"
            draw_text_hcenter_vcenter(draw, cx, bot_y - (18 if not compact else 15), t_txt, f_fc_t, fill=0)

            if i > 0:
                sx = rx + i * col_w
                draw.line([(sx, y + 18), (sx, bot_y - 12)], fill=0, width=1)

    # 4. Right bottom bar: clothing/umbrella tip
    tip_txt = f"提示：{weather_data.get('tip', '')}"
    draw_text_vcenter(draw, rx, bot_cy, fit_text(draw, tip_txt, f_meta, rw), f_meta, fill=0)


def measure_countdown(data, cfg, weather_data):
    return {"min_h": 134, "pref_h": 154, "flexible": False}


def _sort_countdowns(items, today):
    """Sort countdowns so soonest upcoming deadlines come first, then countup milestones, then past events."""
    def _key(item):
        mode = item.get("mode", "countdown")
        target_str = str(item.get("date", "")).strip()
        try:
            target_d = datetime.strptime(target_str, "%Y-%m-%d").date()
            diff = (target_d - today).days
        except Exception:
            return (3, 999999)
        if mode == "countup":
            return (1, -(today - target_d).days)
        if diff >= 0:
            return (0, diff)
        return (2, abs(diff))
    return sorted(items or [], key=_key)


def render_countdown(draw, x, y, w, h, data, cfg, weather_data, now):
    compact = h < 146
    bar_h = 36 if compact else 40
    max_items = max(1, min(3, int(cfg.get("max_items") or 3)))
    today = now.date()
    items = _sort_countdowns(data.get("countdowns") or [], today)[:max_items]

    draw_section_bar(
        draw, x, y, w, bar_h,
        "◆  倒数日与纪念日",
        f"{len(items)} 项关注" if items else "",
        font=get_font(25 if compact else 28, bold=True),
    )

    body_y = y + bar_h + 8
    body_h = h - bar_h - 8

    if not items:
        draw.rounded_rectangle([(x, body_y), (x + w, y + h)], radius=12, outline=0, width=3)
        draw_text_vcenter(draw, x + 24, body_y + body_h / 2, "暂无倒数日，可在手机端添加目标日期~", get_font(26), fill=0)
        return

    gap = 18
    n = len(items)
    card_w = (w - gap * (n - 1)) // n

    f_title = get_font(24 if compact else 27, bold=True)
    f_num = get_font(38 if compact else 44, bold=True)
    f_unit = get_font(21 if compact else 23, bold=True)
    f_date = get_font(19 if compact else 21)

    for i, item in enumerate(items):
        cx0 = x + i * (card_w + gap)
        cx1 = cx0 + card_w
        cy0 = body_y
        cy1 = y + h
        draw.rounded_rectangle([(cx0, cy0), (cx1, cy1)], radius=12, outline=0, width=3)

        title = str(item.get("title", "重要日子")).strip()
        target_str = str(item.get("date", "")).strip()
        mode = item.get("mode", "countdown")

        try:
            target_d = datetime.strptime(target_str, "%Y-%m-%d").date()
            diff = (target_d - today).days
        except Exception:
            diff = 0

        if mode == "countup":
            days_val = max(0, (today - target_d).days) if target_str else 0
            badge_txt = "已坚持"
            num_txt = str(days_val)
            unit_txt = "天"
        else:
            if diff > 0:
                badge_txt = "还有"
                num_txt = str(diff)
                unit_txt = "天"
            elif diff == 0:
                badge_txt = "就是今天"
                num_txt = "0"
                unit_txt = "天"
            else:
                badge_txt = "已过"
                num_txt = str(abs(diff))
                unit_txt = "天"

        if n == 1:
            cy_mid = cy0 + body_h / 2
            draw_text_vcenter(draw, cx0 + 26, cy_mid - 16, fit_text(draw, title, get_font(34, bold=True), card_w - 320), get_font(34, bold=True), fill=0)
            draw_text_vcenter(draw, cx0 + 26, cy_mid + 20, f"目标日期：{target_str}", f_date, fill=0)

            bw, _ = text_size(draw, badge_txt, f_unit)
            nw, _ = text_size(draw, num_txt, f_num)
            uw, _ = text_size(draw, unit_txt, f_unit)
            total_rw = bw + 26 + nw + 8 + uw
            rx = cx1 - 26 - total_rw
            draw.rounded_rectangle([(rx, cy_mid - 18), (rx + bw + 18, cy_mid + 18)], radius=6, fill=0)
            draw_text_hcenter_vcenter(draw, rx + (bw + 18) / 2, cy_mid, badge_txt, f_unit, fill=255)
            draw_text_vcenter(draw, rx + bw + 28, cy_mid, num_txt, f_num, fill=0)
            draw_text_vcenter(draw, rx + bw + 28 + nw + 8, cy_mid + 8, unit_txt, f_unit, fill=0)
        else:
            pad_x = 14
            top_cy = cy0 + body_h * 0.28
            bot_cy = cy0 + body_h * 0.72

            bw, _ = text_size(draw, badge_txt, f_date)
            badge_w = bw + 14
            badge_h = 26 if compact else 28
            draw.rounded_rectangle([(cx0 + pad_x, top_cy - badge_h / 2), (cx0 + pad_x + badge_w, top_cy + badge_h / 2)], radius=6, fill=0)
            draw_text_hcenter_vcenter(draw, cx0 + pad_x + badge_w / 2, top_cy, badge_txt, f_date, fill=255)

            title_x = cx0 + pad_x + badge_w + 10
            title_max_w = max(50, cx1 - title_x - 10)
            draw_text_vcenter(draw, title_x, top_cy, fit_text(draw, title, f_title, title_max_w), f_title, fill=0)

            nw = draw_text_vcenter(draw, cx0 + pad_x, bot_cy, num_txt, f_num, fill=0)
            draw_text_vcenter(draw, cx0 + pad_x + nw + 6, bot_cy + 6, unit_txt, f_unit, fill=0)

            dw, _ = text_size(draw, target_str, f_date)
            if cx0 + pad_x + nw + 36 + dw < cx1 - 10:
                draw_text_vcenter(draw, cx1 - dw - 14, bot_cy + 6, target_str, f_date, fill=0)


def _calc_habit_streak(records, today):
    rec_set = set(records or [])
    streak = 0
    d = today
    if d.strftime("%Y-%m-%d") not in rec_set:
        # If not checked in yet today, check yesterday to show ongoing streak
        d = today - timedelta(days=1)
    while d.strftime("%Y-%m-%d") in rec_set:
        streak += 1
        d -= timedelta(days=1)
    return streak


def measure_habits(data, cfg, weather_data):
    max_items = max(1, min(6, int(cfg.get("max_items") or 4)))
    habits = (data.get("habits") or [])[:max_items]
    n = max(1, len(habits))
    min_h = 44 + 28 + n * 38
    pref_h = 48 + 34 + n * 48
    return {"min_h": min(min_h, 240), "pref_h": min(pref_h, 300), "flexible": False}


def render_habits(draw, x, y, w, h, data, cfg, weather_data, now):
    max_items = max(1, min(6, int(cfg.get("max_items") or 4)))
    habits = (data.get("habits") or [])[:max_items]
    today = now.date()
    today_str = today.strftime("%Y-%m-%d")

    done_today = sum(1 for hb in habits if today_str in set(hb.get("records") or []))
    compact = h < 190
    bar_h = 36 if compact else 40

    draw_section_bar(
        draw, x, y, w, bar_h,
        "◆  每日习惯打卡 (近7日)",
        f"今日已完成 {done_today} / {len(habits)}",
        font=get_font(25 if compact else 28, bold=True),
    )

    box_y0 = y + bar_h + 8
    box_y1 = y + h
    draw.rounded_rectangle([(x, box_y0), (x + w, box_y1)], radius=12, outline=0, width=3)

    if not habits:
        f_empty = get_font(26)
        draw.text((x + 24, box_y0 + (box_y1 - box_y0 - 28) // 2), "暂无打卡习惯，可在手机端添加（如背词、运动、早睡）~", font=f_empty, fill=0)
        return

    # 7 days window ending today
    wd_chars = ["一", "二", "三", "四", "五", "六", "日"]
    days = [today - timedelta(days=6 - i) for i in range(7)]
    day_strs = [d.strftime("%Y-%m-%d") for d in days]
    day_labels = [wd_chars[d.weekday()] if i < 6 else "今" for i, d in enumerate(days)]

    # Column geometry
    streak_col_w = 136
    dot_step = 66
    dots_total_w = dot_step * 7
    dots_x0 = x + w - streak_col_w - dots_total_w
    name_max_w = dots_x0 - (x + 24) - 16

    # Table header row (weekday labels)
    hdr_h = 30 if compact else 34
    hdr_cy = box_y0 + hdr_h / 2 + 1
    f_hdr = get_font(20 if compact else 22, bold=True)
    for i, lbl in enumerate(day_labels):
        cx = dots_x0 + i * dot_step + dot_step // 2
        if i == 6:
            draw.rounded_rectangle([(cx - 17, box_y0 + 4), (cx + 17, box_y0 + hdr_h - 2)], radius=6, fill=0)
            draw_text_hcenter_vcenter(draw, cx, hdr_cy, lbl, f_hdr, fill=255)
        else:
            draw_text_hcenter_vcenter(draw, cx, hdr_cy, lbl, f_hdr, fill=0)

    draw_text_hcenter_vcenter(draw, x + w - streak_col_w // 2, hdr_cy, "连签", f_hdr, fill=0)
    draw.line([(x + 16, box_y0 + hdr_h + 2), (x + w - 16, box_y0 + hdr_h + 2)], fill=0, width=2)

    pad_bot = 6
    avail_h = (box_y1 - box_y0) - hdr_h - 6 - pad_bot
    min_row_h = 34
    max_fit = max(1, avail_h // min_row_h)
    show_habits = habits[:max_fit]
    row_h = avail_h // len(show_habits)

    f_name = get_font(25 if row_h >= 44 else 22, bold=True)
    f_streak = get_font(21 if row_h >= 44 else 19, bold=True)
    dot_r = 13 if row_h >= 44 else 11

    for idx, hb in enumerate(show_habits):
        ry = box_y0 + hdr_h + 5 + idx * row_h
        cy = ry + row_h / 2

        if idx > 0:
            draw.line([(x + 18, ry), (x + w - 18, ry)], fill=0, width=1)

        name = fit_text(draw, str(hb.get("name", "习惯")), f_name, name_max_w)
        draw_text_vcenter(draw, x + 24, cy, name, f_name, fill=0)

        rec_set = set(hb.get("records") or [])
        for i, ds in enumerate(day_strs):
            cx = dots_x0 + i * dot_step + dot_step // 2
            checked = ds in rec_set
            if checked:
                draw.ellipse([(cx - dot_r, cy - dot_r), (cx + dot_r, cy + dot_r)], fill=0)
                draw.line([(cx - dot_r * 0.44, cy + 0.5), (cx - dot_r * 0.08, cy + dot_r * 0.42)], fill=255, width=2)
                draw.line([(cx - dot_r * 0.08, cy + dot_r * 0.42), (cx + dot_r * 0.48, cy - dot_r * 0.36)], fill=255, width=2)
            else:
                draw.ellipse([(cx - dot_r, cy - dot_r), (cx + dot_r, cy + dot_r)], outline=0, width=3 if i == 6 else 2)

        streak = _calc_habit_streak(rec_set, today)
        st_txt = f"{streak} 天"
        sw, _ = text_size(draw, st_txt, f_streak)
        scx = x + w - streak_col_w // 2
        if streak >= 3:
            bw = max(56, sw + 22)
            bh = 28 if row_h >= 42 else 24
            draw.rounded_rectangle([(scx - bw / 2, cy - bh / 2), (scx + bw / 2, cy + bh / 2)], radius=8, fill=0)
            draw_text_hcenter_vcenter(draw, scx, cy, st_txt, f_streak, fill=255)
        else:
            draw_text_hcenter_vcenter(draw, scx, cy, st_txt, f_streak, fill=0)


def measure_words(data, cfg, weather_data):
    max_items = max(2, min(6, int(cfg.get("max_items") or 6)))
    words = (data.get("words") or [])[:max_items]
    rows = max(1, (len(words) + 1) // 2) if words else 1
    min_h = 44 + rows * 84 + (rows - 1) * 8
    pref_h = 52 + rows * 136 + (rows - 1) * 12
    return {"min_h": min_h, "pref_h": pref_h, "flexible": False}


def render_words(draw, x, y, w, h, data, cfg, weather_data, now):
    max_items = max(2, min(6, int(cfg.get("max_items") or 6)))
    words_to_show = (data.get("words") or [])[:max_items]
    compact = h < 290
    bar_h = 36 if compact else 42

    body_y = y + bar_h + 10
    body_h = max(80, h - bar_h - 10)

    draw_section_bar(
        draw, x, y, w, bar_h,
        f"◆  今日重点生词 ({len(words_to_show)} / {max_items})",
        font=get_font(25 if compact else 30, bold=True),
    )

    if not words_to_show:
        draw.rounded_rectangle([(x, body_y), (x + w, y + h)], radius=12, outline=0, width=3)
        draw_text_vcenter(draw, x + 24, body_y + body_h / 2, "暂无生词，可直接在手机端添加或随机抽词~", get_font(28), fill=0)
        return

    rows = (len(words_to_show) + 1) // 2
    col_gap = 28
    row_gap = 8 if body_h < 300 else 12
    col_w = (w - col_gap) // 2
    card_h = min(152, max(66, (body_h - row_gap * (rows - 1)) // rows))

    # Dynamic typography based on card height so all 6 words always fit cleanly
    if card_h >= 128:
        f_word = get_font(50, bold=True)
        f_phon = get_phonetic_font(24)
        f_trans = get_font(31)
    elif card_h >= 102:
        f_word = get_font(42, bold=True)
        f_phon = get_phonetic_font(21)
        f_trans = get_font(27)
    elif card_h >= 82:
        f_word = get_font(34, bold=True)
        f_phon = get_phonetic_font(18)
        f_trans = get_font(23)
    else:
        f_word = get_font(30, bold=True)
        f_phon = get_phonetic_font(16)
        f_trans = get_font(20)

    for i, w_item in enumerate(words_to_show):
        row = i // 2
        col = i % 2
        x0 = x + col * (col_w + col_gap)
        x1 = x0 + col_w
        y0 = body_y + row * (card_h + row_gap)
        y1 = y0 + card_h

        draw.rounded_rectangle([(x0, y0), (x1, y1)], radius=12, outline=0, width=3)

        word = str(w_item.get("word", "")).strip()
        phonetic = str(w_item.get("phonetic", "")).strip()
        pos = str(w_item.get("pos", "")).strip()
        trans = str(w_item.get("trans", "")).strip()
        short_trans = clean_trans(f"{pos} {trans}".strip())

        word_disp = fit_text(draw, word, f_word, col_w - 32)
        word_cy = y0 + card_h * 0.32
        trans_cy = y0 + card_h * 0.74
        ww = draw_text_vcenter(draw, x0 + 16, word_cy, word_disp, f_word, fill=0)

        if phonetic:
            pw, _ = text_size(draw, phonetic, f_phon)
            if x0 + 16 + ww + 12 + pw < x1 - 12:
                draw_text_vcenter(draw, x0 + 16 + ww + 12, word_cy + 4, phonetic, f_phon, fill=0)

        max_trans_w = col_w - 32
        trans_disp = fit_text(draw, short_trans, f_trans, max_trans_w)
        draw_text_vcenter(draw, x0 + 16, trans_cy, trans_disp, f_trans, fill=0)


def measure_todos(data, cfg, weather_data):
    todos = data.get("todos") or []
    max_items = max(2, min(8, int(cfg.get("max_items") or 5)))
    n = max(1, min(len(todos), max_items))
    min_h = 44 + max(110, n * 44 + 20)
    pref_h = 52 + max(180, n * 74 + 34)
    return {"min_h": min(min_h, 240), "pref_h": min(pref_h, 520), "flexible": True}


def render_todos(draw, x, y, w, h, data, cfg, weather_data, now):
    max_items = max(2, min(8, int(cfg.get("max_items") or 5)))
    todos = data.get("todos") or []
    undone_count = sum(1 for t in todos if not t.get("done", False))
    total_count = len(todos)

    compact = h < 240
    bar_h = 36 if compact else 42
    draw_section_bar(
        draw, x, y, w, bar_h,
        "◆  待办事项清单",
        f"待完成 {undone_count} / 总计 {total_count}",
        font=get_font(25 if compact else 30, bold=True),
    )

    box_y0 = y + bar_h + 10
    box_y1 = y + h
    draw.rounded_rectangle([(x, box_y0), (x + w, box_y1)], radius=14, outline=0, width=3)

    if not todos:
        draw.text((x + 28, box_y0 + (box_y1 - box_y0 - 34) // 2), "暂无待办事项，轻松度过今天吧~", font=get_font(32), fill=0)
        return

    sorted_todos = sorted(todos, key=lambda t: 1 if t.get("done", False) else 0)
    avail_h = (box_y1 - box_y0) - 24
    min_item_h = 44
    max_fit = max(1, min(max_items, avail_h // min_item_h))
    display_todos = sorted_todos[:max_fit]

    item_gap = min(84, avail_h // len(display_todos))
    if item_gap >= 66:
        f_todo = get_font(38)
        box_sz = 34
    elif item_gap >= 52:
        f_todo = get_font(32)
        box_sz = 30
    else:
        f_todo = get_font(27)
        box_sz = 26

    # Top-aligned natural flow when only a few todos exist
    start_y = box_y0 + 18

    for idx, todo in enumerate(display_todos):
        is_done = bool(todo.get("done", False))
        text = str(todo.get("text", ""))
        row_cy = start_y + idx * item_gap + item_gap // 2

        bx = x + 26
        by = row_cy - box_sz // 2
        draw.rectangle([(bx, by), (bx + box_sz, by + box_sz)], outline=0, width=3)

        if is_done:
            draw.line([(bx + 5, by + box_sz * 0.52), (bx + box_sz * 0.42, by + box_sz * 0.80)], fill=0, width=4)
            draw.line([(bx + box_sz * 0.42, by + box_sz * 0.80), (bx + box_sz * 0.85, by + box_sz * 0.22)], fill=0, width=4)

        tx = bx + box_sz + 20
        max_tw = (x + w) - tx - 22
        todo_disp = fit_text(draw, text, f_todo, max_tw)
        tw, th = text_size(draw, todo_disp, f_todo)
        ty = row_cy - th // 2 - 2
        draw.text((tx, ty), todo_disp, font=f_todo, fill=0)

        if is_done:
            strike_y = row_cy
            draw.line([(tx, strike_y), (tx + tw, strike_y)], fill=0, width=3)


WIDGET_REGISTRY = {
    "weather": (measure_weather, render_weather),
    "countdown": (measure_countdown, render_countdown),
    "habits": (measure_habits, render_habits),
    "words": (measure_words, render_words),
    "todos": (measure_todos, render_todos),
}


def allocate_heights(specs, avail_h, gap):
    """
    Two-phase elastic vertical allocator:
    1. If preferred heights fit, distribute surplus space to flexible widgets (todos/words).
    2. If preferred heights exceed avail_h, proportionally compress down toward min_h.
    3. If even min_h exceeds avail_h, scale proportionally so nothing ever overlaps or clips.
    """
    n = len(specs)
    if n == 0:
        return []
    usable = max(100, avail_h - gap * (n - 1))
    sum_pref = sum(s["pref_h"] for s in specs)
    sum_min = sum(s["min_h"] for s in specs)

    if sum_pref <= usable:
        heights = [s["pref_h"] for s in specs]
        surplus = usable - sum_pref
        flex_indices = [i for i, s in enumerate(specs) if s.get("flexible")]
        if flex_indices and surplus > 0:
            per = surplus // len(flex_indices)
            for idx in flex_indices:
                heights[idx] += per
            heights[flex_indices[-1]] += surplus - per * len(flex_indices)
        return heights

    if sum_min <= usable:
        extra = usable - sum_min
        denom = max(1, sum_pref - sum_min)
        heights = [
            s["min_h"] + int(extra * (s["pref_h"] - s["min_h"]) / denom)
            for s in specs
        ]
        # Give any rounding remainder to the last widget
        diff = usable - sum(heights)
        heights[-1] += diff
        return heights

    # Extreme overflow (many widgets all enabled): proportional shrink from min_h
    heights = [max(72, int(s["min_h"] * usable / max(1, sum_min))) for s in specs]
    diff = usable - sum(heights)
    heights[-1] = max(72, heights[-1] + diff)
    return heights


def render_dashboard(data, output_path=None, weather_data=None):
    width, height = 1072, 1448
    margin = 44
    usable_w = width - margin * 2

    img = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(img)
    now = datetime.now(CST)

    layout = data.get("layout") or DEFAULT_LAYOUT
    header_cfg = layout.get("header") or DEFAULT_LAYOUT["header"]
    footer_cfg = layout.get("footer") or DEFAULT_LAYOUT["footer"]
    widgets_cfg = layout.get("widgets") or DEFAULT_LAYOUT["widgets"]

    # 1. Header
    top_y = render_header(draw, width, margin, now, header_cfg, weather_data, kindle_status=data.get("kindle_status"))

    # 2. Footer
    bottom_limit = render_footer(draw, width, height, margin, now, data, footer_cfg)

    # 3. Active Widgets
    active_widgets = []
    for w_cfg in widgets_cfg:
        wid = w_cfg.get("id")
        if w_cfg.get("enabled", True) and wid in WIDGET_REGISTRY:
            measure_fn, render_fn = WIDGET_REGISTRY[wid]
            spec = measure_fn(data, w_cfg, weather_data)
            active_widgets.append((wid, w_cfg, spec, render_fn))

    if not active_widgets:
        f_msg = get_font(34)
        msg = "当前未启用任何看板模块，请在手机管理端勾选开启"
        mw, mh = text_size(draw, msg, f_msg)
        draw.text(((width - mw) // 2, (top_y + bottom_limit - mh) // 2), msg, font=f_msg, fill=0)
    else:
        n = len(active_widgets)
        gap = 16 if n >= 4 else 22
        avail_h = max(120, bottom_limit - top_y)
        heights = allocate_heights([x[2] for x in active_widgets], avail_h, gap)

        cur_y = top_y
        for (wid, w_cfg, _, render_fn), alloc_h in zip(active_widgets, heights):
            render_fn(draw, margin, cur_y, usable_w, alloc_h, data, w_cfg, weather_data, now)
            cur_y += alloc_h + gap

    if output_path:
        img.save(output_path, "PNG", optimize=True)
    return img


if __name__ == "__main__":
    today_s = datetime.now(CST).date()
    demo_weather = {
        "ok": True,
        "city": "上海",
        "temp": 14,
        "apparent": 12,
        "humidity": 58,
        "wind": 12,
        "desc": "多云",
        "icon": "partly_cloudy",
        "today_min": 8,
        "today_max": 17,
        "rain_prob": 20,
        "tip": "天气舒适，适宜出行与安排计划",
        "forecast": [
            {"label": "今天", "icon": "partly_cloudy", "min": 8, "max": 17},
            {"label": "明天", "icon": "sun", "min": 9, "max": 19},
            {"label": "后天", "icon": "rain", "min": 10, "max": 15},
        ],
    }
    demo = {
        "note": "保持专注与热爱，每天进步一点点！",
        "updated_at": datetime.now(CST).strftime("%Y-%m-%d %H:%M"),
        "countdowns": [
            {"id": "c1", "title": "元旦假期", "date": "2027-01-01", "mode": "countdown"},
            {"id": "c2", "title": "春节回家", "date": "2027-02-06", "mode": "countdown"},
            {"id": "c3", "title": "坚持早起", "date": "2026-10-01", "mode": "countup"},
        ],
        "habits": [
            {"id": "h1", "name": "背诵生词 20 个", "records": [(today_s - timedelta(days=i)).strftime("%Y-%m-%d") for i in (0, 1, 2, 3, 5)]},
            {"id": "h2", "name": "运动 30 分钟", "records": [(today_s - timedelta(days=i)).strftime("%Y-%m-%d") for i in (0, 2, 3, 4)]},
            {"id": "h3", "name": "23点前早睡", "records": [(today_s - timedelta(days=i)).strftime("%Y-%m-%d") for i in (1, 2, 3, 4, 5, 6)]},
        ],
        "words": [
            {"word": "resilience", "phonetic": "[rɪˈzɪliəns]", "pos": "n.", "trans": "韧性；恢复力"},
            {"word": "serendipity", "phonetic": "[ˌserənˈdɪpəti]", "pos": "n.", "trans": "意外的机缘"},
            {"word": "pragmatic", "phonetic": "[præɡˈmætɪk]", "pos": "adj.", "trans": "务实的；注重实效的"},
            {"word": "catalyst", "phonetic": "[ˈkætəlɪst]", "pos": "n.", "trans": "催化剂；促成因素"},
        ],
        "todos": [
            {"id": "1", "text": "早晨完成每日生词背诵与复习", "done": False},
            {"id": "2", "text": "部署低功耗 Kindle 看板新版服务端", "done": True},
            {"id": "3", "text": "整理今晚阅读书单与洗漱", "done": False},
            {"id": "4", "text": "预约周末体检并检查日程", "done": False},
        ],
    }
    render_dashboard(demo, "test_dashboard.png", weather_data=demo_weather)
    print("Rendered test_dashboard.png successfully!")
