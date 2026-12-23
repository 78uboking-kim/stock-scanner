@echo off
cd /d "%~dp0"
if not exist scanner.py goto nozip
set PY=py
%PY% --version >nul 2>&1
if not errorlevel 1 goto install
set PY=python
%PY% --version >nul 2>&1
if errorlevel 1 goto nopython
:install
echo 필요한 구성요소를 설치합니다. 처음에는 몇 분 걸립니다.
%PY% -m pip install -q -r requirements.txt
if errorlevel 1 goto pipfail
if exist .env goto run
copy .env.example .env >nul
echo 메모장이 열리면 KRX_ID= 와 KRX_PW= 뒤에 입력하고 저장한 뒤 닫으세요.
notepad .env
:run
%PY% scanner.py 
if errorlevel 1 goto fail
goto end
:nozip
echo [오류] 압축 파일 안에서 실행했습니다. 압축을 "모두 풀기" 한 폴더에서 다시 실행하세요.
goto end
:nopython
echo [오류] Python이 없습니다. https://www.python.org/downloads 에서 설치하세요.
echo 설치 첫 화면에서 "Add python.exe to PATH" 를 체크해야 합니다.
goto end
:pipfail
echo [오류] 설치에 실패했습니다. 이 창의 내용을 사진으로 찍어 보내 주세요.
goto end
:fail
echo [오류] 실행에 실패했습니다. 이 창의 내용을 사진으로 찍어 보내 주세요.
:end
pause
