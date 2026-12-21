"""
Pure-Python Chinese Lunar Calendar, 24 Solar Terms, and Year Progress utilities (1900-2100).
Zero third-party dependencies.
"""

from datetime import date, datetime, timedelta, timezone

CST = timezone(timedelta(hours=8))

# 1900-2100 农历编码表 (201 entries)
# bit 0..3: 闰月月份 (0 表示无闰月)
# bit 4..15: 1~12月大小月 (1=30天, 0=29天), 高位为1月
# bit 16: 闰月大小 (1=30天, 0=29天)
LUNAR_INFO = [
    0x04BD8, 0x04AE0, 0x0A570, 0x054D5, 0x0D260, 0x0D950, 0x16554, 0x056A0, 0x09AD0, 0x055D2,
    0x04AE0, 0x0A5B6, 0x0A4D0, 0x0D250, 0x1D255, 0x0B540, 0x0D6A0, 0x0ADA2, 0x095B0, 0x14977,
    0x04970, 0x0A4B0, 0x0B4B5, 0x06A50, 0x06D40, 0x1AB54, 0x02B60, 0x09570, 0x052F2, 0x04970,
    0x06566, 0x0D4A0, 0x0EA50, 0x06E95, 0x05AD0, 0x02B60, 0x186E3, 0x092E0, 0x1C8D7, 0x0C950,
    0x0D4A0, 0x1D8A6, 0x0B550, 0x056A0, 0x1A5B4, 0x025D0, 0x092D0, 0x0D2B2, 0x0A950, 0x0B557,
    0x06CA0, 0x0B550, 0x15355, 0x04DA0, 0x0A5B0, 0x14573, 0x052B0, 0x0A9A8, 0x0E950, 0x06AA0,
    0x0AEA6, 0x0AB50, 0x04B60, 0x0AAE4, 0x0A570, 0x05260, 0x0F263, 0x0D950, 0x05B57, 0x056A0,
    0x096D0, 0x04DD5, 0x04AD0, 0x0A4D0, 0x0D4D4, 0x0D250, 0x0D558, 0x0B540, 0x0B6A0, 0x195A6,
    0x095B0, 0x049B0, 0x0A974, 0x0A4B0, 0x0B27A, 0x06A50, 0x06D40, 0x0AF46, 0x0AB60, 0x09570,
    0x04AF5, 0x04970, 0x064B0, 0x074A3, 0x0EA50, 0x06B58, 0x05AC0, 0x0AB60, 0x096D5, 0x092E0,
    0x0C960, 0x0D954, 0x0D4A0, 0x0DA50, 0x07552, 0x056A0, 0x0ABB7, 0x025D0, 0x092D0, 0x0CAB5,
    0x0A950, 0x0B4A0, 0x0BAA4, 0x0AD50, 0x055D9, 0x04BA0, 0x0A5B0, 0x15176, 0x052B0, 0x0A930,
    0x07954, 0x06AA0, 0x0AD50, 0x05B52, 0x04B60, 0x0A6E6, 0x0A4E0, 0x0D260, 0x0EA65, 0x0D530,
    0x05AA0, 0x076A3, 0x096D0, 0x04AFB, 0x04AD0, 0x0A4D0, 0x1D0B6, 0x0D250, 0x0D520, 0x0DD45,
    0x0B5A0, 0x056D0, 0x055B2, 0x049B0, 0x0A577, 0x0A4B0, 0x0AA50, 0x1B255, 0x06D20, 0x0ADA0,
    0x14B63, 0x09370, 0x049F8, 0x04970, 0x064B0, 0x168A6, 0x0EA50, 0x06B20, 0x1A6C4, 0x0AAE0,
    0x092E0, 0x0D2E3, 0x0C960, 0x0D557, 0x0D4A0, 0x0DA50, 0x05D55, 0x056A0, 0x0A6D0, 0x055D4,
    0x052D0, 0x0A9B8, 0x0A950, 0x0B4A0, 0x0B6A6, 0x0AD50, 0x055A0, 0x0ABA4, 0x0A5B0, 0x052B0,
    0x0B273, 0x06930, 0x07337, 0x06AA0, 0x0AD50, 0x14B55, 0x04B60, 0x0A570, 0x054E4, 0x0D160,
    0x0E968, 0x0D520, 0x0DAA0, 0x16AA6, 0x056D0, 0x04AE0, 0x0A9D4, 0x0A2D0, 0x0D150, 0x0F252,
    0x0D520,
]

LUNAR_MONTHS = ["正", "二", "三", "四", "五", "六", "七", "八", "九", "十", "冬", "腊"]
LUNAR_DAYS = [
    "初一", "初二", "初三", "初四", "初五", "初六", "初七", "初八", "初九", "初十",
    "十一", "十二", "十三", "十四", "十五", "十六", "十七", "十八", "十九", "二十",
    "廿一", "廿二", "廿三", "廿四", "廿五", "廿六", "廿七", "廿八", "廿九", "三十",
]
TIAN_GAN = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
DI_ZHI = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
SHENG_XIAO = ["鼠", "牛", "虎", "兔", "龙", "蛇", "马", "羊", "猴", "鸡", "狗", "猪"]

SOLAR_TERMS = [
    "小寒", "大寒", "立春", "雨水", "惊蛰", "春分",
    "清明", "谷雨", "立夏", "小满", "芒种", "夏至",
    "小暑", "大暑", "立秋", "处暑", "白露", "秋分",
    "寒露", "霜降", "立冬", "小雪", "大雪", "冬至",
]

# 节气基准偏移分钟数（相对 1900-01-06 02:05 UTC+8）
SOLAR_TERM_INFO = [
    0, 21208, 42467, 63836, 85337, 107014,
    128867, 150921, 173149, 195551, 218072, 240693,
    263343, 285989, 308563, 331033, 353350, 375494,
    397447, 419210, 440795, 462224, 483532, 504758,
]

SOLAR_FESTIVALS = {
    (1, 1): "元旦",
    (2, 14): "情人节",
    (3, 8): "妇女节",
    (5, 1): "劳动节",
    (6, 1): "儿童节",
    (10, 1): "国庆节",
    (12, 25): "圣诞节",
}

LUNAR_FESTIVALS = {
    (1, 1): "春节",
    (1, 15): "元宵节",
    (5, 5): "端午节",
    (7, 7): "七夕",
    (8, 15): "中秋节",
    (9, 9): "重阳节",
    (12, 8): "腊八节",
}


def _leap_month(year):
    return LUNAR_INFO[year - 1900] & 0xF


def _leap_days(year):
    if _leap_month(year):
        return 30 if (LUNAR_INFO[year - 1900] & 0x10000) else 29
    return 0


def _month_days(year, month):
    return 30 if (LUNAR_INFO[year - 1900] & (0x10000 >> month)) else 29


def _year_days(year):
    total = 348
    info = LUNAR_INFO[year - 1900]
    mask = 0x8000
    while mask > 0x8:
        if info & mask:
            total += 1
        mask >>= 1
    return total + _leap_days(year)


def get_solar_term(d: date) -> str:
    """Return the 24 solar term name if date d falls on one, else ''."""
    base = datetime(1900, 1, 6, 2, 5, tzinfo=CST)
    idx_start = (d.month - 1) * 2
    for idx in (idx_start, idx_start + 1):
        if 0 <= idx < 24:
            # 31556925.9747 seconds per tropical year
            offset_sec = 31556925.9747 * (d.year - 1900) + SOLAR_TERM_INFO[idx] * 60
            term_dt = base + timedelta(seconds=offset_sec)
            if term_dt.year == d.year and term_dt.month == d.month and term_dt.day == d.day:
                return SOLAR_TERMS[idx]
    return ""


def solar_to_lunar(d: date) -> dict:
    """Convert Gregorian date (1900-01-31 ~ 2100-12-31) to Chinese Lunar info."""
    if d.year < 1900 or d.year > 2100:
        return {"text": "", "ganzhi": "", "zodiac": "", "term": "", "festival": ""}

    base = date(1900, 1, 31)
    offset = (d - base).days
    if offset < 0:
        return {"text": "", "ganzhi": "", "zodiac": "", "term": "", "festival": ""}

    lunar_year = 1900
    while lunar_year < 2101 and offset >= _year_days(lunar_year):
        offset -= _year_days(lunar_year)
        lunar_year += 1

    leap = _leap_month(lunar_year)
    is_leap = False
    lunar_month = 1
    while lunar_month <= 12:
        if leap > 0 and lunar_month == (leap + 1) and not is_leap:
            lunar_month -= 1
            is_leap = True
            days_in_month = _leap_days(lunar_year)
        else:
            days_in_month = _month_days(lunar_year, lunar_month)

        if offset < days_in_month:
            break
        offset -= days_in_month
        if is_leap and lunar_month == leap:
            is_leap = False
        lunar_month += 1

    lunar_day = offset + 1
    month_str = ("闰" if is_leap else "") + LUNAR_MONTHS[lunar_month - 1] + "月"
    day_str = LUNAR_DAYS[lunar_day - 1]

    gan = TIAN_GAN[(lunar_year - 4) % 10]
    zhi = DI_ZHI[(lunar_year - 4) % 12]
    zodiac = SHENG_XIAO[(lunar_year - 4) % 12]
    term = get_solar_term(d)

    festival = ""
    if not is_leap:
        if (lunar_month, lunar_day) in LUNAR_FESTIVALS:
            festival = LUNAR_FESTIVALS[(lunar_month, lunar_day)]
        elif lunar_month == 12 and lunar_day == _month_days(lunar_year, 12):
            festival = "除夕"
    if not festival and (d.month, d.day) in SOLAR_FESTIVALS:
        festival = SOLAR_FESTIVALS[(d.month, d.day)]

    return {
        "year": lunar_year,
        "month": lunar_month,
        "day": lunar_day,
        "is_leap": is_leap,
        "text": f"农历{month_str}{day_str}",
        "short": f"{month_str}{day_str}",
        "ganzhi": f"{gan}{zhi}年",
        "zodiac": zodiac,
        "term": term,
        "festival": festival,
    }


def get_year_progress(d: date) -> dict:
    """Compute current day-of-year and percentage elapsed."""
    year_start = date(d.year, 1, 1)
    next_year_start = date(d.year + 1, 1, 1)
    total_days = (next_year_start - year_start).days
    passed_days = (d - year_start).days + 1
    remaining_days = total_days - passed_days
    pct = round(passed_days * 100.0 / total_days, 1)
    week_num = d.isocalendar()[1]
    return {
        "year": d.year,
        "passed_days": passed_days,
        "total_days": total_days,
        "remaining_days": remaining_days,
        "percent": pct,
        "week_num": week_num,
    }
