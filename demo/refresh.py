"""Refresh the six public M5 traces in the self-contained viewer. Python 3.9+."""
import json
import math
from pathlib import Path

def read_log(path):
    rows = []
    for line in path.read_text().splitlines():
        line = line.strip().replace("LOG: ", "LOG,", 1)
        if not line.startswith("LOG,"):
            continue
        fields = line.split(",")
        if len(fields) != 14 or fields[3] not in ("0", "1") or fields[12] not in ("0", "1"):
            raise ValueError(f"Invalid data row in {path.name}")
        t, dt, e = map(float, (fields[1], fields[2], fields[6]))
        if not all(map(math.isfinite, (t, dt, e))) or (rows and t <= rows[-1][0]):
            raise ValueError(f"Invalid time or nonfinite value in {path.name}")
        rows.append((t, dt, fields[3] == '1', e, int(fields[12])))
    if len(rows) < 2:
        raise ValueError(f"Missing log rows in {path.name}")
    return rows

def main():
    here = Path(__file__).resolve().parent
    folder = here.parent / 'results' / 'M5'
    bundles = {}
    for mode in ('off', 'on'):
        for run in (1, 2, 3):
            rows = read_log(folder / f'b6-stab-{mode}-{run}.txt')
            if not any(row[2] and row[0]-rows[0][0] >= 5 for row in rows):
                raise ValueError('The viewer needs valid observations beyond five seconds.')
            bundles[mode + str(run)] = [
                [int(round((t-rows[0][0])*1000)), e if fresh else None, clamp, dt]
                for t, dt, fresh, e, clamp in rows
            ]
    viewer = here / 'Bench_Review.html'
    before, tail = viewer.read_text(encoding='utf-8').split('const logs=', 1)
    _, after = tail.split(';', 1)
    new_logs = json.dumps(bundles, allow_nan=False, separators=(',', ':'))
    viewer.write_text(before + 'const logs=' + new_logs + ';' + after, encoding='utf-8')


if __name__ == '__main__':
    main()
