"""KRX 접속 없이 가짜 데이터로 판정 로직과 전체 흐름을 검사한다.  python test_scanner.py"""
import tempfile
from datetime import datetime
from pathlib import Path

import pandas as pd

import intraday, public_data, rules, scanner
from data import KST

DAYS = [d.strftime("%Y%m%d") for d in pd.bdate_range(end="2026-12-22", periods=140)]


def series(last, base=1000, n=140):
    """n-1일간 횡보 후 마지막 날은 last=(시,고,저,종,거래량)"""
    rows = [(base, base + 10, base - 10, base, 1000)] * (n - 1) + [last]
    df = pd.DataFrame(rows, columns=["시가", "고가", "저가", "종가", "거래량"])
    df["거래대금"] = df["종가"] * df["거래량"]
    df["등락률"] = (df["종가"] / df["종가"].shift() - 1).fillna(0) * 100
    return df


BREAKOUT = series((1005, 1110, 1000, 1100, 5000))                 # +10% 강한 돌파
INVERTED = series((1020, 1100, 1018, 1035, 5000))                 # 갭상승 역망치
FLAT = series((1000, 1005, 995, 999, 900))


def row(h, f=1e8, i=1e8, p=-2e8):
    t = rules.analyze(h)
    return {**t, **rules.supply([f] * 5, [i] * 5, [p] * 5, t["거래대금"])}


def test_rules():
    a = row(BREAKOUT)
    assert a["캔들"] == "강한 양봉" and a["골든크로스"] and a["돌파60"]
    assert rules.grade(a) == "A"
    assert rules.grade(row(BREAKOUT, -1e8, -1e8, 2e8)) == ""      # 수급 없으면 제외
    d = row(INVERTED)
    assert d["캔들"].startswith("역망치") and d["갭상승"]
    assert rules.grade({**d, "골든크로스": ""}) == "D"
    assert rules.grade(row(FLAT)) == ""
    assert rules.analyze(series((1000, 1010, 990, 1000, 1000), n=30)) is None  # 상장 초기


def test_split_adjust():
    h = series((200, 202, 198, 200, 1000))
    h.loc[:138, ["시가", "고가", "저가", "종가"]] = [1000, 1010, 990, 1000]
    h.loc[139, "등락률"] = 0.0                                      # 1:5 분할, 기준가 대비 보합
    adj = rules.adjust(h)
    assert abs(adj["종가"].iloc[0] - 200) < 0.01


def test_restore_closes():
    mk = lambda close, base: pd.DataFrame({"시가": [100.0], "고가": [110.0], "저가": [90.0], "종가": [close],
                                          "거래량": [10], "등락률": [0.0], "Changes": [close - base], "base": [base]},
                                          index=["A"])
    days = {"20261221": mk(105.0, 100.0), "20261222": mk(108.0, 107.0)}  # 21일 확정 종가는 107
    public_data.restore_closes(days)
    assert days["20261221"].loc["A", "종가"] == 107 and round(days["20261221"].loc["A", "등락률"], 2) == 7.0


def test_date():
    assert scanner.default_date(datetime(2026, 12, 23, 10, 46, tzinfo=KST)) == "20261222"
    assert scanner.default_date(datetime(2026, 12, 23, 19, 0, tzinfo=KST)) == "20261223"


class Fake:
    stocks = {"000001": BREAKOUT, "000002": INVERTED, "000003": FLAT, "000004": BREAKOUT}

    def trading_days(self, end, n):
        return DAYS[-n:]

    def day_prices(self, date, market):
        if market == "KOSDAQ":
            codes, caps = ["000004"], [1e10]                       # 500억 미만 → 제외
        else:
            codes, caps = ["000001", "000002", "000003"], [1e11] * 3
        df = pd.DataFrame([self.stocks[c].iloc[DAYS.index(date)] for c in codes], index=codes)
        df["시가총액"] = caps
        return df

    def net_buy(self, date, market, investor):
        v = -2e8 if investor == "개인" else 1e8
        return pd.Series({c: v for c in self.stocks})

    def market_flow(self, date, market):
        return pd.Series({"개인": -1e11, "외국인": 5e10, "연기금": 5e10})

    def index_ohlcv(self, code, end):
        return pd.DataFrame({"종가": [2500.0, 2525.0]})

    def name(self, ticker):
        return "테스트" + ticker[-1]


def test_intraday():
    with tempfile.TemporaryDirectory() as tmp:
        now = datetime(2026, 12, 22, 11, 7, tzinfo=KST)
        text = intraday.run(Fake(), now, Path(tmp))
        assert "테스트1" in text and "테스트3" not in text, text


def test_end_to_end():
    with tempfile.TemporaryDirectory() as tmp:
        date, c = scanner.scan(Fake(), "20261222")
        assert {r["코드"] for r in c} == {"000001", "000002"}, c
        out = scanner.run(Fake(), "20261222", Path(tmp))
        html = out.read_text(encoding="utf-8")
        assert "20일 합계" in html
        assert "테스트1" in html and "+1.00%" in html and out.with_suffix(".xlsx").exists()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("통과", name)
