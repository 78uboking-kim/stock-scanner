"""KRX 로그인 없이 쓰는 공개 캐시(GitHub FinanceData/fdr_krx_data_cache). 시세만 있고 투자자 수급은 없음."""
import io, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pandas as pd
import requests

from data import CACHE, KST

URL = "https://raw.githubusercontent.com/FinanceData/fdr_krx_data_cache/master/data/listing/krx/{}.csv"
COLS = {"Open": "시가", "High": "고가", "Low": "저가", "Close": "종가", "Volume": "거래량",
        "Amount": "거래대금", "ChagesRatio": "등락률", "ChangesRatio": "등락률", "Marcap": "시가총액"}


# 2026년 평일 휴장일. 이 외의 빈 날짜는 '데이터 누락'으로 보고 종가 보정을 하지 않는다.
HOLIDAYS = {"20260501", "20260505", "20260525", "20260603", "20260717", "20260817",
            "20260924", "20260925", "20261005", "20261009"}


def restore_closes(days):
    """캐시의 일부 날짜는 마감 전 값이다. 다음 거래일의 (종가 - 전일대비) = 확정 종가로 바로잡는다.
    분석일(마지막 날)은 다음 날 파일이 없어 보정할 수 없다. 반환: (보정한 비율, 보정 못 한 날짜)"""
    dates, fixed, total, skipped = list(days), 0, 0, []
    for d, nxt in zip(dates, dates[1:]):
        between = pd.bdate_range(d, nxt).strftime("%Y%m%d")[1:-1]
        if any(x not in HOLIDAYS for x in between):
            skipped.append(d)
            continue
        cur, after = days[d], days[nxt]
        codes = cur.index.intersection(after.index)
        true = after.loc[codes, "종가"] - after.loc[codes, "Changes"]
        codes = codes[(true > 0) & (cur.loc[codes, "거래량"] > 0)]
        true = true.loc[codes]
        fixed += int((cur.loc[codes, "종가"] != true).sum())
        total += len(codes)
        cur.loc[codes, "종가"] = true
    for df in days.values():
        base = df["base"]
        ok = base > 0
        df.loc[ok, "등락률"] = (df.loc[ok, "종가"] / base[ok] - 1) * 100
        traded = df["거래량"] > 0
        df.loc[traded, "고가"] = df.loc[traded, ["고가", "종가"]].max(axis=1)
        df.loc[traded, "저가"] = df.loc[traded, ["저가", "종가"]].min(axis=1)
    return fixed / max(total, 1), skipped


class PublicData:
    has_flows = False

    def __init__(self):
        self.days, self.names = {}, {}

    def _fetch(self, date):
        path = CACHE / f"public_{date}.csv"
        if path.exists():
            text = path.read_text(encoding="utf-8-sig")
        else:
            r = requests.get(URL.format(f"{date[:4]}-{date[4:6]}-{date[6:]}"), timeout=60)
            if r.status_code == 404:  # 휴장일이거나 캐시에 없는 날
                return None
            r.raise_for_status()
            text = r.content.decode("utf-8-sig")
            path.write_text(text, encoding="utf-8")
        df = pd.read_csv(io.StringIO(text), dtype={"Code": str}).rename(columns=COLS).set_index("Code")
        nums = ["시가", "고가", "저가", "종가", "거래량", "거래대금", "등락률", "시가총액", "Changes"]
        df[nums] = df[nums].apply(pd.to_numeric, errors="coerce")
        df = df.dropna(subset=nums)
        if df.empty:  # 값이 전부 '-' 인 파일
            return None
        df["base"] = df["종가"] - df["Changes"]  # 그날의 기준가(전일 확정 종가)
        df["등락률"] = df["등락률"].astype(float)
        return df

    def trading_days(self, end, n):
        CACHE.mkdir(exist_ok=True)
        self.days = {}
        # 분석일 종가를 확정하려면 다음 거래일 파일이 필요하므로 며칠 뒤까지 받는다
        last = min(datetime.strptime(end, "%Y%m%d") + timedelta(days=10), datetime.now(KST).replace(tzinfo=None))
        dates = [(last - timedelta(days=i)).strftime("%Y%m%d") for i in range(int(n * 1.7) + 10)]
        dates = [d for d in reversed(dates) if datetime.strptime(d, "%Y%m%d").weekday() < 5]
        with ThreadPoolExecutor(8) as pool:
            found = dict(zip(dates, pool.map(self._fetch, dates)))
        prev = None
        for d, df in found.items():
            if df is None:
                continue
            key = df[["종가", "거래량"]]
            if prev is not None and key.equals(prev):  # 휴장일에 전일이 복제된 파일
                continue
            prev = key
            self.days[d] = df
        ratio, skipped = restore_closes(self.days)
        # 다음 거래일 파일로 확정하지 못한 마지막 날은 분석에서 뺀다
        confirmed = list(self.days)[:-1]
        keep = [d for d in confirmed if d <= end and d not in skipped][-n:]
        if not keep:
            raise RuntimeError("공개 캐시에 확정 가능한 데이터가 없습니다.")
        missing = [d for d in pd.bdate_range(keep[0], keep[-1]).strftime("%Y%m%d")
                   if d not in keep and d not in HOLIDAYS]
        self.days = {d: self.days[d] for d in keep}
        self.note = (f"공개 캐시 사용. 기준일 {keep[-1]}. 마감 전 값으로 저장된 종가는 다음 날 기준가로 보정. "
                     f"빠진 거래일: {', '.join(missing) or '없음'}.")
        print(self.note)
        return keep

    def day_prices(self, date, market):
        df = self.days[date]
        df = df[df["MarketId"] == {"KOSPI": "STK", "KOSDAQ": "KSQ"}[market]]
        self.names.update(df["Name"].to_dict())
        return df[["시가", "고가", "저가", "종가", "거래량", "거래대금", "등락률", "시가총액"]]

    def name(self, ticker):
        return self.names[ticker]
