"""장마감 돌파주 스캐너.  사용법: python scanner.py [YYYYMMDD]"""
import json, os, sys, webbrowser
from datetime import datetime

import pandas as pd

import report, rules
from data import BASE, KST, MARKETS, KrxData, dart_filings

HISTORY_DAYS = 140
FLOW_DAYS = 20
INVESTORS = ("외국인", "기관합계", "개인")


def default_date(now=None):
    """수급이 확정되기 전(18시 이전)에는 전 거래일을 분석한다."""
    now = now or datetime.now(KST)
    d = pd.Timestamp(now.date())
    if now.hour < 18:
        d -= pd.Timedelta(days=1)
    return d.strftime("%Y%m%d")


def market_summary(src, date):
    if not getattr(src, "has_flows", True):
        return []
    rows = []
    for market, code in (("KOSPI", "1001"), ("KOSDAQ", "2001")):
        idx = src.index_ohlcv(code, date)["종가"]
        flow = src.market_flow(date, market)
        pick = lambda *names: sum(flow.get(n, 0) for n in names)
        inst = pick("기관합계") if "기관합계" in flow.index else pick(
            "금융투자", "보험", "투신", "사모", "은행", "기타금융", "연기금")
        foreign = pick("외국인합계") if "외국인합계" in flow.index else pick("외국인", "기타외국인")
        rows.append([market, f"{idx.iloc[-1]:,.2f}", f"{(idx.iloc[-1] / idx.iloc[-2] - 1) * 100:+.2f}%",
                     report.eok(foreign), report.eok(inst), report.eok(pick("개인"))])
    return rows


def scan(src, date, elapsed=None):
    """elapsed: 장중 실행 시 정규장 경과 비율(0~1). 수급은 전 거래일까지의 확정치를 쓴다."""
    days = src.trading_days(date, HISTORY_DAYS)
    date = days[-1]  # 휴장일을 넣으면 직전 거래일
    candidates = []
    has_flows = getattr(src, "has_flows", True)
    for market in MARKETS:
        print(f"[{market}] 시세 {len(days)}일치 수집 (처음 실행은 몇 분 걸립니다)")
        frames = [src.day_prices(d, market).assign(날짜=d) for d in days]
        hist = pd.concat(frames).rename_axis("티커").reset_index()
        today = frames[-1]
        codes = set(today[today["시가총액"] >= rules.MIN_MARKET_CAP].index)

        flow_days = days[-FLOW_DAYS - 1:-1] if elapsed else days[-FLOW_DAYS:]
        if has_flows:
            print(f"[{market}] 수급 {FLOW_DAYS}일치 수집")
            flows = {inv: [src.net_buy(d, market, inv) for d in flow_days] for inv in INVESTORS}

        print(f"[{market}] {len(codes)}종목 분석")
        for code, h in hist[hist["티커"].isin(codes)].groupby("티커"):
            h = h.sort_values("날짜")
            if h["날짜"].iloc[-1] != date:
                continue
            tech = rules.analyze(h.reset_index(drop=True))
            if tech is None:
                continue
            flow_value = tech["거래대금"]
            if elapsed:  # 지금까지의 거래를 하루치로 환산해 20일 평균과 비교
                flow_value = float(h["거래대금"].iloc[-2])
                tech["거래량비"] /= elapsed
                tech["거래대금비"] /= elapsed
                tech["거래증가"] = max(tech["거래량비"], tech["거래대금비"]) >= rules.VOLUME_RATIO
            if has_flows:
                # 순매수 표에 없는 종목은 그날 해당 투자자의 순매수가 0
                f, i, p = ([float(s.get(code, 0)) for s in flows[inv]] for inv in INVESTORS)
                r = {**tech, **rules.supply(f, i, p, flow_value)}
                r["등급"] = rules.grade(r)
                r["수급일별"] = list(zip(flow_days, f, i, p))
            else:
                r = {**tech, **rules.unknown_supply()}
                g = rules.grade({**r, "수급": True})  # 수급 조건은 빼고 기술적 조건만 판정
                r["등급"] = "기술" + g if g else ""
            if not r["등급"] and r["등락률"] < rules.SURGE_PCT:
                continue
            r.update(코드=code, 종목명=src.name(code), 시장=market, 시가총액=float(today.loc[code, "시가총액"]),
                     원종가=float(today.loc[code, "종가"]), 점수=rules.score(r))
            candidates.append(r)
    return date, candidates


def changes_since_last(out_dir, date, candidates):
    prev = sorted(p for p in out_dir.glob("*.json") if p.stem < date)
    if not prev:
        return "<p>이전 분석 결과 없음 (다음 실행부터 비교합니다)</p>"
    old = json.loads(prev[-1].read_text(encoding="utf-8"))
    new = {r["코드"]: (r["종목명"], r["등급"]) for r in candidates if r["등급"]}
    lines = [f"신규: {n} ({g})" for c, (n, g) in new.items() if c not in old]
    lines += [f"등급 변경: {n} {old[c][1]} → {g}" for c, (n, g) in new.items() if c in old and old[c][1] != g]
    lines += [f"제외: {n} (이전 {g})" for c, (n, g) in old.items() if c not in new]
    items = "".join(f"<li>{report.escape(x)}</li>" for x in lines) or "<li>변화 없음</li>"
    return f"<p>{prev[-1].stem} 대비</p><ul>{items}</ul>"


def run(src, date, out_dir):
    if date > default_date():  # 장중·미확정 데이터가 섞이거나 캐시에 남는 것을 막음
        print(f"{date} 데이터는 아직 확정 전입니다. {default_date()} 기준으로 분석합니다.")
        date = default_date()
    date, candidates = scan(src, date)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = report.build(date, market_summary(src, date), candidates,
                        changes_since_last(out_dir, date, candidates), dart_filings(date),
                        getattr(src, "has_flows", True), getattr(src, "note", ""))
    (out_dir / f"{date}.html").write_text(html, encoding="utf-8")
    report.excel(out_dir / f"{date}.xlsx", candidates)
    (out_dir / f"{date}.json").write_text(json.dumps(
        {r["코드"]: [r["종목명"], r["등급"]] for r in candidates if r["등급"]}, ensure_ascii=False), encoding="utf-8")
    prefix = "" if getattr(src, "has_flows", True) else "기술"
    counts = {prefix + g: sum(r["등급"] == prefix + g for r in candidates) for g in "ABCD"}
    print(f"완료: {out_dir / (date + '.html')}  등급별 {counts}")
    if not counts.get("A"):
        print("A등급 해당 종목 없음")
    return out_dir / f"{date}.html"


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--public"]
    public = "--public" in sys.argv
    if public:
        from data import load_env
        from public_data import PublicData
        load_env()
    result = run(PublicData() if public else KrxData(), args[0] if args else default_date(),
                 BASE / "reports" / ("public" if public else ""))
    if os.name == "nt":  # Windows에서는 결과를 브라우저로 바로 연다
        webbrowser.open(result.as_uri())
