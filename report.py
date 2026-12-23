"""HTML 보고서와 엑셀 파일 생성."""
import json
from html import escape
from pathlib import Path

import pandas as pd

SOURCE = "https://data.krx.co.kr"
CHART_JS = (Path(__file__).parent / "chart.js").read_text(encoding="utf-8")


def won(x):
    return "미확인" if x is None or x != x else f"{x:,.0f}"


def eok(x):
    return "미확인" if x is None or x != x else f"{x / 1e8:+,.1f}억"


def table(headers, rows):
    if not rows:
        return "<p class=none>해당 종목 없음</p>"
    head = "".join(f"<th>{h}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f"<div class=wrap><table><tr>{head}</tr>{body}</table></div>"


def link(r):
    return f"<a href='#s{r['코드']}'>{escape(r['종목명'])}</a> <small>{r['코드']}</small>"


def summary(rows):
    return table(["등급", "종목", "종가(원)", "등락률", "캔들", "골든크로스", "돌파", "외국인", "기관", "점수"], [[
        r["등급"] or "-", link(r), won(r["원종가"]), f"{r['등락률']:+.2f}%", r["캔들"], r["골든크로스"] or "-",
        "60일" if r["돌파60"] else "20일" if r["돌파20"] else "-",
        eok(r["외국인"]), eok(r["기관"]), r["점수"]] for r in rows])


def daily_flows(r):
    """일별 외국인·기관·개인 순매수 표 (최신일이 위)."""
    days = r.get("수급일별")
    if not days:
        return ("<p class=none><b>일별 수급: 미확인.</b> 공개 데이터에는 투자자별 수급이 없습니다. "
                "KRX 로그인 실행(run_windows.bat)을 하면 최근 20거래일 표가 여기에 나옵니다.</p>")
    closes = [(str(row[0]), row[4]) for row in r["차트"]]
    prices = {d: (c, (c / closes[n - 1][1] - 1) * 100 if n else None) for n, (d, c) in enumerate(closes)}

    def cell(v):
        return f"<td class={'up' if v > 0 else 'down' if v < 0 else 'flat'}>{eok(v)}</td>"

    body = ""
    for d, f, i, p in reversed(days):
        close, pct = prices.get(d, (None, None))
        chg = "-" if pct is None else f"{pct:+.2f}%"
        body += f"<tr><td>{d[4:6]}/{d[6:]}</td><td>{won(close)}</td><td>{chg}</td>{cell(f)}{cell(i)}{cell(p)}</tr>"
    total = "".join(cell(sum(row[k] for row in days)) for k in (1, 2, 3))
    return ("<div class=wrap><table><tr><th>날짜</th><th>종가</th><th>등락률</th><th>외국인</th><th>기관</th><th>개인</th></tr>"
            f"{body}<tr><th colspan=3>{len(days)}일 합계</th>{total}</tr></table></div>")


def detail(r, filings):
    px = won  # 수정주가는 분석일 가격 단위에 맞춰져 있음
    tech = [
        ("시가 / 고가 / 저가 / 종가", " / ".join(px(r[x]) for x in ("시가", "고가", "저가", "종가"))),
        ("등락률", f"{r['등락률']:+.2f}%"),
        ("거래량 (20일 평균 대비)", f"{won(r['거래량'])}주 ({r['거래량비']:.1f}배)"),
        ("거래대금 (20일 평균 대비)", f"{r['거래대금'] / 1e8:,.0f}억 ({r['거래대금비']:.1f}배)"),
        ("시가총액", f"{r['시가총액'] / 1e8:,.0f}억"),
        ("5 / 20 / 60 / 120일선", " / ".join(px(r[x]) for x in ("MA5", "MA20", "MA60", "MA120"))),
        ("배열 · 골든크로스", f"{r['배열']} · {r['골든크로스'] or '없음'}"),
        ("20일 / 60일 고점", f"{px(r['20일고점'])} / {px(r['60일고점'])}"),
        ("돌파 가격 · 종가 안착", f"{px(r['돌파가'])} · 안착" if r["돌파가"] else "미돌파"),
        ("캔들", r["캔들"] + (" · 갭상승" if r["갭상승"] else "")),
    ]
    flow = [
        ("외국인 당일 / 3일 / 5일", f"{eok(r['외국인'])} / {eok(r['외인3일'])} / {eok(r['외인5일'])} (연속 {'미확인' if r['외국인연속'] is None else r['외국인연속']}일)"),
        ("기관 당일 / 3일 / 5일", f"{eok(r['기관'])} / {eok(r['기관3일'])} / {eok(r['기관5일'])} (연속 {'미확인' if r['기관연속'] is None else r['기관연속']}일)"),
        ("개인 당일", eok(r["개인"])),
        ("거래대금 대비 외국인+기관", "미확인" if r['수급비중'] is None else f"{r['수급비중']:+.1f}%"),
        ("동반 순매수 · 개인매도 흡수", "미확인" if r['외국인'] is None else f"{'예' if r['동반매수'] else '아니오'} · {'예' if r['개인매도흡수'] else '아니오'}"),
    ]
    watch = [
        ("지지선", px(r["지지선"])),
        ("저항선", px(r["저항선"]) if r["저항선"] else "최근 120일 내 상단 매물 없음"),
        ("관찰 가격", f"당일 종가 {px(r['종가'])} · 당일 저가 {px(r['저가'])}"
                   + (f" · 돌파가 {px(r['돌파가'])} 위 유지 여부" if r["돌파가"] else f" · 20일 고점 {px(r['20일고점'])} 돌파 여부")),
    ]
    if filings is None:
        news = "<p>공시: <b>미확인</b> (DART_API_KEY 미설정 또는 조회 실패)</p>"
    else:
        items = filings.get(r["코드"], [])
        news = ("<ul>" + "".join(f"<li>{d} <a href='{u}'>{escape(t)}</a></li>" for d, t, u in items) + "</ul>"
                if items else "<p>최근 7일 DART 공시 없음</p>")
    dl = lambda rows: "<table class=kv>" + "".join(f"<tr><th>{a}</th><td>{b}</td></tr>" for a, b in rows) + "</table>"
    data = json.dumps({"rows": r["차트"], "level": r["돌파가"]}, separators=(",", ":"))
    chart = f"<div class=chart><script type=application/json>{data}</script></div>"
    return (f"<details id='s{r['코드']}'><summary><b>{escape(r['종목명'])}</b> {r['코드']} · {r['시장']} · "
            f"{r['등급'] or '급등'}</summary><h4>일봉 차트 (수정주가)</h4>{chart}<h4>일별 수급 (순매수 금액)</h4>{daily_flows(r)}<h4>기술적 분석</h4>{dl(tech)}<h4>수급 (확정 일별 데이터)</h4>{dl(flow)}"
            f"<h4>다음 거래일</h4>{dl(watch)}<h4>최근 공시 (접수일)</h4>{news}"
            "<p><small>실적 추이·신규 고객사·증설·정책 뉴스·상승 촉매: <b>미확인</b> (직접 확인 필요)</small></p></details>")


def build(date, market_rows, candidates, changes, filings, has_flows=True, note=""):
    d = f"{date[:4]}-{date[4:6]}-{date[6:]}"
    by = lambda g: sorted((r for r in candidates if r["등급"] == g), key=lambda r: -r["점수"])
    ranked = sorted(candidates, key=lambda r: -r["점수"])
    graded = [r for r in ranked if r["등급"]]
    surge = sorted((r for r in candidates if r["등락률"] >= 15), key=lambda r: -r["등락률"])
    a = summary(by("A")) if by("A") else "<p class=none><b>A등급 해당 종목 없음</b></p>"
    tops = [
        ("오늘 가장 강한 종목 TOP 5", sorted(graded, key=lambda r: -r["등락률"])[:5]),
        ("다음 거래일 핵심 감시 TOP 10", graded[:10]),
        ("상승 추세 전환 가능성 (골든크로스+돌파)", [r for r in ranked if r["골든크로스"] and (r["돌파20"] or r["돌파60"])][:5]),
        ("수급이 가장 좋은 종목", sorted((r for r in graded if r["수급"]), key=lambda r: (-r["동반매수"], -r["수급비중"]))[:5]),
        ("매물대 돌파가 가장 확실한 종목", sorted((r for r in graded if r["돌파60"]), key=lambda r: -(r["종가"] / r["60일고점"]))[:5]),
    ]
    source = SOURCE if has_flows else "https://github.com/FinanceData/fdr_krx_data_cache"
    source_name = "한국거래소 정보데이터시스템" if has_flows else "FinanceData 공개 캐시 (KRX 시세)"
    if not has_flows:
        tops = [t for t in tops if not t[0].startswith("수급")]
    css = """body{font-family:system-ui,'Malgun Gothic',sans-serif;max-width:1100px;margin:auto;padding:16px;line-height:1.5}
table{border-collapse:collapse;font-size:14px}th,td{border:1px solid #ccc;padding:4px 8px;text-align:right;white-space:nowrap}
.kv th{text-align:left}.kv td{white-space:normal}.wrap{overflow-x:auto}details{border:1px solid #ddd;padding:8px;margin:6px 0}
.none{color:#666}.chart .info{font-size:13px;white-space:pre-wrap}.chart svg{touch-action:pan-y;display:block}.chart button{margin-right:4px;padding:3px 12px}.chart button.on{background:#333;color:#fff}td.up{color:#d62c2c}td.down{color:#1f63c4}h2{border-bottom:2px solid #333}"""
    parts = [
        f"<!doctype html><meta charset=utf-8><title>장마감 돌파주 {d}</title><style>{css}</style>",
        f"<h1>장마감 돌파주·수급 분석 {d}</h1><p>일별 시세 · 출처 <a href='{source}'>{source_name}</a>"
        " · 시가총액 500억 원 이상 · 투자 권유가 아닌 조건 검색 결과입니다.</p>",
        f"<p><b>데이터 주의:</b> {escape(note)} 고가·저가·거래량은 마감 전 값일 수 있습니다.</p>" if note else "",
        "<h2>1·2. 시장 상황과 전체 수급</h2>",
        table(["시장", "지수", "등락률", "외국인", "기관", "개인"], market_rows) if has_flows else "<p>지수·전체 수급: <b>미확인</b></p>",
        "<h2>3. 15% 이상 상승 종목</h2>", summary(surge),
        "<h2>4. 15% 미만 갭상승 예외 종목 (D등급)</h2>", summary(by("D")),
        "<h2>5. A등급 완전 충족</h2>", a,
        "<h2>6. B·C등급 관찰 종목</h2><h3>B등급</h3>", summary(by("B")), "<h3>C등급</h3>", summary(by("C")),
        "" if has_flows else "<h2>기술적 조건만 충족 (수급 미확인, 정식 등급 아님)</h2>" + "".join(
            f"<h3>{n}</h3>{summary(by(g))}" for g, n in (("기술A", "A 후보: 골든크로스+강한 양봉+돌파"),
                ("기술D", "D 후보: 갭상승+캔들+돌파"), ("기술B", "B 후보: 양봉+거래 증가+돌파"),
                ("기술C", "C 후보: 급등 또는 돌파 임박"))),
        "<h2>전일 대비 변화</h2>", changes,
        "<h2>요약</h2>", "".join(f"<h3>{t}</h3>{summary(x)}" for t, x in tops),
        "<h2>종목별 상세 (종목명을 누르면 차트가 열립니다)</h2>",
        "".join(detail(r, filings) for r in ranked),
        f"<script>{CHART_JS}</script>",
    ]
    return "".join(parts)


def excel(path, candidates):
    cols = ["등급", "점수", "코드", "종목명", "시장", "원종가", "등락률", "거래량", "거래대금", "시가총액",
            "캔들", "갭상승", "골든크로스", "배열", "돌파20", "돌파60", "거래량비", "거래대금비",
            "외국인", "기관", "개인", "외국인연속", "기관연속", "외인5일", "기관5일", "수급비중"]
    df = pd.DataFrame(candidates, columns=cols).rename(columns={"원종가": "종가"})
    df.sort_values(["점수"], ascending=False).to_excel(path, index=False, freeze_panes=(1, 4))
