# Kafka compare — Python 3.11.17, без установки пакетов

Скрипты читают Kafka/Oracle и сравнивают сообщения. На рабочей машине **нельзя** ставить библиотеки через pip: все зависимости лежат в `vendor/wheels` и разворачиваются в `vendor/site-packages`.

Целевой интерпретатор: **Python 3.11.17**.
Wheels лежат для Windows x64 и Linux x86_64.

## Состав

| Файл | Назначение |
|---|---|
| `cli.py` | чтение одного сообщения |
| `compare_cli.py` | сравнение пар Kafka + Oracle, отчёты HTML/JSON/Excel |
| `bootstrap.py` | подключает локальные библиотеки |
| `vendor/wheels/` | готовые wheel под cp311 |
| `pack_for_email.py` | свернуть пакет в `.bin` / `.txt` |
| `unpack_from_email.py` | развернуть пакет обратно |
| `fetch_wheels.py` | обновить wheels (нужен интернет) |

Логика сравнения, Avro, UUID в ключе и Oracle SCT/SOH не менялась.

## Запуск без pip

После разворота:

```bat
cd Kafka
python compare_cli.py --config compare.json
# рядом появятся compare_report.html, compare_report.json и compare_report.xlsx
python cli.py --cluster A --topic T --key UUID --from-end 50000
```

`bootstrap.py` сам добавляет `vendor/site-packages` в `sys.path`. Если каталога ещё нет, wheels из `vendor/wheels` распаковываются автоматически.

## Почта: бинарный пакет и обратный разворот

На машине с каталогом Kafka:

```bash
python pack_for_email.py --chunk-mb 15
```

В `dist-mail/` появятся:

- `kafka-mail.bin` или `kafka-mail-part000.bin` … — бинарный пакет
- `kafka-mail.txt` / `kafka-mail-part*.txt` — тот же пакет в base64
- `unpack_from_email.txt` — распаковщик

Если почта пропускает бинарные вложения, отправьте `.bin`. Если режет `.bin` / `.py` / `.whl` и файлы с `#!` в первой строке — отправьте только `.txt`.

На рабочей машине:

```bat
python unpack_from_email.txt kafka-mail.bin
python unpack_from_email.txt kafka-mail.txt
python unpack_from_email.txt kafka-mail-part000.txt kafka-mail-part001.txt
```

Распаковщик проверяет sha256, достаёт каталог `Kafka`, разворачивает wheels в рабочие пакеты и проверяет `import kafka, fastavro, cryptography, oracledb, openpyxl`.

Excel: каждый объект (`pairs[]`) — отдельный лист. Имя листа = 3-я часть `right_topic` (`customer_form`). Вверху листа колонки Таблица / Микросервис / Тракт, ниже — то же сравнение, что в HTML.

## Обновить библиотеки

Только там, где есть интернет и pip:

```bash
python fetch_wheels.py
```

Нужны wheels для **CPython 3.11**, Windows x64 и Linux x86_64.
