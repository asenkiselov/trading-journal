"""Throwaway check: list what a Flex report contains. Prints names and counts, never values.

Usage: python3 inspect_report.py report.xml [second_download.xml]
"""

import sys
import xml.etree.ElementTree as ET


def summarise(xml_text):
    summary = {}
    for element in ET.fromstring(xml_text).iter():
        entry = summary.setdefault(element.tag, {"count": 0, "fields": {}})
        entry["count"] += 1
        for name, value in element.attrib.items():
            entry["fields"][name] = entry["fields"].get(name, 0) + (1 if value.strip() else 0)
    return summary


def render(summary):
    lines = []
    for tag, entry in summary.items():
        lines.append(f"{tag}: {entry['count']}")
        lines += [
            f"    {name}  filled {filled}/{entry['count']}"
            for name, filled in sorted(entry["fields"].items())
        ]
    return "\n".join(lines)


def _execution_ids(xml_text):
    return sorted(t.get("ibExecID", "") for t in ET.fromstring(xml_text).iter("Trade"))


def same_executions(first, second):
    ids = _execution_ids(first)
    return bool(ids) and all(ids) and len(set(ids)) == len(ids) and ids == _execution_ids(second)


def main(argv):
    texts = [open(path, encoding="utf-8").read() for path in argv]
    print(render(summarise(texts[0])))
    if len(texts) > 1:
        print(
            "Execution IDs present, unique and identical in both downloads:",
            "yes" if same_executions(*texts[:2]) else "no",
        )


if __name__ == "__main__":
    main(sys.argv[1:])
