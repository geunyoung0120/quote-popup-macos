# Quote Popup · 명언알림

컴퓨터를 쓰는 동안 가끔 화면 가운데에 명언과 현재 시각을 띄웁니다. 기본값은 화면 사용 시간 25분마다 7초입니다. 잠금 화면과 화면이 꺼진 시간은 제외합니다. 팝업을 클릭하면 바로 닫힙니다.

macOS, Windows, Linux에서 사용할 수 있습니다. [최신 릴리스](https://github.com/geunyoung0120/quote-popup-macos/releases/latest)에서 운영체제에 맞는 파일을 내려받으세요.

| 운영체제 | 내려받을 파일 | 필요 조건 |
| --- | --- | --- |
| macOS 13 이상 (Apple Silicon, Intel) | `QuotePopup-macOS.zip` | 없음 |
| Windows 10, 11 | `QuotePopup-Windows.zip` | Python 3.8 이상 (python.org 설치본) |
| Linux (X11 또는 XWayland 데스크톱) | `QuotePopup-Linux.tar.gz` | Python 3.8 이상과 tkinter |

설치 후 사용하는 `qp` 명령은 세 운영체제에서 같습니다. 아래 [터미널에서 명언 표시, 조회, 추가와 삭제](#터미널에서-명언-표시-조회-추가와-삭제)를 보세요.

## macOS

1. `QuotePopup-macOS.zip`을 내려받아 압축을 풉니다.
2. 터미널에서 압축을 푼 폴더로 이동합니다.
3. 아래 명령으로 먼저 팝업을 확인하고, 원하면 자동 알림을 설치합니다.

```sh
./preview.sh
./install.sh
```

릴리스 바이너리는 Apple 공증을 받지 않았으므로 macOS가 실행을 차단할 수 있습니다. 이 경우 GitHub에서 소스 코드를 내려받아 아래 방법으로 직접 빌드할 수 있습니다.

설치 명령은 사용자 홈 아래의 실행 파일 폴더에 `qp`를 연결합니다. 그 폴더가 현재 검색 경로에 없으면 기본 macOS 셸인 zsh의 시작 설정에 추가합니다. 같은 위치에 다른 `qp` 파일이 있으면 설치를 중단합니다.

명언 파일 위치: Finder에서 **이동 → 폴더로 이동**을 열고 `~/Library/Application Support/Quote Popup/`을 입력하세요.

제거:

```sh
./uninstall.sh
```

### 소스에서 실행

Xcode Command Line Tools가 필요합니다. 설치하려면 `xcode-select --install`을 실행하세요. 저장소를 내려받고 `./preview.sh` 또는 `./install.sh`를 실행하면 Swift 소스를 현재 Mac용으로 컴파일합니다.

## Windows

1. [python.org](https://www.python.org/downloads/windows/)에서 Python 3을 설치합니다. 설치 화면의 **tcl/tk and IDLE** 항목은 기본으로 선택되어 있으니 그대로 두세요. 이미 설치되어 있다면 이 단계는 건너뜁니다.
2. `QuotePopup-Windows.zip`을 내려받아 압축을 풉니다.
3. 압축을 푼 폴더에서 `preview.cmd`를 두 번 클릭하면 팝업을 미리 볼 수 있습니다.
4. `install.cmd`를 두 번 클릭하거나, 명령 프롬프트·PowerShell에서 실행해 자동 알림을 설치합니다.

```bat
preview.cmd
install.cmd
install.cmd 25 5
```

설치하면 다음이 바뀝니다. 관리자 권한은 필요하지 않습니다.

- 프로그램과 명언 목록: `%LOCALAPPDATA%\Quote Popup\`
- `qp` 명령: `%LOCALAPPDATA%\Quote Popup\bin\qp.cmd`. 이 폴더를 사용자 PATH에 추가하므로 **새 터미널**을 열면 `qp`를 쓸 수 있습니다. 같은 위치에 다른 `qp.cmd`가 있으면 설치를 중단합니다.
- 로그인할 때 자동 실행: 레지스트리 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`의 `Quote Popup` 값. 작업 관리자의 **시작 앱**에서 끌 수도 있습니다.

`.cmd` 파일을 두 번 클릭하거나 PowerShell에서 실행하면 결과를 읽을 수 있도록 끝에 아무 키나 누를 때까지 기다립니다.

설치할 때 사용한 Python 경로를 기억합니다. Python을 삭제하거나 다른 버전으로 바꿨다면 `install.cmd`를 다시 실행하세요.

명언 파일 위치: 탐색기 주소창에 `%LOCALAPPDATA%\Quote Popup`을 입력하세요. 메모장으로 편집할 때는 UTF-8로 저장하세요.

제거: 압축을 푼 폴더에서 `uninstall.cmd`를 실행합니다.

## Linux

먼저 Python 3과 tkinter를 설치합니다. 대부분의 배포판에는 Python이 이미 있으며 tkinter만 따로 설치하면 됩니다.

```sh
sudo apt install python3 python3-tk          # Debian, Ubuntu
sudo dnf install python3 python3-tkinter     # Fedora
sudo pacman -S python tk                     # Arch
```

그다음 압축을 풀고 미리 본 뒤 설치합니다. 관리자 권한은 필요하지 않습니다.

```sh
tar -xzf QuotePopup-Linux.tar.gz
cd QuotePopup-Linux
./preview.sh
./install.sh
```

설치하면 다음이 바뀝니다.

- 프로그램과 명언 목록: `~/.local/share/quote-popup/` (`XDG_DATA_HOME`을 따름)
- `qp` 명령: `~/.local/bin/qp`. 이 폴더가 PATH에 없으면 현재 셸(bash는 `~/.bashrc`, zsh는 `~/.zshrc`, 그 밖에는 `~/.profile`)의 시작 설정에 추가합니다. 같은 위치에 다른 `qp` 파일이 있으면 설치를 중단합니다.
- 로그인할 때 자동 실행: `~/.config/autostart/io.github.geunyoung0120.quote-popup.desktop` (GNOME, KDE, Xfce, Cinnamon, MATE 등 XDG 자동 시작을 지원하는 데스크톱)

제거: 압축을 푼 폴더에서 `./uninstall.sh`를 실행합니다.

## 간격과 표시 시간

설치 후 새 터미널을 열면 어느 폴더에서든 실행할 수 있습니다.

```sh
qp timing
qp timing 25 5
```

첫 명령은 현재 설정을 보여 줍니다. 두 번째 명령은 화면 사용 시간 25분마다 5초 동안 표시하도록 설정합니다. 새 설정은 실행 중인 알림에 적용되고, 이미 떠 있는 팝업에는 기존 표시 시간이 적용됩니다. 간격은 0 초과 1440분 이하, 표시 시간은 0 초과 3600초 이하이며 소수도 입력할 수 있습니다.

값을 생략하고 설치 명령을 다시 실행하면 기존 설정과 명언을 유지합니다. 처음부터 간격과 표시 시간을 지정하려면 설치할 때 두 값을 넘겨도 됩니다.

## 터미널에서 명언 표시, 조회, 추가와 삭제

```sh
qp now
qp list
qp add '시작하기 어렵다면, 첫 단계를 더 작게 나누자.'
qp add 'Well begun is half done.' '속담'
qp remove 2
qp help
```

Windows 명령 프롬프트에서는 작은따옴표 대신 큰따옴표를 쓰세요. 큰따옴표는 PowerShell에서도 동작합니다.

```bat
qp add "Well begun is half done." "속담"
```

`qp now`를 실행하면 자동 알림과 같은 팝업이 즉시 뜹니다. 화면 사용 시간으로 25분 뒤에 다음 알림이 뜨고, 이후에는 설정한 간격으로 돌아갑니다.

한국어와 영어를 모두 입력할 수 있습니다. 문구와 출처는 각각 한 줄이며 출처는 생략할 수 있습니다. 추가한 명언은 목록에 바로 나타나고 다음 알림부터 표시 후보에 포함됩니다.

`qp remove 번호`는 `qp list`에 나온 번호의 명언을 지우고, 지운 문구를 보여 줍니다. 지우면 뒤 명언의 번호가 하나씩 당겨지므로 여러 개를 지울 때는 매번 `qp list`로 번호를 다시 확인하세요. 실수로 지웠다면 보여 준 문구로 `qp add`를 다시 실행하면 됩니다.

## 명언 파일 직접 편집

운영체제별 위치(위 각 절 참고)의 `quotes.md`에서 `## 명언 목록` 아래에 `- 문구` 또는 `- 문구 — 출처` 형식으로 추가하세요. 저장한 내용은 다음 팝업부터 표시됩니다. 설치 전에는 압축을 푼 폴더의 `quotes.md`를 편집해서 미리 볼 수 있습니다.

제거해도 편집한 명언 목록과 시간 설정은 보관합니다.

## 지원 환경과 제약

Windows와 Linux 버전은 같은 Python 파일(`quote_popup.py`)로 동작하며, macOS 버전과 같은 명언 형식, 같은 `qp` 명령, 같은 기본값(25분, 7초), 같은 화면 사용 시간 계산(잠자기 직후의 큰 간격 무시, `qp now` 뒤 25분)을 씁니다. 팝업은 마우스 포인터가 있는 모니터 가운데에 뜨고, 명언·출처·현재 시각(24시간제, 매초 갱신)을 표시하며, 0.6초 동안 나타나고 사라집니다.

macOS와 다른 점:

- **글꼴**: 나눔손글씨 펜·붓 글꼴이 설치되어 있으면 macOS와 같은 글꼴을 쓰고, 없으면 Windows는 맑은 고딕, Linux는 Noto Sans CJK KR 등 시스템 글꼴을 씁니다. macOS의 세로로 길쭉한(가로 78%) 글자 효과는 없습니다.
- **배경**: macOS의 블러(흐림) 배경 대신 어두운 회색 카드를 90% 불투명도로 표시합니다. Linux에서는 컴포지터가 없는 데스크톱이면 불투명하게, 모서리는 둥글지 않게 표시됩니다.
- **Windows 화면 꺼짐**: 잠금 화면과 다른 사용자로 전환한 시간은 제외하지만, 잠그지 않은 채 모니터만 꺼진 시간은 화면 사용 시간에 포함됩니다.
- **Linux 화면 상태**: systemd-logind의 세션 잠금 상태(`loginctl`)와 X11 DPMS 상태(`xset`)로 판단합니다. 이를 제공하지 않는 환경에서는 잠금 시간도 사용 시간으로 셉니다.
- **Linux Wayland**: XWayland가 필요합니다. 순수 Wayland 세션(XWayland 없음)에서는 팝업을 띄울 수 없습니다. Wayland에서는 창 위치를 앱이 정할 수 없는 컴포지터가 있어 가운데가 아닌 곳에 뜰 수 있습니다.
- **전체 화면 앱**: 항상 위 창으로 표시하므로 일반 창과 테두리 없는 전체 화면 위에는 뜨지만, 독점 전체 화면 게임 위에는 뜨지 않을 수 있습니다.
- **자동 재시작**: macOS(launchd)와 달리 알림 프로그램이 비정상 종료되면 다음 로그인 또는 `install` 재실행 때 다시 시작합니다.
- **Microsoft Store판 Python**: 검증하지 않았습니다. python.org 설치본을 권장합니다.

## 개발, 테스트와 패키징

```sh
python3 -m unittest discover -s tests -v             # 모든 운영체제
QUOTE_POPUP_SWIFT=./QuotePopup python3 -m unittest discover -s tests -v   # macOS: Swift 구현과 결과 비교
python3 quote_popup.py preview 3                      # 팝업 미리 보기 (Windows, Linux, macOS)
python3 scripts/package.py --mac                      # dist/ 에 세 운영체제용 파일 생성
```

테스트는 명언 읽기·추가, 시간 설정, 무작위 선택, 상주 알림의 주기·`qp now`·종료, Linux 설치·제거(임시 HOME), 그리고 macOS에서는 같은 입력에 대한 Swift 구현과의 결과 일치를 확인합니다. `.github/workflows/cross-platform.yml`은 Windows, Linux, macOS에서 테스트를 실행하고, 패키지를 만들어 Windows와 Linux(Xvfb)에서 실제로 설치 → `qp` 명령 → 팝업 표시 → 제거까지 실행한 뒤 팝업 스크린숏을 남깁니다.

`QUOTE_POPUP_HOME` 환경 변수로 데이터 폴더를 바꿀 수 있어 실제 설치를 건드리지 않고 시험할 수 있습니다.
