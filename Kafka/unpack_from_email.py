"""Разворот Kafka-пакета из почты в рабочие скрипты и библиотеки.

Запуск:
  python unpack_from_email.py kafka-mail.bin
  python unpack_from_email.py kafka-mail.txt
  python unpack_from_email.py kafka-mail-part000.txt kafka-mail-part001.txt
  python unpack_from_email.txt kafka-mail-part*.bin --dest C:\\work

Первая строка этого файла — docstring, без #!, чтобы почта не блокировала .txt.
Скрипт использует только стандартную библиотеку Python.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import re
import sys
import tarfile
from pathlib import Path


SKIP_NAMES = {
    "unpack_from_email.py",
    "unpack_from_email.txt",
    "MANIFEST.txt",
    "pack_for_email.py",
}


def die(msg: str) -> None:
    print("ОШИБКА:", msg, file=sys.stderr)
    raise SystemExit(1)


def expand_inputs(patterns: list[str]) -> list[Path]:
    paths: list[Path] = []
    seen: set[Path] = set()
    for pat in patterns:
        p = Path(pat)
        matches = [p] if p.exists() else sorted(Path(".").glob(pat))
        for m in matches:
            rp = m.resolve()
            if rp in seen:
                continue
            if m.name in SKIP_NAMES:
                continue
            seen.add(rp)
            paths.append(m)
    if not paths:
        die("не найдены входные файлы kafka-mail*.bin / kafka-mail*.txt")
    return paths


def _part_id_from_name(path: Path) -> str:
    m = re.search(r"part(\d+)", path.name)
    if m:
        return m.group(1).zfill(3)
    return "000"


def read_binary_parts(paths: list[Path]) -> tuple[bytes, dict[str, str]]:
    meta: dict[str, str] = {}
    chunks: list[tuple[str, bytes]] = []
    for path in paths:
        raw = path.read_bytes()
        chunks.append((_part_id_from_name(path), raw))
    chunks.sort(key=lambda x: x[0])
    data = b"".join(c for _, c in chunks)
    return data, meta


def read_text_parts(paths: list[Path]) -> tuple[bytes, dict[str, str]]:
    meta: dict[str, str] = {}
    chunks: list[tuple[str, bytes]] = []
    for path in paths:
        text = path.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        if not lines:
            die("пустой файл: {0}".format(path))
        first = lines[0]
        if first.startswith("#!"):
            die("{0}: первая строка начинается с #!".format(path))
        local: dict[str, str] = {}
        part_id = _part_id_from_name(path)
        for key in ("kind", "sha256", "bytes", "part", "parts", "part_sha256"):
            m = re.search(r"\b{0}=([^\s]+)".format(key), first)
            if m:
                local[key] = m.group(1)
                if key in ("kind", "sha256", "bytes", "parts"):
                    meta[key] = m.group(1)
                if key == "part":
                    part_id = m.group(1)
        body: list[str] = []
        in_body = False
        for line in lines:
            s = line.strip()
            if s == "BEGIN":
                in_body = True
                continue
            if s == "END":
                in_body = False
                continue
            if in_body and s:
                body.append(s)
        piece_b64 = "".join(body)
        try:
            piece = base64.b64decode(piece_b64, validate=False)
        except Exception as e:
            die("base64 decode failed in {0}: {1}".format(path, e))
        expected_part = local.get("part_sha256")
        if expected_part:
            got = hashlib.sha256(piece).hexdigest()
            if got != expected_part:
                die("sha256 куска не совпал: {0}".format(path.name))
        chunks.append((part_id, piece))
    chunks.sort(key=lambda x: x[0])
    data = b"".join(c for _, c in chunks)
    return data, meta


def load_payload(paths: list[Path]) -> tuple[bytes, dict[str, str]]:
    suffixes = {p.suffix.lower() for p in paths}
    if suffixes <= {".bin"}:
        return read_binary_parts(paths)
    if suffixes <= {".txt"}:
        return read_text_parts(paths)
    die("смешивать .bin и .txt в одном запуске нельзя")
    raise AssertionError


def extract_tar(data: bytes, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
        try:
            tf.extractall(dest, filter="data")
        except TypeError:
            tf.extractall(dest)
    kafka_dir = dest / "Kafka"
    if kafka_dir.is_dir():
        return kafka_dir
    return dest


def deploy_local_vendor(kafka_dir: Path) -> None:
    sys.path.insert(0, str(kafka_dir))
    from vendor_deploy import deploy_wheels

    wheels = kafka_dir / "vendor" / "wheels"
    site = kafka_dir / "vendor" / "site-packages"
    marker = "{0}|{1}|{2}.{3}|{4}".format(
        sys.platform,
        getattr(sys.implementation, "name", "python"),
        sys.version_info[0],
        sys.version_info[1],
        sys.maxsize > 2**32 and "64" or "32",
    )
    deploy_wheels(wheels, site, marker_text=marker)


def verify_imports(kafka_dir: Path) -> None:
    site = kafka_dir / "vendor" / "site-packages"
    sys.path.insert(0, str(site))
    sys.path.insert(0, str(kafka_dir))
    errors = []
    for mod in ("kafka", "fastavro", "cryptography", "oracledb", "openpyxl"):
        try:
            __import__(mod)
            print("  OK import {0}".format(mod))
        except Exception as e:
            errors.append("{0}: {1}".format(mod, e))
            print("  FAIL import {0}: {1}".format(mod, e))
    if errors:
        die(
            "библиотеки развернулись, но импорт не прошёл.\n"
            "Проверьте, что wheels собраны под этот Python и ОС.\n"
            "Для Excel нужен openpyxl из vendor/wheels.\n"
            + "\n".join(errors)
        )


def main() -> int:
    ap = argparse.ArgumentParser(description="Развернуть Kafka mail pack в рабочие пакеты")
    ap.add_argument("files", nargs="+", help="kafka-mail.bin / .txt или части part*")
    ap.add_argument("--dest", default=".", help="куда распаковать (появится каталог Kafka)")
    ap.add_argument("--skip-verify", action="store_true", help="не проверять import после разворота")
    args = ap.parse_args()

    paths = expand_inputs(args.files)
    print("Входные файлы:")
    for p in paths:
        print("  {0}".format(p))

    data, meta = load_payload(paths)
    digest = hashlib.sha256(data).hexdigest()
    print("decoded {0} bytes, sha256={1}".format(len(data), digest))
    manifest = Path("MANIFEST.txt")
    if not meta.get("sha256") and manifest.is_file():
        for line in manifest.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("sha256="):
                meta["sha256"] = line.split("=", 1)[1].strip()
            elif line.startswith("bytes="):
                meta["bytes"] = line.split("=", 1)[1].strip()
    if meta.get("sha256") and meta["sha256"] != digest:
        die(
            "sha256 не совпал!\n  ждали {0}\n  получили {1}\nпотеряна часть письма?".format(
                meta["sha256"], digest
            )
        )
    if meta.get("bytes") and int(meta["bytes"]) != len(data):
        print("WARNING: размер {0}, в манифесте {1}".format(len(data), meta["bytes"]))

    dest = Path(args.dest).expanduser().resolve()
    kafka_dir = extract_tar(data, dest)
    print("распаковано в {0}".format(kafka_dir))

    deploy_local_vendor(kafka_dir)
    if not args.skip_verify:
        print("Проверка import:")
        verify_imports(kafka_dir)

    print()
    print("Готово. Рабочие пакеты лежат в {0}".format(kafka_dir / "vendor" / "site-packages"))
    print("Запуск:")
    print("  cd {0}".format(kafka_dir))
    print("  python compare_cli.py --config compare.json")
    print("  python cli.py --cluster A --topic T --key UUID --from-end 50000")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
