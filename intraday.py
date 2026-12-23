"""장중 점검: 양봉을 유지하며 돌파선 위에 있는 종목을 추린다.  python intraday.py"""
from datetime import datetime

import report, scanner
from data import BASE, KST, KrxData, dart_filings

OPEN_MIN, CLOSE_MIN = 9 * 60, 15 * 60 + 30


def elapsed_fraction(now):
    minutes = now.hour * 60 + now.minute
    return min(max((minutes - OPEN_MIN) / (CLOSE_MIN - OPEN_MIN), 0), 1)


def picks(candidates, limit=10):
    ok = [r for r in candidates if r["등급"] and r["상승캔들"] and r["돌파가"] and r["종가"] >= r["돌파가"]]
    return sorted(ok, key=lambda r: -r["점수"])[:limit]


def markdown(now, chosen):
    lines = [f"**{now:%Y-%m-%d %H:%M} 장중 점검** (시세는 조회 시점 값, 수급은 전 거래일 확정치)", ""]
    if not chosen:
        return "\n".join(lines + ["조건 충족 종목 없음 (양봉 유지 + 돌파선 위)"])
    lines += ["| 종목 | 코드 | 등급 | 현재가 | 등락률 | 시가 | 돌파선 | 거래대금(환산) | 전일 외국인 | 전일 기관 |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for r in chosen:
        lines.append(f"| {r['종목명']} | {r['코드']} | {r['등급']} | {r['종가']:,.0f} | {r['등락률']:+.2f}% | "
                     f"{r['시가']:,.0f} | {r['돌파가']:,.0f} | {r['거래대금비']:.1f}배 | "
                     f"{report.eok(r['외국인'])} | {report.eok(r['기관'])} |")
    return "\n".join(lines + ["", "조건 검색 결과이며 투자 권유가 아닙니다."])


def run(src, now, out_dir):
    today = now.strftime("%Y%m%d")
    out_dir.mkdir(parents=True, exist_ok=True)
    fraction = elapsed_fraction(now)
    if not fraction or src.trading_days(today, 1) != [today]:
        text = f"{today}: 장 시작 전이거나 휴장일이라 점검하지 않았습니다."
    else:
        date, candidates = scanner.scan(src, today, elapsed=fraction)
        text = markdown(now, picks(candidates))
        html = report.build(date, [], candidates, "<p>장중 점검</p>", dart_filings(date),
                            note=f"{now:%H:%M} 장중 값입니다. 종가가 아니며 수급은 전 거래일까지입니다.")
        (out_dir / f"{today}_{now:%H%M}.html").write_text(html, encoding="utf-8")
    (out_dir / "summary.md").write_text(text, encoding="utf-8")
    return text


if __name__ == "__main__":
    print(run(KrxData(), datetime.now(KST), BASE / "reports" / "intraday"))
