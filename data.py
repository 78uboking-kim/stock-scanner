"""KRX(pykrx)·DART에서 데이터를 가져온다. 지난 거래일 데이터는 cache/에 저장해 재사용."""
import io, os, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests

BASE = Path(__file__).parent
CACHE = BASE / "cache"
KST = timezone(timedelta(hours=9))
MARKETS = ("KOSPI", "KOSDAQ")


def load_env():
    env = BASE / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                if v.strip():
                    os.environ.setdefault(k.strip(), v.strip())


class KrxData:
    def __init__(self):
        load_env()
        if not (os.getenv("KRX_ID") and os.getenv("KRX_PW")):
            raise SystemExit(".env 파일에 KRX_ID, KRX_PW를 입력하세요 (data.krx.co.kr 무료 회원).")
        from pykrx import stock  # 로그인 정보를 읽은 뒤에 import 해야 함
        self.stock = stock
        CACHE.mkdir(exist_ok=True)

    def _cached(self, name, fetch):
        path = CACHE / f"{name}.pkl"
        now = datetime.now(KST)
        live = name.endswith(now.strftime("%Y%m%d")) and now.hour < 18  # 장중 값은 저장하지 않음
        if path.exists() and not live:
            return pd.read_pickle(path)
        df = fetch()
        time.sleep(0.7)  # KRX 서버에 부담을 주지 않도록 간격을 둔다
        if df is None or df.empty:  # pykrx는 실패해도 빈 표를 돌려준다. 빈 표는 저장하지 않음
            raise RuntimeError(f"KRX에서 데이터를 받지 못했습니다: {name} (로그인 정보·휴장일 확인)")
        if not live:
            df.to_pickle(path)
        return df

    def index_ohlcv(self, code, end):
        start = (datetime.strptime(end, "%Y%m%d") - timedelta(days=300)).strftime("%Y%m%d")
        return self._cached(f"index_{code}_{end}", lambda: self.stock.get_index_ohlcv_by_date(
            start, end, code, name_display=False))

    def trading_days(self, end, n):
        days = [d.strftime("%Y%m%d") for d in self.index_ohlcv("1001", end).index]
        return days[-n:]

    def day_prices(self, date, market):
        return self._cached(f"ohlcv_{market}_{date}",
                            lambda: self.stock.get_market_ohlcv_by_ticker(date, market=market))

    def net_buy(self, date, market, investor):
        """종목별 순매수 거래대금(원)"""
        df = self._cached(f"net_{market}_{investor}_{date}",
                          lambda: self.stock.get_market_net_purchases_of_equities(date, date, market, investor))
        return df["순매수거래대금"]

    def market_flow(self, date, market):
        df = self._cached(f"flow_{market}_{date}",
                          lambda: self.stock.get_market_trading_value_by_investor(date, date, market))
        return df["순매수"]

    def name(self, ticker):
        return self.stock.get_market_ticker_name(ticker)


def dart_filings(date, lookback=7):
    """DART_API_KEY가 있으면 최근 공시를 {종목코드: [(접수일, 제목, 링크)]}로 반환. 없으면 None."""
    key = os.getenv("DART_API_KEY")
    if not key:
        return None
    start = (datetime.strptime(date, "%Y%m%d") - timedelta(days=lookback)).strftime("%Y%m%d")
    out, page = {}, 1
    try:
        while True:
            r = requests.get("https://opendart.fss.or.kr/api/list.json", timeout=20, params={
                "crtfc_key": key, "bgn_de": start, "end_de": date, "page_no": page, "page_count": 100})
            j = r.json()
            if j.get("status") == "013":  # 조회 결과 없음
                return out
            if j.get("status") != "000":
                print(f"DART 오류: {j.get('message')}")
                return None
            for it in j["list"]:
                if it.get("stock_code", "").strip():
                    out.setdefault(it["stock_code"], []).append((
                        it["rcept_dt"], it["report_nm"].strip(),
                        f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={it['rcept_no']}"))
            if page >= int(j.get("total_page", 1)):
                return out
            page += 1
            time.sleep(0.1)
    except Exception as e:  # 공시 실패가 전체 분석을 막지 않게 함 (키가 노출되지 않도록 종류만 출력)
        print(f"DART 조회 실패: {type(e).__name__}")
        return None
