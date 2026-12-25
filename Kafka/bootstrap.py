"""Подключение локальных библиотек без pip install.

Ищет vendor/site-packages рядом со скриптами. Если каталога нет,
распаковывает подходящие wheels из vendor/wheels под текущие
Python 3.11 и ОС.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENDOR = ROOT / "vendor"
WHEELS = VENDOR / "wheels"
SITE = VENDOR / "site-packages"
MARKER = SITE / ".deployed"

_ACTIVATED = False


def kafka_root() -> Path:
    return ROOT


def _marker_text() -> str:
    impl = getattr(sys.implementation, "name", "python")
    return "{0}|{1}|{2}.{3}|{4}".format(
        sys.platform,
        impl,
        sys.version_info[0],
        sys.version_info[1],
        sys.maxsize > 2**32 and "64" or "32",
    )


def _site_ready() -> bool:
    if not SITE.is_dir():
        return False
    if not MARKER.is_file():
        return False
    try:
        if MARKER.read_text(encoding="utf-8").strip() != _marker_text():
            return False
    except OSError:
        return False
    return (SITE / "kafka").is_dir() and (SITE / "openpyxl").is_dir()


def activate(*, force_deploy: bool = False) -> Path:
    """Добавить vendor/site-packages в sys.path. При необходимости развернуть wheels."""
    global _ACTIVATED
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))

    if force_deploy or not _site_ready():
        if WHEELS.is_dir() and any(WHEELS.glob("*.whl")):
            from vendor_deploy import deploy_wheels

            deploy_wheels(WHEELS, SITE, marker_text=_marker_text())
        elif not SITE.is_dir():
            raise SystemExit(
                "Нет локальных библиотек.\n"
                "Ожидается {0} или wheels в {1}.\n"
                "На рабочей машине сначала выполните unpack_from_email.py.".format(
                    SITE, WHEELS
                )
            )

    site = str(SITE)
    if site not in sys.path:
        sys.path.insert(0, site)
    _ACTIVATED = True
    return SITE


def ensure_python() -> None:
    if sys.version_info[:2] != (3, 11):
        print(
            "Предупреждение: ожидается Python 3.11.x, сейчас {0}".format(
                sys.version.split()[0]
            ),
            file=sys.stderr,
        )
