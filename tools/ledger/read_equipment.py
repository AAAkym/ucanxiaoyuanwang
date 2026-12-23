"""Read only the school, campus and paired equipment counts in the 12.23 sample."""
import json
import sys
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile


def read_equipment(path):
    with ZipFile(path) as book:
        if sum(item.file_size for item in book.infolist()) > 8_000_000:
            raise ValueError("Unexpected sample size")
        sheet, = ET.fromstring(book.read("xl/workbook.xml")).findall(".//{*}sheet")
        if sheet.get("name") != "高校台账":
            raise ValueError("Unexpected sheet")
        strings = ["".join(item.itertext()) for item in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        sheet = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))

    cells = {c.get("r"): c for c in sheet.findall(".//{*}c")}

    def value(ref):
        cell = cells[ref]
        if cell.find("{*}f") is not None:
            raise ValueError(f"Formula in sample at {ref}")
        raw = cell.findtext("{*}v")
        return strings[int(raw)] if cell.get("t") == "s" else raw

    merges = {item.get("ref") for item in sheet.findall(".//{*}mergeCell")}
    if not {"Z1:AQ1", "Z2:AG2", "AH2:AQ2"} <= merges or [
        value(ref) for ref in ("B3", "C3", "Z1", "Z2", "AH2")
    ] != ["学校", "校区名称", "校园网设备信息", "设计规划设备数量", "实际安装设备数量"]:
        raise ValueError("Equipment header mismatch")
    columns = ["Z"] + ["A" + chr(65 + i) for i in range(15)]
    labels = ["AP", "ONU", "交换机", "AC", "出口网关", "BRAS", "防火墙", "服务器"]
    for col, label in zip(columns, labels * 2, strict=True):
        if value(col + "3").removesuffix("（个）").removesuffix("维护数量") != label:
            raise ValueError(f"Unexpected equipment at {col}3")
    result = []
    seen = set()
    for row in sheet.findall(".//{*}row"):
        n = row.get("r")
        if int(n) < 4 or not row.findall("{*}c/{*}v"):
            continue
        identity = value("B" + n), value("C" + n)
        counts = [value(col + n) for col in columns]
        if not all(identity) or identity in seen or not all(v and v.isdecimal() for v in counts):
            raise ValueError(f"Invalid sample row {n}")
        seen.add(identity)
        result.append({"school": identity[0], "campus": identity[1], "counts": list(map(int, counts))})
    return result


if __name__ == "__main__":
    print(json.dumps(read_equipment(Path(sys.argv[1])), ensure_ascii=False))
