"""선정 조건과 등급 판정. 기준값은 여기서 바꾼다."""
import pandas as pd

MIN_MARKET_CAP = 50_000_000_000   # 500억 원
SURGE_PCT = 15.0                  # 급등 종목 기준
CROSS_WINDOW = 3                  # 골든크로스를 '최근'으로 보는 거래일 수
VOLUME_RATIO = 1.5                # 직전 20일 평균 대비 거래량·거래대금
STRONG_PCT = 3.0                  # 강한 양봉 최소 상승률
STRONG_BODY = 0.5                 # 강한 양봉: 몸통 / 전체 길이
NEAR_BREAKOUT = 0.97              # 돌파 임박: 20일 고점의 97% 이상


def adjust(hist):
    """KRX 등락률(기준가 대비)로 수정주가를 만든다. 액면분할·증자로 이동평균이 왜곡되는 것을 막음."""
    raw = hist["종가"].astype(float)
    ratio = 1 + hist["등락률"].astype(float) / 100
    adj = raw.copy()
    for i in range(len(hist) - 2, -1, -1):
        r = ratio.iloc[i + 1]
        base = raw.iloc[i + 1] / r if r > 0 else raw.iloc[i]
        # 등락률 반올림 오차는 무시하고, 기준가가 0.5% 넘게 다를 때만 조정
        factor = base / raw.iloc[i] if raw.iloc[i] > 0 and abs(base / raw.iloc[i] - 1) > 0.005 else 1.0
        adj.iloc[i] = raw.iloc[i] * factor * (adj.iloc[i + 1] / raw.iloc[i + 1])
    f = adj / raw
    out = hist.copy()
    for c in ("시가", "고가", "저가", "종가"):
        out[c] = hist[c].astype(float) * f
    out["거래량"] = hist["거래량"].astype(float) / f
    return out


def analyze(hist):
    """hist: 한 종목의 일별 표(오래된→최신, 마지막 행이 분석일). 분석 불가면 None."""
    hist = hist[(hist["거래량"] > 0) & (hist["시가"] > 0)]  # 거래정지일 제외
    if len(hist) < 61:
        return None
    h = adjust(hist)
    c = h["종가"]
    ma = {n: c.rolling(n).mean() for n in (5, 20, 60, 120)}
    t, p = h.iloc[-1], h.iloc[-2]
    o, hi, lo, cl = (float(t[k]) for k in ("시가", "고가", "저가", "종가"))
    pct = float(t["등락률"])

    crosses = []
    for n in (20, 60):
        diff = (ma[5] - ma[n]).dropna()
        recent = diff.iloc[-(CROSS_WINDOW + 1):]
        crossed = any(a <= 0 < b for a, b in zip(recent.iloc[:-1], recent.iloc[1:]))
        if crossed and diff.iloc[-1] > 0:
            crosses.append(f"5/{n}")

    high20 = float(h["고가"].iloc[-21:-1].max())
    high60 = float(h["고가"].iloc[-61:-1].max())
    vol_ratio = float(t["거래량"] / h["거래량"].iloc[-21:-1].mean())
    val_ratio = float(t["거래대금"] / h["거래대금"].iloc[-21:-1].mean())

    rng = hi - lo
    body = abs(cl - o)
    upper, lower = hi - max(o, cl), min(o, cl) - lo
    gap_up = o > float(p["종가"])
    bullish = cl > o
    strong = bool(bullish and pct >= STRONG_PCT and rng > 0 and body / rng >= STRONG_BODY)
    inv_hammer = bool(rng > 0 and body > 0 and upper >= 2 * body and lower <= body and body / rng <= 0.35)
    # 갭상승 후 윗꼬리를 달았지만 전일 종가·당일 시가를 지킨 캔들
    gap_hold = bool(gap_up and cl >= o and cl > float(p["종가"]) and rng > 0 and upper / rng >= 0.3)
    limit_up = bool(pct >= 29.5 and cl == hi)  # 점상한가 등 몸통이 작은 상한가

    if limit_up:
        candle = "상한가"
    elif inv_hammer:
        candle = "역망치형" + ("(양봉)" if bullish else "(음봉)")
    elif strong:
        candle = "강한 양봉"
    elif gap_hold:
        candle = "갭상승 매물소화"
    else:
        candle = "일반 양봉" if bullish else "음봉" if cl < o else "보합(도지)"

    m5, m20, m60, m120 = (float(ma[n].iloc[-1]) for n in (5, 20, 60, 120))
    if m5 > m20 > m60:
        array = "정배열"
    elif m5 < m20 < m60:
        array = "역배열"
    else:
        array = "혼조"

    break20, break60 = cl > high20, cl > high60
    level = high60 if break60 else high20
    # 지지: 종가 아래의 돌파가·이평선·당일 저가 중 가장 가까운 값 / 저항: 위의 고점
    supports = [x for x in (level, m5, m20, m60, lo) if x < cl]
    high120 = float(h["고가"].iloc[-120:].max())
    resist = [x for x in (high20, high60, high120, hi) if x > cl]

    # 차트용 최근 120일: [날짜, 시, 고, 저, 종, 거래량, MA5, MA20, MA60, MA120]
    dates = h["날짜"] if "날짜" in h else pd.Series(range(len(h)), index=h.index)
    table = pd.concat([h[["시가", "고가", "저가", "종가", "거래량"]]] + [ma[n] for n in (5, 20, 60, 120)], axis=1)
    chart = [[str(d)] + [None if v != v else round(float(v), 1) for v in row]
             for d, row in zip(dates.iloc[-120:], table.iloc[-120:].itertuples(index=False))]

    return {
        "차트": chart,
        "시가": o, "고가": hi, "저가": lo, "종가": cl, "등락률": pct,
        "거래량": float(t["거래량"]), "거래대금": float(t["거래대금"]),
        "MA5": m5, "MA20": m20, "MA60": m60, "MA120": m120 if m120 == m120 else None,
        "골든크로스": ", ".join(crosses), "배열": array,
        "20일고점": high20, "60일고점": high60, "돌파20": break20, "돌파60": break60,
        "돌파가": level if break20 or break60 else None,
        "캔들": candle, "갭상승": gap_up,
        "강한캔들": strong or limit_up,
        "예외캔들": bool(strong or limit_up or gap_hold or (inv_hammer and cl >= float(p["종가"]))),
        "상승캔들": bool(bullish or limit_up),
        "거래량비": vol_ratio, "거래대금비": val_ratio,
        "거래증가": vol_ratio >= VOLUME_RATIO or val_ratio >= VOLUME_RATIO,
        "지지선": max(supports) if supports else None,
        "저항선": min(resist) if resist else None,
    }


def streak(values):
    n = 0
    for v in reversed(values):
        if v > 0:
            n += 1
        else:
            break
    return n


def supply(foreign, inst, indiv, trade_value):
    """각 인자는 날짜순 순매수 금액 목록(마지막이 분석일)."""
    f, i, p = foreign[-1], inst[-1], indiv[-1]
    return {
        "외국인": f, "기관": i, "개인": p,
        "외국인연속": streak(foreign), "기관연속": streak(inst),
        "외인3일": sum(foreign[-3:]), "외인5일": sum(foreign[-5:]),
        "기관3일": sum(inst[-3:]), "기관5일": sum(inst[-5:]),
        "수급비중": (f + i) / trade_value * 100 if trade_value else 0.0,
        "수급": f > 0 or i > 0,
        "동반매수": f > 0 and i > 0,
        "개인매도흡수": p < 0 and f + i > 0,
    }


def unknown_supply():
    """수급 데이터가 없을 때: 값은 미확인(None), 조건은 충족으로 치지 않는다."""
    out = dict.fromkeys(["외국인", "기관", "개인", "외국인연속", "기관연속", "외인3일", "외인5일",
                         "기관3일", "기관5일", "수급비중"])
    return {**out, "수급": False, "동반매수": False, "개인매도흡수": False}


def grade(r):
    """한 종목에 등급 하나만 부여. 우선순위 A > D > B > C."""
    breakout = r["돌파20"] or r["돌파60"]
    if r["골든크로스"] and r["강한캔들"] and breakout and r["수급"] and r["거래증가"]:
        return "A"
    if (r["등락률"] < SURGE_PCT and r["갭상승"] and r["예외캔들"] and breakout
            and r["수급"] and r["거래증가"]):
        return "D"
    if r["상승캔들"] and r["거래증가"] and breakout and r["수급"]:
        return "B"
    if r["등락률"] >= SURGE_PCT:
        return "C"
    # 돌파 임박: 아직 못 넘었지만 고점 근처 + 단기선 우위 + 수급
    if (not breakout and r["종가"] >= r["20일고점"] * NEAR_BREAKOUT and r["MA5"] > r["MA20"]
            and r["상승캔들"] and r["거래증가"] and r["수급"]):
        return "C"
    return ""


def score(r):
    """TOP 5 정렬용 점수(0~100). 원 프롬프트의 3대 우선순위에 가중치."""
    s = 25 if r["골든크로스"] else 10 if r["배열"] == "정배열" else 0
    s += 25 if r["돌파60"] else 15 if r["돌파20"] else 0
    s += 10 if r["동반매수"] else 5 if r["수급"] else 0
    s += min(max(r["수급비중"] or 0, 0), 20) * 0.75          # 최대 15
    s += min(r["거래대금비"], 5) * 2                     # 최대 10
    s += 10 if r["강한캔들"] else 5 if r["예외캔들"] else 0
    s += 5 if r["개인매도흡수"] else 0
    return round(s, 1)
