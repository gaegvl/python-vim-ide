"""Человекочитаемый отчёт сравнения на русском (HTML + JSON + Excel)."""
from __future__ import annotations

import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import bootstrap

bootstrap.activate()


def _esc(x: Any) -> str:
    return html.escape("" if x is None else str(x))


def write_reports(
    results: List[dict],
    output_path: str,
    meta: Optional[dict] = None,
) -> List[str]:
    """
    results — список результатов по парам.
    Пишет .html, рядом .json и .xlsx (те же данные).
    Возвращает пути записанных файлов.
    """
    out = Path(output_path)
    if out.suffix.lower() not in (".html", ".htm", ".md", ".json", ".xlsx"):
        out = out.with_suffix(".html")

    base = out.with_suffix("")
    html_path = base.with_suffix(".html")
    json_path = base.with_suffix(".json")
    xlsx_path = base.with_suffix(".xlsx")

    payload = {
        "сформирован": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "мета": meta or {},
        "пар": len(results),
        "с_различиями": sum(
            1 for r in results if r.get("сравнение", {}).get("итог") != "совпадает"
        ),
        "без_различий": sum(
            1 for r in results if r.get("сравнение", {}).get("итог") == "совпадает"
        ),
        "ошибки": sum(1 for r in results if r.get("ошибка")),
        "пары": results,
    }

    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    html_path.write_text(_render_html(payload), encoding="utf-8")
    _write_xlsx(payload, xlsx_path)
    return [str(html_path), str(json_path), str(xlsx_path)]


def _render_html(payload: dict) -> str:
    rows = []
    for i, pair in enumerate(payload["пары"], 1):
        rows.append(_render_pair(i, pair))

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="utf-8"/>
  <title>Отчёт сравнения Kafka</title>
  <style>
    body {{ font-family: Segoe UI, Arial, sans-serif; margin: 24px; background: #f6f7f9; color: #1a1a1a; }}
    h1 {{ margin-top: 0; }}
    .card {{ background: #fff; border-radius: 12px; padding: 16px 20px; margin: 16px 0;
             box-shadow: 0 1px 4px rgba(0,0,0,.08); }}
    .ok {{ border-left: 6px solid #2e7d32; }}
    .bad {{ border-left: 6px solid #c62828; }}
    .err {{ border-left: 6px solid #ef6c00; }}
    .muted {{ color: #666; font-size: 14px; }}
    table {{ border-collapse: collapse; width: 100%; margin-top: 8px; font-size: 13px; }}
    th, td {{ border: 1px solid #e0e0e0; padding: 6px 8px; vertical-align: top; text-align: left; }}
    th {{ background: #f0f2f5; position: sticky; top: 0; z-index: 1; }}
    code {{ background: #f0f2f5; padding: 1px 4px; border-radius: 4px; }}
    ul {{ margin: 6px 0; }}
    .pill {{ display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: 13px; font-weight: 600; }}
    .pill-ok {{ background: #e8f5e9; color: #1b5e20; }}
    .pill-bad {{ background: #ffebee; color: #b71c1c; }}
    .pill-err {{ background: #fff3e0; color: #e65100; }}
    tr.row-match td {{ background: #e8f5e9; }}
    tr.row-diff td {{ background: #ffebee; }}
    tr.row-partial td {{ background: #fff8e1; }}
    tr.row-service td {{ background: #eceff1; color: #546e7a; }}
    .status-match {{ color: #1b5e20; font-weight: 600; }}
    .status-diff {{ color: #b71c1c; font-weight: 600; }}
    .status-partial {{ color: #e65100; font-weight: 600; }}
    .status-service {{ color: #546e7a; font-weight: 600; }}
    .legend span {{ display: inline-block; padding: 2px 8px; margin-right: 8px; border-radius: 4px; font-size: 13px; }}
    .leg-match {{ background: #e8f5e9; }}
    .leg-diff {{ background: #ffebee; }}
    .leg-partial {{ background: #fff8e1; }}
    .leg-service {{ background: #eceff1; }}
    .table-wrap {{ max-height: 70vh; overflow: auto; border: 1px solid #e0e0e0; border-radius: 8px; }}
  </style>
</head>
<body>
  <h1>Отчёт сравнения топиков Kafka / Oracle</h1>
  <p class="muted">Сформирован: {_esc(payload['сформирован'])}</p>
  <div class="card">
    <b>Сводка</b>
    <ul>
      <li>Пар: {payload['пар']}</li>
      <li>Без различий: {payload['без_различий']}</li>
      <li>С различиями: {payload['с_различиями']}</li>
      <li>Ошибки: {payload['ошибки']}</li>
    </ul>
  </div>
  {''.join(rows)}
</body>
</html>
"""


def _status_label(status: str) -> Tuple[str, str, str]:
    if status == "совпадает":
        return "row-match", "совпадает", "status-match"
    if status == "различие":
        return "row-diff", "различие", "status-diff"
    if status == "служебное":
        return "row-service", "служебное", "status-service"
    if status in ("частично", "только_слева", "только_справа"):
        return "row-partial", status.replace("_", " "), "status-partial"
    return "", status or "", ""


def _render_pair(idx: int, pair: dict) -> str:
    if pair.get("ошибка"):
        return f"""
<div class="card err">
  <h2>{idx}. {_esc(pair.get('название') or 'Пара')}</h2>
  <span class="pill pill-err">ошибка</span>
  <p><b>Левый топик:</b> <code>{_esc(pair.get('левый_топик'))}</code><br/>
     <b>Правый топик:</b> <code>{_esc(pair.get('правый_топик'))}</code></p>
  <p><b>Ошибка:</b> {_esc(pair['ошибка'])}</p>
</div>
"""

    cmp_ = pair.get("сравнение") or {}
    ok = cmp_.get("итог") == "совпадает"
    klass = "ok" if ok else "bad"
    pill = "pill-ok" if ok else "pill-bad"
    status = "совпадает" if ok else "есть различия"
    s = cmp_.get("сводка") or {}
    cols = cmp_.get("столбцы") or []
    if not cols:
        names = cmp_.get("имена") or {}
        left_n = names.get("левый") or "левый"
        right_n = names.get("правый") or "правый"
        cols = [left_n, right_n]

    all_fields = cmp_.get("все_поля") or []
    diffs = cmp_.get("различия_значений") or []

    header_cols = "".join(f"<th>{_esc(c)}</th>" for c in cols)
    field_rows = []
    for d in all_fields:
        st = d.get("статус") or "различие"
        row_cls, label, st_cls = _status_label(st)
        cells = "".join(
            f"<td>{_esc(d.get(c + '_текст', d.get(c, '—')))}</td>" for c in cols
        )
        field_rows.append(
            f"<tr class='{row_cls}'>"
            f"<td><code>{_esc(d.get('поле'))}</code></td>"
            f"<td class='{st_cls}'>{_esc(label)}</td>"
            f"{cells}"
            f"<td>{_esc(d.get('комментарий') or '')}</td>"
            "</tr>"
        )
    if not field_rows:
        field_rows.append(
            f"<tr><td colspan='{2 + len(cols) + 1}'>Нет полей</td></tr>"
        )

    off = pair.get("смещения") or {}
    oracle_info = pair.get("oracle") or {}
    warns = pair.get("предупреждения") or []
    src_lines = []
    for c in cols:
        meta = off.get(c) or {}
        if meta.get("error"):
            src_lines.append(
                "<b>{0}:</b> <span class='status-diff'>не найдено — {1}</span>".format(
                    _esc(c), _esc(meta.get("error"))
                )
            )
        elif meta.get("offset") is not None:
            extra = ""
            if meta.get("decode_error"):
                extra = " <span class='status-diff'>decode: {0}</span>".format(
                    _esc(meta.get("decode_error"))
                )
            elif meta.get("payload") is not None:
                extra = " keys={0}".format(_esc(meta.get("payload")))
            wire_info = ""
            if meta.get("wire") or meta.get("hex"):
                wire_info = ", wire={0}, hex[{1}], peek_id={2}".format(
                    _esc(meta.get("wire")),
                    _esc(meta.get("hex")),
                    _esc(meta.get("peek_schema_id")),
                )
            payload_info = ""
            pl = (cmp_.get("payload") or {}).get(c)
            if pl:
                payload_info = ", unwrap={0}".format(_esc(pl))
            src_lines.append(
                "<b>{0}:</b> <code>{1}</code> offset={2}, schema_id={3}{4}{5}{6}".format(
                    _esc(c),
                    _esc(meta.get("topic") or pair.get("левый_топик") if c == cols[0] else pair.get("правый_топик")),
                    _esc(meta.get("offset")),
                    _esc(meta.get("schema_id")),
                    wire_info,
                    payload_info,
                    extra,
                )
            )
        elif meta.get("fqn"):
            found = meta.get("found")
            found_txt = "" if found else " <span class='status-diff'>нет строки</span>"
            src_lines.append(
                "<b>{0}:</b> <code>{1}</code> pk={2}{3}".format(
                    _esc(c),
                    _esc(meta.get("fqn")),
                    _esc(meta.get("pk")),
                    found_txt,
                )
            )
        elif c in oracle_info:
            src_lines.append(
                "<b>{0}:</b> <code>{1}</code>".format(_esc(c), _esc(oracle_info.get(c)))
            )

    if not src_lines:
        src_lines.append(
            "<b>Левый:</b> <code>{0}</code><br/><b>Правый:</b> <code>{1}</code>".format(
                _esc(pair.get("левый_топик")),
                _esc(pair.get("правый_топик")),
            )
        )

    only_stats = "".join(
        "<li>Только в {0}: {1}</li>".format(
            _esc(c), s.get("полей_только_в_" + c, 0)
        )
        for c in cols
    )

    return f"""
<div class="card {klass}">
  <h2>{idx}. {_esc(pair.get('название') or 'Пара')}</h2>
  <span class="pill {pill}">{status}</span>
  <p class="muted">{"<br/>".join(src_lines)}</p>
  {("<p class='status-partial'><b>Частично:</b> " + _esc("; ".join(warns)) + "</p>") if warns else ""}
  <p><b>Ключ пары:</b> <code>{_esc(pair.get('ключ'))}</code></p>
  <ul>
    <li>Всего полей: {s.get('всего_полей', len(all_fields))}</li>
    {only_stats}
    <li>Значения совпали: {s.get('значения_совпали', 0)}</li>
    <li>Различия значений: {s.get('различия_значений', len(diffs))}</li>
  </ul>
  <p class="legend muted">
    <span class="leg-match">совпадает</span>
    <span class="leg-diff">различие</span>
    <span class="leg-partial">частично</span>
    <span class="leg-service">служебное (ods)</span>
  </p>
  <h3>Все поля</h3>
  <div class="table-wrap">
  <table>
    <tr>
      <th>Поле</th><th>Статус</th>
      {header_cols}
      <th>Комментарий</th>
    </tr>
    {''.join(field_rows)}
  </table>
  </div>
</div>
"""


_EXCEL_INVALID_SHEET = re.compile(r'[:\\/?*\[\]]')
# openpyxl/Excel XML 1.0: нельзя писать управляющие символы кроме tab/lf/cr
_EXCEL_ILLEGAL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_EXCEL_CELL_MAX = 32767
_FILL_MATCH = "E8F5E9"
_FILL_DIFF = "FFEBEE"
_FILL_PARTIAL = "FFF8E1"
_FILL_SERVICE = "ECEFF1"
_FILL_HEADER = "F0F2F5"
_FILL_TITLE = "E3F2FD"
_FILL_ERROR = "FFF3E0"


def split_right_topic(topic: Any) -> Tuple[str, str, str]:
    """
    right_topic → тракт, микросервис, таблица.
    rkk.customer_service.customer_form → rkk, customer_service, customer_form
    """
    parts = [p for p in str(topic or "").split(".") if p]
    trakt = parts[0] if len(parts) >= 1 else ""
    service = parts[1] if len(parts) >= 2 else ""
    if len(parts) >= 3:
        table = ".".join(parts[2:])
    elif parts:
        table = parts[-1]
    else:
        table = ""
    return trakt, service, table


def _sheet_title(pair: dict, used: set) -> str:
    _trakt, _service, table = split_right_topic(pair.get("правый_топик"))
    base = table or str(pair.get("название") or "пара")
    base = _EXCEL_ILLEGAL_CHARS.sub("", base)
    base = _EXCEL_INVALID_SHEET.sub("_", base).strip() or "пара"
    base = base[:31]
    name = base
    n = 2
    while name.lower() in used:
        suffix = "_{0}".format(n)
        name = (base[: 31 - len(suffix)] + suffix)
        n += 1
    used.add(name.lower())
    return name


def _xlsx_text(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, bytes):
        s = v.decode("utf-8", errors="replace")
    else:
        s = str(v)
    s = _EXCEL_ILLEGAL_CHARS.sub("", s)
    if len(s) > _EXCEL_CELL_MAX:
        s = s[: _EXCEL_CELL_MAX - 3] + "..."
    return s


def _pair_columns(pair: dict) -> List[str]:
    cmp_ = pair.get("сравнение") or {}
    cols = list(cmp_.get("столбцы") or [])
    if cols:
        return cols
    names = cmp_.get("имена") or {}
    left_n = names.get("левый") or "левый"
    right_n = names.get("правый") or "правый"
    return [left_n, right_n]


def _source_lines(pair: dict) -> List[str]:
    cols = _pair_columns(pair)
    cmp_ = pair.get("сравнение") or {}
    off = pair.get("смещения") or {}
    oracle_info = pair.get("oracle") or {}
    lines: List[str] = []
    for c in cols:
        meta = off.get(c) or {}
        if meta.get("error"):
            lines.append("{0}: не найдено — {1}".format(c, meta.get("error")))
        elif meta.get("offset") is not None:
            extra = ""
            if meta.get("decode_error"):
                extra = " decode: {0}".format(meta.get("decode_error"))
            elif meta.get("payload") is not None:
                extra = " keys={0}".format(meta.get("payload"))
            wire_info = ""
            if meta.get("wire") or meta.get("hex"):
                wire_info = ", wire={0}, hex[{1}], peek_id={2}".format(
                    meta.get("wire"),
                    meta.get("hex"),
                    meta.get("peek_schema_id"),
                )
            payload_info = ""
            pl = (cmp_.get("payload") or {}).get(c)
            if pl:
                payload_info = ", unwrap={0}".format(pl)
            topic = meta.get("topic") or (
                pair.get("левый_топик") if c == cols[0] else pair.get("правый_топик")
            )
            lines.append(
                "{0}: {1} offset={2}, schema_id={3}{4}{5}{6}".format(
                    c,
                    topic,
                    meta.get("offset"),
                    meta.get("schema_id"),
                    wire_info,
                    payload_info,
                    extra,
                )
            )
        elif meta.get("fqn"):
            found = meta.get("found")
            found_txt = "" if found else " нет строки"
            lines.append(
                "{0}: {1} pk={2}{3}".format(c, meta.get("fqn"), meta.get("pk"), found_txt)
            )
        elif c in oracle_info:
            lines.append("{0}: {1}".format(c, oracle_info.get(c)))
    if not lines:
        lines.append("Левый: {0}".format(pair.get("левый_топик") or ""))
        lines.append("Правый: {0}".format(pair.get("правый_топик") or ""))
    return lines


def _status_fill(status: str) -> Optional[str]:
    if status == "совпадает":
        return _FILL_MATCH
    if status == "различие":
        return _FILL_DIFF
    if status == "служебное":
        return _FILL_SERVICE
    if status in ("частично", "только_слева", "только_справа"):
        return _FILL_PARTIAL
    return None


def _write_xlsx(payload: dict, path: Path) -> None:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except ImportError as e:
        raise SystemExit(
            "Для Excel-отчёта нужен openpyxl из Kafka/vendor/wheels.\n"
            "На рабочей машине заново выполните unpack_from_email.py.\n"
            "{0}".format(e)
        )

    wb = Workbook()
    thin = Border(
        left=Side(style="thin", color="E0E0E0"),
        right=Side(style="thin", color="E0E0E0"),
        top=Side(style="thin", color="E0E0E0"),
        bottom=Side(style="thin", color="E0E0E0"),
    )
    header_font = Font(bold=True)
    wrap = Alignment(wrap_text=True, vertical="top")

    def fill(hex_color: str) -> PatternFill:
        return PatternFill("solid", fgColor=hex_color)

    def paint(cell, value, *, header=False, color=None, bold=False):
        if isinstance(value, bool) or value is None:
            cell.value = _xlsx_text(value)
        elif isinstance(value, (int, float)):
            cell.value = value
        else:
            cell.value = _xlsx_text(value)
        cell.alignment = wrap
        cell.border = thin
        if header:
            cell.font = header_font
            cell.fill = fill(_FILL_HEADER)
        elif bold:
            cell.font = header_font
        if color:
            cell.fill = fill(color)

    summary = wb.active
    summary.title = "Сводка"
    paint(summary["A1"], "Отчёт сравнения топиков Kafka / Oracle", bold=True)
    summary["A1"].fill = fill(_FILL_TITLE)
    summary.merge_cells("A1:D1")
    rows_sum = [
        ("Сформирован", payload.get("сформирован")),
        ("Пар", payload.get("пар")),
        ("Без различий", payload.get("без_различий")),
        ("С различиями", payload.get("с_различиями")),
        ("Ошибки", payload.get("ошибки")),
    ]
    for i, (k, v) in enumerate(rows_sum, 3):
        paint(summary.cell(i, 1), k, header=True)
        paint(summary.cell(i, 2), v)
    summary.column_dimensions["A"].width = 22
    summary.column_dimensions["B"].width = 28

    used = {"сводка"}
    for pair in payload.get("пары") or []:
        ws = wb.create_sheet(_sheet_title(pair, used))
        trakt, service, table = split_right_topic(pair.get("правый_топик"))

        paint(ws.cell(1, 1), "Таблица", header=True)
        paint(ws.cell(1, 2), "Микросервис", header=True)
        paint(ws.cell(1, 3), "Тракт", header=True)
        paint(ws.cell(2, 1), table)
        paint(ws.cell(2, 2), service)
        paint(ws.cell(2, 3), trakt)

        if pair.get("ошибка"):
            итог = "ошибка"
            итог_цвет = _FILL_ERROR
        else:
            cmp_ = pair.get("сравнение") or {}
            ok = cmp_.get("итог") == "совпадает"
            итог = "совпадает" if ok else "есть различия"
            итог_цвет = _FILL_MATCH if ok else _FILL_DIFF

        meta_rows = [
            ("Название", pair.get("название") or ""),
            ("Итог", итог),
            ("Левый топик", pair.get("левый_топик") or ""),
            ("Правый топик", pair.get("правый_топик") or ""),
            ("Ключ пары", pair.get("ключ") or ""),
        ]
        row = 4
        for label, value in meta_rows:
            paint(ws.cell(row, 1), label, header=True)
            paint(ws.cell(row, 2), _xlsx_text(value), color=итог_цвет if label == "Итог" else None)
            ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=4)
            row += 1

        if pair.get("ошибка"):
            paint(ws.cell(row, 1), "Ошибка", header=True)
            paint(ws.cell(row, 2), _xlsx_text(pair.get("ошибка")), color=_FILL_ERROR)
            ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=4)
            row += 2
        else:
            for line in _source_lines(pair):
                paint(ws.cell(row, 1), line)
                ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=6)
                row += 1
            warns = pair.get("предупреждения") or []
            if warns:
                paint(
                    ws.cell(row, 1),
                    "Частично: {0}".format("; ".join(str(w) for w in warns)),
                    color=_FILL_PARTIAL,
                )
                ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=6)
                row += 1

            cmp_ = pair.get("сравнение") or {}
            s = cmp_.get("сводка") or {}
            cols = _pair_columns(pair)
            row += 1
            paint(ws.cell(row, 1), "Всего полей", header=True)
            paint(ws.cell(row, 2), s.get("всего_полей", len(cmp_.get("все_поля") or [])))
            row += 1
            for c in cols:
                paint(ws.cell(row, 1), "Только в {0}".format(c), header=True)
                paint(ws.cell(row, 2), s.get("полей_только_в_" + c, 0))
                row += 1
            paint(ws.cell(row, 1), "Значения совпали", header=True)
            paint(ws.cell(row, 2), s.get("значения_совпали", 0))
            row += 1
            paint(ws.cell(row, 1), "Различия значений", header=True)
            paint(ws.cell(row, 2), s.get("различия_значений", 0))
            row += 2

            headers = ["Поле", "Статус"] + cols + ["Комментарий"]
            for col_idx, title in enumerate(headers, 1):
                paint(ws.cell(row, col_idx), title, header=True)
            header_row = row
            row += 1

            all_fields = cmp_.get("все_поля") or []
            if not all_fields:
                paint(ws.cell(row, 1), "Нет полей")
            for d in all_fields:
                st = d.get("статус") or "различие"
                _cls, label, _st = _status_label(st)
                color = _status_fill(st)
                values = [
                    d.get("поле"),
                    label,
                ]
                for c in cols:
                    values.append(d.get(c + "_текст", d.get(c, "—")))
                values.append(d.get("комментарий") or "")
                for col_idx, value in enumerate(values, 1):
                    paint(ws.cell(row, col_idx), _xlsx_text(value), color=color)
                row += 1

            ws.auto_filter.ref = "A{0}:{1}{2}".format(
                header_row,
                get_column_letter(len(headers)),
                max(header_row, row - 1),
            )
            ws.freeze_panes = "A{0}".format(header_row + 1)
            ws.auto_filter.ref = "A{0}:{1}{2}".format(
                header_row,
                get_column_letter(len(headers)),
                max(header_row, row - 1),
            )

        widths = [28, 22, 36, 36, 36, 36, 28]
        for i, width in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = width
        ws.row_dimensions[1].height = 20
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.oddHeader.left.text = _xlsx_text("{0} / {1} / {2}".format(table, service, trakt))

    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
