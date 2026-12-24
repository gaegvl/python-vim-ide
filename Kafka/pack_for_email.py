"""Упаковка Kafka-скриптов и wheels в бинарные файлы для почты.

Запуск на машине, где можно читать каталог Kafka:
  python pack_for_email.py
  python pack_for_email.py --chunk-mb 15

Результат в dist-mail/:
  kafka-mail.bin              цельный бинарный пакет
  kafka-mail.txt              тот же пакет в base64, если почта режет .bin
  kafka-mail-part000.bin/.txt куски, если пакет больше лимита
  unpack_from_email.txt       распаковщик без расширения .py
  MANIFEST.txt
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import sys
import tarfile
from pathlib import Path
from typing import Iterable, List

ROOT = Path(__file__).resolve().parent
DEFAULT_CHUNK_MB = 15  # бинарный кусок 15 МБ → .txt около 20 МБ, запас до лимита 25 МБ
SKIP_DIR_NAMES = {
    "__pycache__",
    ".git",
    "dist-mail",
    "site-packages",
    ".pytest_cache",
}
SKIP_FILE_SUFFIXES = {".pyc", ".pyo", ".html", ".log"}
SKIP_FILE_NAMES = {".DS_Store"}


def die(msg: str) -> None:
    print("ОШИБКА:", msg, file=sys.stderr)
    raise SystemExit(1)


def iter_pack_files(root: Path) -> Iterable[Path]:
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(root).parts
        if any(part in SKIP_DIR_NAMES for part in rel_parts):
            continue
        if path.name in SKIP_FILE_NAMES:
            continue
        if path.suffix.lower() in SKIP_FILE_SUFFIXES:
            continue
        yield path


def build_payload(root: Path) -> bytes:
    wheels = root / "vendor" / "wheels"
    if not wheels.is_dir() or not any(wheels.glob("*.whl")):
        die("нет wheels в {0}. Сначала положите библиотеки в vendor/wheels".format(wheels))

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for path in iter_pack_files(root):
            arcname = Path("Kafka") / path.relative_to(root)
            tf.add(path, arcname=arcname.as_posix())
    return buf.getvalue()


def write_text_wrapper(path: Path, header: str, body_b64: str) -> None:
    text = header + "\nBEGIN\n" + body_b64 + ("\n" if not body_b64.endswith("\n") else "") + "END\n"
    path.write_text(text, encoding="utf-8")
    first = path.read_text(encoding="utf-8").splitlines()[0]
    if first.startswith("#!"):
        die("BUG: shebang in {0}".format(path))


def copy_unpacker(out_dir: Path) -> None:
    src = ROOT / "unpack_from_email.py"
    text = src.read_text(encoding="utf-8")
    if text.startswith("#!"):
        text = text.split("\n", 1)[1]
    if not text.lstrip().startswith('"""'):
        text = '"""Kafka unpack for email. Run: python unpack_from_email.txt ..."""\n' + text
    dest = out_dir / "unpack_from_email.txt"
    dest.write_text(text, encoding="utf-8")
    first = dest.read_text(encoding="utf-8").splitlines()[0]
    if first.startswith("#!"):
        die("BUG: unpacker has shebang")


def chunk_bytes(data: bytes, chunk_mb: int) -> list[bytes]:
    if chunk_mb <= 0 or len(data) <= chunk_mb * 1024 * 1024:
        return [data]
    size = chunk_mb * 1024 * 1024
    return [data[i : i + size] for i in range(0, len(data), size)]


def main() -> int:
    ap = argparse.ArgumentParser(description="Свернуть Kafka + wheels в бинарные файлы для почты")
    ap.add_argument("-o", "--out", default=str(ROOT / "dist-mail"), help="куда положить пакет")
    ap.add_argument(
        "--chunk-mb",
        type=int,
        default=DEFAULT_CHUNK_MB,
        help="резать бинарный пакет на куски по N МБ (0 = один файл)",
    )
    args = ap.parse_args()

    out_dir = Path(args.out).expanduser().resolve()
    if out_dir.exists():
        for old in out_dir.glob("kafka-mail*"):
            old.unlink()
        for old in out_dir.glob("unpack_from_email.*"):
            old.unlink()
        man = out_dir / "MANIFEST.txt"
        if man.exists():
            man.unlink()
    out_dir.mkdir(parents=True, exist_ok=True)

    payload = build_payload(ROOT)
    digest = hashlib.sha256(payload).hexdigest()
    size = len(payload)
    print("payload: {0} bytes, sha256={1}".format(size, digest))

    parts = chunk_bytes(payload, args.chunk_mb)
    copy_unpacker(out_dir)

    written: List[Path] = []
    if len(parts) == 1:
        bin_path = out_dir / "kafka-mail.bin"
        bin_path.write_bytes(parts[0])
        written.append(bin_path)
        b64 = base64.b64encode(parts[0]).decode("ascii")
        txt_path = out_dir / "kafka-mail.txt"
        write_text_wrapper(
            txt_path,
            "Kafka-mail-pack kind=full sha256={0} bytes={1}".format(digest, size),
            b64,
        )
        written.append(txt_path)
    else:
        for i, piece in enumerate(parts):
            part = "{0:03d}".format(i)
            piece_sum = hashlib.sha256(piece).hexdigest()
            bin_path = out_dir / "kafka-mail-part{0}.bin".format(part)
            bin_path.write_bytes(piece)
            written.append(bin_path)
            txt_path = out_dir / "kafka-mail-part{0}.txt".format(part)
            write_text_wrapper(
                txt_path,
                "Kafka-mail-pack kind=full sha256={0} bytes={1} part={2} part_sha256={3} parts={4}".format(
                    digest, size, part, piece_sum, len(parts)
                ),
                base64.b64encode(piece).decode("ascii"),
            )
            written.append(txt_path)

    manifest = out_dir / "MANIFEST.txt"
    names = "\n".join("  - {0}".format(p.name) for p in written)
    manifest.write_text(
        "Kafka mail pack\n"
        "python=3.11\n"
        "sha256={0}\n"
        "bytes={1}\n"
        "parts={2}\n"
        "\n"
        "Почта часто блокирует .py / .whl / .bin и файлы с #! в первой строке.\n"
        "Если бинарные вложения не проходят, отправьте только *.txt:\n"
        "  unpack_from_email.txt\n"
        "  kafka-mail.txt  или  kafka-mail-part*.txt\n"
        "\n"
        "Файлы:\n"
        "{3}\n"
        "  - unpack_from_email.txt\n"
        "  - MANIFEST.txt\n"
        "\n"
        "На рабочей машине:\n"
        "  python unpack_from_email.txt kafka-mail.bin\n"
        "  python unpack_from_email.txt kafka-mail.txt\n"
        "  python unpack_from_email.txt kafka-mail-part*.txt\n".format(
            digest, size, len(parts), names
        ),
        encoding="utf-8",
    )

    print("Готово → {0}".format(out_dir))
    for p in sorted(out_dir.iterdir()):
        print("  {0:40s} {1:8.1f} KB".format(p.name, p.stat().st_size / 1024))
    print()
    print("Отправьте unpack_from_email.txt и kafka-mail*.txt (или .bin, если почта пропускает).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
