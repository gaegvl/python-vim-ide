"""Скачать wheels под Python 3.11 в Kafka/vendor/wheels.

Нужен интернет. На рабочей машине этот скрипт не запускают.
  python fetch_wheels.py
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEST = ROOT / "vendor" / "wheels"
REQ = ROOT / "requirements.txt"

TARGETS = [
    # Windows x64 — типичная рабочая среда с путями C:\...
    ["--python-version", "3.11", "--implementation", "cp", "--platform", "win_amd64"],
    # Linux x86_64 / Astra
    ["--python-version", "3.11", "--implementation", "cp", "--platform", "manylinux2014_x86_64"],
]


def run(cmd: list[str]) -> int:
    print("+", " ".join(cmd))
    return subprocess.call(cmd)


def download(extra: list[str]) -> None:
    cmd = [
        sys.executable,
        "-m",
        "pip",
        "download",
        "-d",
        str(DEST),
        "-r",
        str(REQ),
        "--only-binary=:all:",
    ] + extra
    rc = run(cmd)
    if rc != 0:
        # старый pip может не знать --no-compile; повторим без optional extras
        print("повтор без optional-библиотек сжатия...")
        cmd = [
            sys.executable,
            "-m",
            "pip",
            "download",
            "-d",
            str(DEST),
            "kafka-python==2.2.21",
            "fastavro==1.12.2",
            "cryptography",
            "oracledb",
            "cffi",
            "pycparser",
            "openpyxl==3.1.5",
            "et-xmlfile",
            "--only-binary=:all:",
        ] + extra
        rc = run(cmd)
        if rc != 0:
            raise SystemExit("pip download failed: {0}".format(" ".join(cmd)))


def main() -> int:
    DEST.mkdir(parents=True, exist_ok=True)
    # универсальные py3-none-any
    download(["--python-version", "3.11"])
    for extra in TARGETS:
        download(extra)
    wheels = sorted(DEST.glob("*.whl"))
    print("wheels: {0}".format(len(wheels)))
    for w in wheels:
        print("  {0}".format(w.name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
