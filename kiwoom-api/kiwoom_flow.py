"""키움 REST API 시세·수급 조회 (PC 실행용, 주문 기능 없음).

사용법:
  1. 이 폴더에 .env 파일을 만들고 아래 두 줄을 입력하세요 (키를 채팅/GitHub에 올리지 마세요).
       KIWOOM_APPKEY=모의투자 앱키
       KIWOOM_SECRETKEY=모의투자 시크릿키
       KIWOOM_MOCK=1            (실전 키를 쓰려면 0, 실전은 IP 등록 필요)
  2. python kiwoom_flow.py 001230 005930
     종목별 기본정보(ka10001)와 종목별투자자기관별(ka10059),
     장중투자자별매매(ka10063) 원본 응답을 kiwoom_result.json에 저장합니다.
  3. kiwoom_result.json을 Muse 채팅에 올려주세요.

계좌 잔고·보유종목·주문 조회는 하지 않습니다.
"""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).parent


def load_env():
    env = BASE / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                if v.strip():
                    os.environ.setdefault(k.strip(), v.strip())


def post(host, path, api_id, body, token=None):
    headers = {"Content-Type": "application/json;charset=UTF-8", "api-id": api_id}
    if token:
        headers["authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        f"https://{host}{path}",
        data=json.dumps(body).encode(),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())


def main():
    load_env()
    appkey = os.getenv("KIWOOM_APPKEY")
    secretkey = os.getenv("KIWOOM_SECRETKEY")
    if not (appkey and secretkey):
        raise SystemExit(".env 파일에 KIWOOM_APPKEY, KIWOOM_SECRETKEY를 입력하세요.")
    mock = os.getenv("KIWOOM_MOCK", "1") != "0"
    host = "mockapi.kiwoom.com" if mock else "api.kiwoom.com"
    codes = sys.argv[1:] or ["001230"]

    tok = post(host, "/oauth2/token", "au10001", {
        "grant_type": "client_credentials",
        "appkey": appkey,
        "secretkey": secretkey,
    })
    token = tok.get("token")
    if not token:
        raise SystemExit(f"토큰 발급 실패: {tok.get('return_msg', tok)}")
    print(f"토큰 발급 성공 ({'모의투자' if mock else '실전'}, 만료 {tok.get('expires_dt', '?')})")

    today = datetime.now().strftime("%Y%m%d")
    result = {"조회시각": datetime.now().isoformat(timespec="seconds"),
              "서버": "모의투자" if mock else "실전", "종목": {}}
    for code in codes:
        entry = {}
        calls = [
            ("기본정보_ka10001", "/api/dostk/stkinfo", "ka10001", {"stk_cd": code}),
            ("종목별투자자기관별_ka10059", "/api/dostk/frgnistt", "ka10059",
             {"dt": today, "stk_cd": code, "amt_qty_tp": "2", "trde_tp": "0", "unit_tp": "1"}),
            ("장중투자자별매매_ka10063", "/api/dostk/frgnistt", "ka10063",
             {"mrkt_tp": "000", "amt_qty_tp": "2", "invsr": "6", "frgn_all": "0",
              "smtm_netprps_tp": "0", "stk_cd": code}),
        ]
        for name, path, api_id, body in calls:
            try:
                entry[name] = post(host, path, api_id, body, token)
                msg = entry[name].get("return_msg", "")
                print(code, name, "OK", msg)
            except Exception as e:
                entry[name] = {"error": f"{type(e).__name__}: {e}"}
                print(code, name, "실패", e)
            time.sleep(0.3)
        result["종목"][code] = entry

    out = BASE / "kiwoom_result.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n저장 완료: {out}  (이 파일을 Muse 채팅에 올려주세요)")


if __name__ == "__main__":
    main()
