# Quote Popup · 명언알림

Mac을 쓰는 동안 가끔 화면 가운데에 명언과 현재 시각을 띄웁니다. 기본값은 화면 사용 시간 40분마다 7초입니다. 잠금 화면과 화면이 꺼진 시간은 제외합니다. 팝업을 클릭하면 바로 닫힙니다.

## 시작하기

macOS 13 이상에서 사용할 수 있습니다. Apple Silicon과 Intel Mac을 지원합니다.

1. [최신 릴리스](https://github.com/geunyoung0120/quote-popup-macos/releases/latest)에서 `QuotePopup-macOS.zip`을 내려받아 압축을 풉니다.
2. 터미널에서 압축을 푼 폴더로 이동합니다.
3. 아래 명령으로 먼저 팝업을 확인하고, 원하면 자동 알림을 설치합니다.

```sh
./preview.sh
./install.sh
```

릴리스 바이너리는 Apple 공증을 받지 않았으므로 macOS가 실행을 차단할 수 있습니다. 이 경우 GitHub에서 소스 코드를 내려받아 아래 방법으로 직접 빌드할 수 있습니다.

## 간격과 표시 시간

```sh
./install.sh 25 5
```

화면 사용 시간 25분마다 5초 동안 표시합니다. 설치 명령을 다시 실행하면 설정만 갱신되고 기존 명언 목록은 보관됩니다.

## 터미널에서 명언 조회와 추가

설치한 뒤 압축을 푼 폴더나 소스 폴더에서 실행하세요.

```sh
./quote-popup list
./quote-popup add '시작하기 어렵다면, 첫 단계를 더 작게 나누자.'
./quote-popup add 'Well begun is half done.' '속담'
./quote-popup help
```

한국어와 영어를 모두 입력할 수 있습니다. 문구와 출처는 각각 한 줄이며 출처는 생략할 수 있습니다. 추가한 명언은 목록에 바로 나타나고 다음 알림부터 표시 후보에 포함됩니다.

## 명언 파일 직접 편집

첫 설치 후 Finder에서 **이동 → 폴더로 이동**을 열고 `~/Library/Application Support/Quote Popup/`을 입력하세요. 그 안의 `quotes.md`에서 `## 명언 목록` 아래에 `- 문구` 또는 `- 문구 — 출처` 형식으로 추가하세요. 저장한 내용은 다음 팝업부터 표시됩니다. 설치 전에는 압축을 푼 폴더의 `quotes.md`를 편집해서 미리 볼 수 있습니다.

## 제거

```sh
./uninstall.sh
```

자동 실행과 실행 파일을 제거합니다. 편집한 명언 목록은 보관합니다.

## 소스에서 실행

Xcode Command Line Tools가 필요합니다. 설치하려면 `xcode-select --install`을 실행하세요. 저장소를 내려받고 `./preview.sh` 또는 `./install.sh`를 실행하면 Swift 소스를 현재 Mac용으로 컴파일합니다.
