"""Which stored row each row of a newly uploaded file is, so decisions stay with their row.

Rows alike in ticker, direction, date, shares and price are told apart by what they say.
If that cannot be done for certain, nothing is carried over, and the user is told.
"""


def _said(data):
    return (data["stop"], data["setup"], data["note"])


def assign(held, rows):
    """([(row, stored record or None, new key)], warnings).

    `held` are the stored records, `rows` pairs of a row's name and its content as stored.
    """
    old, new, warnings = {}, {}, []
    for record in sorted(held, key=lambda r: (r.number, r.key)):
        old.setdefault(record.data["key"], []).append(record)
    for row, data in rows:
        new.setdefault(data["key"], []).append((row, data))
    used = {record.key for record in held}
    found = []
    for name, same in new.items():
        records = list(old.get(name, []))
        left = []
        for row, data in same:
            record = next((r for r in records if _said(r.data) == _said(data)), None)
            if record:
                records.remove(record)
                found.append((row, record, record.key))
            else:
                left.append((row, data))
        if len(left) == 1 and len(records) == 1:
            found.append((left[0][0], records[0], records[0].key))
            continue
        if left and any(r.decision for r in records):
            numbers = ", ".join(str(row.number) for row, _ in left)
            warnings.append(
                f"Rows {numbers} look like others and have changed, so your links and skips "
                "for them were not carried over."
            )
        place = 1
        for row, _ in left:
            key = name
            while key in used:
                place += 1
                key = f"{name}|{place}"
            used.add(key)
            found.append((row, None, key))
    return found, warnings
