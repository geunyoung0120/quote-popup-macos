#!/usr/bin/env python3
"""릴리스 파일을 dist/ 에 만든다.

    python3 scripts/package.py            # Windows zip, Linux tar.gz
    python3 scripts/package.py --mac      # + macOS zip (macOS 에서 Swift 로 universal 바이너리 빌드)

zipfile/tarfile 로 직접 묶어 실행 권한을 지정하고 macOS 의 ._ 메타데이터 파일이 섞이지 않게 한다.
"""
import argparse
import io
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

WINDOWS = [("windows/install.cmd", "install.cmd"), ("windows/uninstall.cmd", "uninstall.cmd"),
           ("windows/preview.cmd", "preview.cmd"), ("quote_popup.py", "quote_popup.py"),
           ("quotes.md", "quotes.md"), ("README.md", "README.md")]
LINUX = [("linux/install.sh", "install.sh"), ("linux/uninstall.sh", "uninstall.sh"),
         ("linux/preview.sh", "preview.sh"), ("quote_popup.py", "quote_popup.py"),
         ("quotes.md", "quotes.md"), ("README.md", "README.md")]
MAC = [("common.sh", "common.sh"), ("install.sh", "install.sh"), ("preview.sh", "preview.sh"),
       ("quote-popup", "quote-popup"), ("uninstall.sh", "uninstall.sh"), ("quotes.md", "quotes.md"),
       ("README.md", "README.md")]
EXECUTABLE = {"install.sh", "uninstall.sh", "preview.sh", "quote_popup.py", "quote-popup", "QuotePopup"}


def content(source: str, name: str) -> bytes:
    data = (ROOT / source).read_bytes()
    if name.endswith(".cmd"):  # cmd.exe 는 CRLF 줄바꿈을 기대한다
        data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        data.decode("ascii")  # 배치 파일은 코드 페이지 문제를 피하려고 ASCII 만 쓴다
    return data


def write_zip(path: Path, folder: str, files) -> None:
    stamp = time.localtime()[:6]
    with zipfile.ZipFile(str(path), "w", zipfile.ZIP_DEFLATED) as archive:
        directory = zipfile.ZipInfo(folder + "/", stamp)
        directory.external_attr = (0o40755 << 16) | 0x10
        archive.writestr(directory, b"")
        for name, data in files:
            info = zipfile.ZipInfo("{}/{}".format(folder, name), stamp)
            info.external_attr = (0o100755 if name in EXECUTABLE else 0o100644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3  # Unix: 압축을 풀 때 실행 권한을 유지
            archive.writestr(info, data)


def write_tar(path: Path, folder: str, files) -> None:
    now = int(time.time())
    with tarfile.open(str(path), "w:gz") as archive:
        directory = tarfile.TarInfo(folder)
        directory.type, directory.mode, directory.mtime = tarfile.DIRTYPE, 0o755, now
        archive.addfile(directory)
        for name, data in files:
            info = tarfile.TarInfo("{}/{}".format(folder, name))
            info.size, info.mtime = len(data), now
            info.mode = 0o755 if name in EXECUTABLE else 0o644
            archive.addfile(info, io.BytesIO(data))


def build_mac_binary(tmp: Path) -> bytes:
    slices = []
    for arch in ("arm64", "x86_64"):
        out = tmp / ("QuotePopup-" + arch)
        subprocess.run(["xcrun", "swiftc", "-O", "-target", arch + "-apple-macos13",
                        str(ROOT / "QuotePopup.swift"), "-o", str(out)], check=True)
        slices.append(str(out))
    universal = tmp / "QuotePopup"
    subprocess.run(["lipo", "-create"] + slices + ["-output", str(universal)], check=True)
    return universal.read_bytes()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(ROOT / "dist"))
    parser.add_argument("--mac", action="store_true", help="macOS zip 도 만든다 (macOS 와 Xcode 도구 필요)")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    built = []
    write_zip(out / "QuotePopup-Windows.zip", "QuotePopup-Windows", [(n, content(s, n)) for s, n in WINDOWS])
    built.append(out / "QuotePopup-Windows.zip")
    write_tar(out / "QuotePopup-Linux.tar.gz", "QuotePopup-Linux", [(n, content(s, n)) for s, n in LINUX])
    built.append(out / "QuotePopup-Linux.tar.gz")
    if args.mac:
        if sys.platform != "darwin":
            print("--mac 은 macOS 에서만 빌드할 수 있습니다.", file=sys.stderr)
            return 1
        with tempfile.TemporaryDirectory() as tmp:
            files = [(n, content(s, n)) for s, n in MAC] + [("QuotePopup", build_mac_binary(Path(tmp)))]
        write_zip(out / "QuotePopup-macOS.zip", "QuotePopup-macOS", files)
        built.append(out / "QuotePopup-macOS.zip")
    for path in built:
        print("{}  {} bytes".format(path, path.stat().st_size))
    return 0


if __name__ == "__main__":
    sys.exit(main())
