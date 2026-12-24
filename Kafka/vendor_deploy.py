"""Разворот wheel-файлов в vendor/site-packages без pip."""
from __future__ import annotations

import hashlib
import os
import shutil
import sys
import zipfile
from pathlib import Path
from typing import List, Optional, Sequence, Tuple


def die(msg: str) -> None:
    print("ОШИБКА:", msg, file=sys.stderr)
    raise SystemExit(1)


def _is_64bit() -> bool:
    return sys.maxsize > 2**32


def current_platform_tags() -> List[str]:
    plat = sys.platform
    tags: List[str] = ["any"]
    if plat == "win32":
        tags.extend(["win_amd64"] if _is_64bit() else ["win32"])
    elif plat == "darwin":
        machine = os.uname().machine.lower()
        if machine in ("arm64", "aarch64"):
            tags.extend(
                [
                    "macosx_11_0_arm64",
                    "macosx_12_0_arm64",
                    "macosx_13_0_arm64",
                    "macosx_14_0_arm64",
                ]
            )
        else:
            tags.extend(["macosx_10_9_x86_64", "macosx_10_13_x86_64", "macosx_11_0_x86_64"])
        tags.append("macosx_10_9_universal2")
        tags.append("universal2")
    else:
        machine = os.uname().machine.lower()
        if machine in ("x86_64", "amd64"):
            tags.extend(
                [
                    "manylinux1_x86_64",
                    "manylinux2010_x86_64",
                    "manylinux2014_x86_64",
                    "manylinux_2_17_x86_64",
                    "manylinux_2_24_x86_64",
                    "manylinux_2_28_x86_64",
                    "linux_x86_64",
                ]
            )
        elif machine in ("aarch64", "arm64"):
            tags.extend(
                [
                    "manylinux2014_aarch64",
                    "manylinux_2_17_aarch64",
                    "linux_aarch64",
                ]
            )
    return tags


def parse_wheel_name(filename: str) -> Optional[Tuple[str, str, str, str, str]]:
    name = Path(filename).name
    if not name.endswith(".whl"):
        return None
    stem = name[:-4]
    parts = stem.split("-")
    if len(parts) < 5:
        return None
    plat = parts[-1]
    abi = parts[-2]
    py = parts[-3]
    dist = parts[0]
    version = parts[1]
    return dist, version, py, abi, plat


def _py_abi_ok(py_tag: str, abi_tag: str) -> bool:
    major, minor = sys.version_info[:2]
    cp = "cp{0}{1}".format(major, minor)
    py_tags = set(py_tag.split("."))
    abi_tags = set(abi_tag.split("."))

    def _cp_minor(tag: str) -> Optional[int]:
        if tag.startswith("cp") and tag[2:].isdigit():
            digits = tag[2:]
            if len(digits) >= 2:
                return int(digits)
        return None

    py_ok = False
    for tag in py_tags:
        if tag in {cp, "py3", "py2.py3", "py{0}".format(major), "py{0}{1}".format(major, minor)}:
            py_ok = True
            break
        cp_ver = _cp_minor(tag)
        if cp_ver is not None and cp_ver <= major * 10 + minor and "abi3" in abi_tags:
            py_ok = True
            break
        if cp_ver is not None and cp_ver == major * 10 + minor:
            py_ok = True
            break
    if not py_ok:
        return False
    return bool(abi_tags & {"none", "abi3", cp})


def _platform_ok(plat_tag: str, allowed: Sequence[str]) -> bool:
    plats = plat_tag.split(".")
    allowed_set = set(allowed)
    for p in plats:
        if p in allowed_set:
            return True
        if p == "any":
            return True
        if sys.platform.startswith("linux") and (
            p.startswith("manylinux") and p.endswith(("_x86_64", "_aarch64"))
            or p.startswith("linux_")
        ):
            machine = os.uname().machine.lower()
            if machine in ("x86_64", "amd64") and p.endswith("x86_64"):
                return True
            if machine in ("aarch64", "arm64") and p.endswith("aarch64"):
                return True
        if sys.platform == "darwin" and p.startswith("macosx_"):
            machine = os.uname().machine.lower()
            if p.endswith("universal2"):
                return True
            if machine in ("arm64", "aarch64") and p.endswith("arm64"):
                return True
            if machine not in ("arm64", "aarch64") and p.endswith("x86_64"):
                return True
    return False


def wheel_is_compatible(filename: str) -> bool:
    parsed = parse_wheel_name(filename)
    if parsed is None:
        return False
    _dist, _ver, py_tag, abi_tag, plat_tag = parsed
    return _py_abi_ok(py_tag, abi_tag) and _platform_ok(plat_tag, current_platform_tags())


def _dist_key(filename: str) -> str:
    parsed = parse_wheel_name(filename)
    if parsed is None:
        return filename.lower()
    return parsed[0].replace("_", "-").lower()


def select_wheels(wheels_dir: Path) -> List[Path]:
    found = sorted(wheels_dir.glob("*.whl"))
    compatible = [p for p in found if wheel_is_compatible(p.name)]
    chosen = {}
    for path in compatible:
        key = _dist_key(path.name)
        prev = chosen.get(key)
        if prev is None:
            chosen[key] = path
            continue
        # предпочитаем более точный cp311 wheel, не any, если оба подходят
        prev_any = prev.name.endswith("none-any.whl")
        cur_any = path.name.endswith("none-any.whl")
        if prev_any and not cur_any:
            chosen[key] = path
        elif (not prev_any) and cur_any:
            continue
        elif path.name > prev.name:
            chosen[key] = path
    return [chosen[k] for k in sorted(chosen)]


def _dest_rel_for_member(name: str) -> Optional[str]:
    if name.endswith("/"):
        return None
    if ".data/" in name:
        rest = name.split(".data/", 1)[1]
        if rest.startswith("purelib/") or rest.startswith("platlib/"):
            return rest.split("/", 1)[1]
        return None
    return name


def extract_wheel(wheel: Path, site: Path) -> None:
    with zipfile.ZipFile(wheel) as zf:
        for info in zf.infolist():
            dest_rel = _dest_rel_for_member(info.filename)
            if not dest_rel:
                continue
            target = (site / dest_rel).resolve()
            site_res = site.resolve()
            if site_res not in target.parents and target != site_res:
                die("недопустимый путь в wheel: {0}".format(info.filename))
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)


def _record_ok(site: Path) -> bool:
    return (site / "kafka").is_dir() or any(site.glob("kafka_python-*.dist-info"))


def deploy_wheels(
    wheels_dir: Path,
    site_dir: Path,
    *,
    marker_text: Optional[str] = None,
    clean: bool = True,
) -> List[Path]:
    wheels_dir = Path(wheels_dir)
    site_dir = Path(site_dir)
    if not wheels_dir.is_dir():
        die("нет каталога wheels: {0}".format(wheels_dir))

    selected = select_wheels(wheels_dir)
    if not selected:
        die(
            "Нет подходящих wheels в {0} для {1}, Python {2}.{3}".format(
                wheels_dir,
                sys.platform,
                sys.version_info[0],
                sys.version_info[1],
            )
        )

    if clean and site_dir.exists():
        shutil.rmtree(site_dir)
    site_dir.mkdir(parents=True, exist_ok=True)

    print("Разворачиваю {0} wheel(s) → {1}".format(len(selected), site_dir))
    for whl in selected:
        print("  + {0}".format(whl.name))
        extract_wheel(whl, site_dir)

    if not _record_ok(site_dir):
        die("после разворота не найден пакет kafka в {0}".format(site_dir))

    marker = marker_text or "{0}|{1}.{2}".format(
        sys.platform, sys.version_info[0], sys.version_info[1]
    )
    (site_dir / ".deployed").write_text(marker + "\n", encoding="utf-8")
    listing = site_dir / ".wheels.txt"
    listing.write_text("\n".join(p.name for p in selected) + "\n", encoding="utf-8")
    return selected


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_record_hashes(site: Path) -> None:
    """Служебный список файлов после разворота."""
    rows: List[str] = []
    for p in sorted(site.rglob("*")):
        if p.is_file() and p.name not in {".deployed", ".wheels.txt", ".files.sha256"}:
            rows.append("{0}  {1}".format(sha256_file(p), p.relative_to(site).as_posix()))
    (site / ".files.sha256").write_text("\n".join(rows) + "\n", encoding="utf-8")
