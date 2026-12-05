#!/usr/bin/env python3
"""Analyse ReFrame perflogs of the OSU latency/bandwidth campaign.

Reads every *.log under the given perflog directories (default:
reframe/perflogs and results/perflogs), and writes:

  results/csv/all_runs.csv     one row per benchmark run
  results/csv/summary.csv      median / spread / suggested tolerance per test
  reframe/references.py        reference values read by the three ReFrame tests
                               (one entry per source, partition, placement)
  docs/images/*.png            plots (only if matplotlib is installed)

Usage (from the repository root):
    python3 analysis/analyze.py
    python3 analysis/analyze.py results/perflogs      # other perflog folder

A run counts as an OUTLIER when it is more than 25 % away from the typical
value of a healthy node for the same test (same partition, benchmark and
placement, all three binary sources pooled, since they share the same MPI
library). The typical value is the median of the largest group of runs that
agree within 25 %; on a tie, the group with the better performance wins
(see healthy_center). Outliers are kept
in all_runs.csv and in the plots, but are left out when computing reference
values and tolerances. They are listed at the end so they can be discussed
(e.g. a slow node pair).

Tolerances are one-sided: a latency test fails only when it is slower than the
reference + tolerance, a bandwidth test only when it is below the reference -
tolerance. A faster node is not a regression.
"""

import datetime

import csv
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTLIER_LIMIT = 0.25      # relative distance from the healthy value
MIN_TOLERANCE = 0.10      # never suggest a tolerance below 10 %

SOURCES = {               # test name suffix -> binary source
    '': 'module',
    'Generic': 'generic',
    'EasyBuild': 'easybuild',
}
PLACEMENT_ORDER = ['same_numa', 'cross_numa', 'cross_socket', 'inter_node']
SOURCE_ORDER = ['module', 'generic', 'easybuild']


def source_of(basename):
    for prefix in ('OSULatency', 'OSUBandwidth'):
        if basename.startswith(prefix):
            return SOURCES.get(basename[len(prefix):])
    return None


def partition_of(row):
    """'aion:batch' from a ReFrame 4.11 (sysenv) or 4.8 (system, partition) row."""
    if row.get('sysenv'):
        return row['sysenv'].split('+')[0]
    return f"{row['system']}:{row['partition']}"


def read_perflog(path):
    """Yield one dict per benchmark run. Handles repeated header lines."""
    header = None
    with open(path) as f:
        for line in f:
            fields = line.rstrip('\n').split('|')
            if fields[0] == 'result':           # (new) header line
                header = fields
                continue
            if header is None or len(fields) != len(header):
                continue
            row = dict(zip(header, fields))
            metric = 'latency' if 'latency_value' in row else (
                'bandwidth' if 'bandwidth_value' in row else None)
            # ReFrame 4.11 writes 'basename'; 4.8 only the display name
            # 'OSULatency %placement=same_numa'
            basename = row.get('basename') or row.get('name', '').split(' ')[0]
            source = source_of(basename)
            if metric is None or source is None:
                continue                         # e.g. build tests
            try:
                value = float(row[f'{metric}_value'])
            except ValueError:
                continue
            yield {
                'time': row['job_completion_time'],
                'partition': partition_of(row),             # e.g. aion:batch
                'benchmark': metric,
                'unit': row[f'{metric}_unit'],
                'placement': row['placement'],
                'source': source,
                'value': value,
                'result': row['result'],
                'nodes': row.get('job_nodelist_folded') or row.get('job_nodelist', ''),
                'job_id': row.get('job_id') or row.get('jobid', ''),
            }


def load(dirs):
    runs, seen = [], set()
    for d in dirs:
        # *.log and the *.log.h0, *.log.h1 ... files ReFrame keeps when the
        # perflog format changes (e.g. after switching ReFrame versions)
        for path in sorted(Path(d).rglob('*.log*')):
            for r in read_perflog(path):
                key = (r['partition'], r['job_id'], r['benchmark'])
                if key not in seen:              # same run in two folders
                    seen.add(key)
                    runs.append(r)
    return runs


def healthy_center(values, benchmark):
    """Typical value of a healthy node for one test.

    A plain median fails when many runs land on bad nodes (e.g. half of the
    Iris Broadwell runs ran on iris-102/iris-104): it then falls between the
    good and the bad values. Instead, take the largest group of values that
    agree within OUTLIER_LIMIT; if two groups are equally large, take the one
    with better performance (higher bandwidth, lower latency), because the
    reference must describe a healthy node. Return the median of that group.
    """
    best = None
    for c in values:
        group = [v for v in values if abs(v - c) / c <= OUTLIER_LIMIT]
        med = statistics.median(group)
        better = med if benchmark == 'bandwidth' else -med
        score = (len(group), better)
        if best is None or score > best[0]:
            best = (score, med)
    return best[1]


def summarise(runs):
    # Outliers are judged against ALL sources of the same test pooled
    # together: the three binary sources use the same MPI and perform the
    # same, and the pooled group has enough runs for a robust median.
    pooled = defaultdict(list)
    for r in runs:
        pooled[(r['partition'], r['benchmark'], r['placement'])].append(r)
    pooled_spread = {}
    for key, rs in pooled.items():
        med = healthy_center([r['value'] for r in rs], key[1])
        for r in rs:
            r['outlier'] = abs(r['value'] - med) / med > OUTLIER_LIMIT
        # Normal run-to-run variation of this test, from the non-outlier runs
        # of all sources together (more runs -> more reliable than per source).
        good = [r['value'] for r in rs if not r['outlier']]
        if good:
            gmed = statistics.median(good)
            pooled_spread[key] = max(abs(v - gmed) / gmed for v in good)

    groups = defaultdict(list)
    for r in runs:
        groups[(r['partition'], r['benchmark'], r['placement'],
                r['source'])].append(r)

    summary = []
    for key, rs in groups.items():
        values = [r['value'] for r in rs]
        good = [r['value'] for r in rs if not r['outlier']] or values
        ref = statistics.median(good)
        # reference value per source, tolerance from the larger of the
        # per-source spread and the pooled spread of this test
        spread = max(max(abs(v - ref) / ref for v in good),
                     pooled_spread.get(key[:3], 0.0))
        # round the spread up to the next 5 %, plus a 5 % safety margin
        tol = max(MIN_TOLERANCE, math.ceil(spread * 20) / 20 + 0.05)
        summary.append({
            'partition': key[0], 'benchmark': key[1], 'placement': key[2],
            'source': key[3], 'unit': rs[0]['unit'],
            'runs': len(values), 'outliers': len(values) - len(good),
            'reference': round(ref, 2),
            'min': min(good), 'max': max(good),
            'cv_percent': round(100 * statistics.pstdev(good) / ref, 2),
            'max_dev_percent': round(100 * spread, 1),
            'tolerance': round(tol, 2),
        })
    summary.sort(key=lambda s: (
        s['partition'], s['benchmark'],
        PLACEMENT_ORDER.index(s['placement'])
        if s['placement'] in PLACEMENT_ORDER else 99,
        SOURCE_ORDER.index(s['source'])))
    return summary


def write_csv(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)


def write_references(path, summary):
    """Write reframe/references.py, the file the ReFrame tests read.

    REFERENCES[source][partition][placement][benchmark] = (value, lower, upper)
    with one-sided tolerances: latency (value, None, +tol),
    bandwidth (value, -tol, None).
    """
    refs = defaultdict(lambda: defaultdict(lambda: defaultdict(dict)))
    for s in summary:
        tol = s['tolerance']
        bound = (None, tol) if s['benchmark'] == 'latency' else (-tol, None)
        refs[s['source']][s['partition']][s['placement']][s['benchmark']] = (
            s['reference'], *bound, s['runs'])

    today = datetime.date.today().isoformat()
    lines = [
        '"""Reference values for the OSU tests: GENERATED, do not edit by hand.',
        '',
        f'Generated by analysis/analyze.py on {today}. To update them, run more',
        'campaigns and rerun:  python3 analysis/analyze.py',
        '',
        'REFERENCES[source][partition][placement][benchmark] = (value, lower, upper)',
        '  value: median of the non-outlier runs',
        '  latency:   (value, None, +tol)  fails only when slower',
        '  bandwidth: (value, -tol, None)  fails only when lower',
        'The comment after each entry gives the number of runs it is based on.',
        '"""',
        '',
        'REFERENCES = {',
    ]
    for src in SOURCE_ORDER:
        if src not in refs:
            continue
        lines.append(f'    "{src}": {{')
        for part in sorted(refs[src]):
            lines.append(f'        "{part}": {{')
            for pl in PLACEMENT_ORDER:
                if pl not in refs[src][part]:
                    continue
                lines.append(f'            "{pl}": {{')
                for bench in ('latency', 'bandwidth'):
                    if bench in refs[src][part][pl]:
                        val, lo, hi, n = refs[src][part][pl][bench]
                        lines.append(f'                "{bench}": ({val}, {lo}, {hi}),'
                                     f'  # {n} runs')
                lines.append('            },')
            lines.append('        },')
        lines.append('    },')
    lines.append('}')
    path.write_text('\n'.join(lines) + '\n')


def plot(runs, summary, outdir):
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError:
        print('matplotlib not installed: skipping plots '
              '(pip install matplotlib)')
        return []

    outdir.mkdir(parents=True, exist_ok=True)
    colors = {'module': '#4C72B0', 'generic': '#DD8452',
              'easybuild': '#55A868'}
    written = []
    for part in sorted({s['partition'] for s in summary}):
        for bench in ('latency', 'bandwidth'):
            rows = [s for s in summary
                    if s['partition'] == part and s['benchmark'] == bench]
            if not rows:
                continue
            placements = [p for p in PLACEMENT_ORDER
                          if any(s['placement'] == p for s in rows)]
            fig, ax = plt.subplots(figsize=(9, 4.5))
            width = 0.26
            for i, src in enumerate(SOURCE_ORDER):
                xs, ys = [], []
                for j, pl in enumerate(placements):
                    s = next((s for s in rows if s['placement'] == pl
                              and s['source'] == src), None)
                    if s:
                        xs.append(j + (i - 1) * width)
                        ys.append(s['reference'])
                if not xs:
                    continue                     # no data for this source
                ax.bar(xs, ys, width, color=colors[src], alpha=0.8,
                       label=src)
                # every individual run as a dot, outliers as red crosses
                for j, pl in enumerate(placements):
                    pts = [r for r in runs if r['partition'] == part
                           and r['benchmark'] == bench
                           and r['placement'] == pl and r['source'] == src]
                    x = j + (i - 1) * width
                    ok = [r['value'] for r in pts if not r['outlier']]
                    bad = [r['value'] for r in pts if r['outlier']]
                    ax.scatter([x] * len(ok), ok, s=12, color='black',
                               zorder=3)
                    ax.scatter([x] * len(bad), bad, s=40, marker='x',
                               color='red', zorder=4)
            unit = rows[0]['unit']
            ax.set_xticks(range(len(placements)))
            ax.set_xticklabels([p.replace('_', ' ') for p in placements])
            ax.set_ylabel(f'{bench} ({unit})')
            better = 'lower is better' if bench == 'latency' \
                else 'higher is better'
            ax.set_title(f'{part}: osu_{"latency" if bench == "latency" else "bw"}'
                         f' ({better}); bars = median, dots = runs, '
                         'x = outlier', fontsize=10)
            ax.legend(title='binary source', loc='upper left',
                      bbox_to_anchor=(1.01, 1))
            ax.grid(axis='y', alpha=0.3)
            fig.tight_layout()
            out = outdir / f'{part.replace(":", "_")}_{bench}.png'
            fig.savefig(out, dpi=150)
            plt.close(fig)
            written.append(out)
    return written


def main():
    dirs = [Path(a) for a in sys.argv[1:]] or [
        ROOT / 'reframe' / 'perflogs', ROOT / 'results' / 'perflogs']
    dirs = [d for d in dirs if d.is_dir()]
    runs = load(dirs)
    if not runs:
        sys.exit(f'No benchmark results found in: {", ".join(map(str, dirs))}')

    summary = summarise(runs)
    csv_dir = ROOT / 'results' / 'csv'
    write_csv(csv_dir / 'all_runs.csv', runs,
              ['time', 'partition', 'benchmark', 'placement', 'source',
               'value', 'unit', 'result', 'outlier', 'nodes', 'job_id'])
    write_csv(csv_dir / 'summary.csv', summary, list(summary[0]))
    write_references(ROOT / 'reframe' / 'references.py', summary)
    figures = plot(runs, summary, ROOT / 'docs' / 'images')

    # ---- console report ----
    print(f'{len(runs)} benchmark runs read from {len(dirs)} folder(s)\n')
    print(f'{"partition":15} {"bench":9} {"placement":12} {"source":9} '
          f'{"runs":>4} {"median":>9} {"unit":5} {"maxdev%":>7} {"tol":>5}')
    for s in summary:
        print(f'{s["partition"]:15} {s["benchmark"]:9} {s["placement"]:12} '
              f'{s["source"]:9} {s["runs"]:>4} {s["reference"]:>9} '
              f'{s["unit"]:5} {s["max_dev_percent"]:>7} '
              f'{int(s["tolerance"] * 100):>4}%')

    outliers = [r for r in runs if r['outlier']]
    print(f'\n{len(outliers)} outlier run(s) (> {int(OUTLIER_LIMIT * 100)} % '
          'from the healthy value, excluded from the references):')
    for r in outliers:
        print(f'  {r["time"]}  {r["partition"]:15} {r["benchmark"]:9} '
              f'{r["placement"]:12} {r["source"]:9} {r["value"]:>9} '
              f'{r["unit"]:5} nodes={r["nodes"]}')

    print(f'\nWrote {csv_dir / "all_runs.csv"}, {csv_dir / "summary.csv"}, '
          f'{ROOT / "reframe" / "references.py"}')
    for f in figures:
        print(f'Wrote {f}')


if __name__ == '__main__':
    main()
