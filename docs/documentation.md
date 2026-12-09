# Documentation

The written report can be found here: [Overleaf](https://www.overleaf.com/project/6af4593cada2c998fe33b0e6/share#767543434073af06c15fbf71f8d3d19ea30c020ac0969bd9) or [PDF](/docs/report.pdf).

This document explains the design decisions behind the OSU Micro-Benchmarks tests, how the reference values were derived, and the problems we ran into.
For how to run the tests see the main [README](../README.md); for what each test does see [reframe/README.md](../reframe/README.md).

## CPU Topology

The MPI process placements (`same_numa`, `cross_numa`, `cross_socket`, `inter_node`) are chosen from the CPU topology of the compute nodes. We obtained the topology with `lstopo` from the `system/hwloc` module (diagrams below) and picked the CPU IDs of the two ranks from it. The preflight check confirms them on every run (see [CPU binding and preflight check](#cpu-binding-and-preflight-check)).

### Aion topology

Aion nodes have two AMD EPYC 7H12 sockets with 64 cores each and four NUMA domains of 16 cores per socket, so all four placements apply. Core numbering is contiguous: cores 0–15 are on NUMA node 0, 16–31 on NUMA node 1, and so on; cores 0–63 are on socket 0 and 64–127 on socket 1. This gives rank CPU IDs 0/1 (`same_numa`), 0/16 (`cross_numa`), 0/64 (`cross_socket`) and CPU 0 on each of two nodes (`inter_node`). Cores 0 and 1 also share an L3 cache (same CCX), so `same_numa` is the best case for that placement.

[![Aion CPU topology](images/aion_full_topology.svg)](images/aion_full_topology.svg)

### Iris topology

Iris regular nodes have two sockets with 14 cores each (Intel Xeon E5-2680 v4 on Broadwell, Xeon Gold 6132 on Skylake) and one NUMA domain per socket, so `cross_numa` does not exist and its cases are skipped. Unlike Aion, the OS CPU IDs alternate between the sockets: even IDs are on socket 0 and odd IDs on socket 1. CPUs 0 and 2 are therefore on the same socket (`same_numa`), and CPUs 0 and 1 are on different sockets (`cross_socket`).

[![Iris CPU topology](images/iris_full_topology.svg)](images/iris_full_topology.svg)

## Design Decisions

### Message sizes

OSU benchmarks test a range of message sizes by default. As the project specifies, each test uses a single size so that every run produces one comparable number: 8,192 bytes for `osu_latency` (`-m 8192:8192`) and 1 MiB for `osu_bw` (`-m 1048576:1048576`).

### Separate ReFrame partitions for Broadwell and Skylake

The Iris Slurm `batch` partition mixes Broadwell and Skylake nodes. To keep their results apart, `reframe/config/iris.py` defines one ReFrame partition per node type: `iris:broadwell` (`--constraint=broadwell`) and `iris:skylake` (`--constraint=skylake`).
Each partition has its own reference values. The CPU placements were checked on both node types (the binding check passes on Broadwell and Skylake).

### QOS `normal`

All test jobs are submitted with `--partition=batch --qos=normal` (set in `reframe/config/aion.py` and `reframe/config/iris.py`). Without an explicit QOS, jobs run with QOS `low`, which has lower priority and can be preempted.

### Builds run on the target node type

Both build tests (generic and EasyBuild) set `build_locally = False`, so each build is submitted as a Slurm job on a node of the partition it is built for:
Broadwell binaries are built on a Broadwell node, Skylake binaries on a Skylake node.

### CPU binding and preflight check

The two ranks are pinned with `srun --cpu-bind=map_cpu:<cpu0>,<cpu1>` (CPU IDs in [reframe/README.md](../reframe/README.md#benchmark-coverage)). A wrong binding would silently produce wrong numbers, so every benchmark job first runs a preflight check with the same `srun` options: each rank reads its allowed CPU from `/proc/self/status`, looks up its socket and NUMA node with `lscpu`, and aborts the job on a mismatch.

### Exclusive nodes

All benchmark jobs request exclusive nodes. Other jobs on the same node would compete for memory bandwidth, caches and the network adapter, so the results would depend on other users' load. The cost is long queue waits on Iris (see [Long queue waits on Iris](#long-queue-waits-on-iris)).

## Reference Values

The reference values in `reframe/references.py` are generated from the measurement campaign by `analysis/analyze.py`. There is one reference per binary source, partition, placement and benchmark.

- **Outliers:** all runs of the same test (same partition, benchmark and placement) are pooled over the three binary sources, since they use the same MPI library. The value of a healthy node is the median of the largest group of runs that agree within 25 %; if two groups are equally large, the better-performing one wins. A run counts as an outlier when it is more than 25 % away from that value. A plain median would not work: when many runs land on a faulty node (as on Iris Broadwell with iris-102 and iris-104), it falls between the good and the bad values. Outliers stay in `all_runs.csv` and in the plots, but are left out of reference values and tolerances.
- **Value:** median of the non-outlier runs of that test and binary source.
- **Tolerance:** the larger of the per-source spread and the pooled spread (maximum relative distance from the median), rounded up to the next 5 %, plus a 5 % safety margin, and at least 10 %.
- **One-sided:** latency fails only when it is higher than value + tolerance, bandwidth only when it is lower than value - tolerance. A faster node is not a regression (e.g. aion-0292 has about 30 % higher intra-node bandwidth).

If `references.py` is missing, the tests still run and check the CPU binding, but skip the performance check.

Why we expect these values to stay stable, and which changes would shift them (e.g. OpenMPI/UCX updates, InfiniBand driver or firmware changes, different compiler flags, faulty nodes), is discussed in the section *Stability of the Reference Values* of the [report](report.pdf).

## Results

The full numbers are in [results/csv/summary.csv](../results/csv/summary.csv) (one row per test) and [results/csv/all_runs.csv](../results/csv/all_runs.csv) (one row per run, with the nodes it ran on). The test ran from 27 November to 5 December 2026 and recorded 330 benchmark runs. The raw ReFrame perflogs of the campaign are in [results/perflogs/](../results/perflogs/); `python3 analysis/analyze.py results/perflogs` regenerates the CSVs, the plots and `reframe/references.py` from them.

### Aion

![Aion latency](images/aion_batch_latency.png)
![Aion bandwidth](images/aion_batch_bandwidth.png)

### Iris Broadwell

![Iris Broadwell latency](images/iris_broadwell_latency.png)
![Iris Broadwell bandwidth](images/iris_broadwell_bandwidth.png)

### Iris Skylake

![Iris Skylake latency](images/iris_skylake_latency.png)
![Iris Skylake bandwidth](images/iris_skylake_bandwidth.png)

### Summary

Median latency (µs). Ranges are the per-source references.

| Placement | Aion | Iris Broadwell | Iris Skylake |
| --- | --- | --- | --- |
| same NUMA (Iris: same socket) | 0.57 | 1.81 | 1.93 |
| cross NUMA | 2.33 | – | – |
| cross socket | 3.77 | 3.65 | 3.78 |
| inter-node | 4.2–4.3 | 3.9–4.1 | 4.5–4.6 |

Median bandwidth (MB/s)

| Placement | Aion | Iris Broadwell | Iris Skylake |
| --- | --- | --- | --- |
| same NUMA (Iris: same socket) | 14,700 | 16,400 | 20,000 |
| cross NUMA | 12,000 | – | – |
| cross socket | 9,450 | ~16,000 | ~19,900 |
| inter-node | 12,330 | 12,110 | 12,110 |

- **Placement matters more than the build.** On Aion, latency rises about sevenfold from same NUMA (0.57 µs) to inter-node (4.2–4.3 µs). The existing module, generic build and EasyBuild build give the same numbers within run-to-run noise, because all three use the same OpenMPI.
- **Iris vs. Aion.** Same-socket latency on Iris is about three times Aion's same-NUMA latency. On Iris, crossing sockets costs almost no bandwidth; on Aion it drops from 14,700 to 9,450 MB/s.
- **Inter-node bandwidth** is 12,110–12,330 MB/s on both clusters (100 Gb/s InfiniBand, i.e. 97–99 % of the 12,500 MB/s link rate) and varies by less than 0.4 %, the most stable value we measured.
- **Inter-node latency depends on the node pair.** On Aion the runs form two groups: about 3.88 µs (e.g. aion-0255/0257, aion-0179/0187, aion-0118/0128) and about 4.33 µs (e.g. aion-0039/0158, aion-0085/0212), with all three binary sources giving the same value on the same pair. We suspect the number of switch hops between the two nodes, but have not verified it. The median of 4.2–4.3 µs mixes both groups, and the 20 % tolerance covers both. Iris Skylake shows the same pattern (4.31 vs. 4.65 µs).
- **Comparison with the expected values** from the project description (Aion): intra-node latency ~2.3 µs (ours: 2.33 µs cross NUMA), inter-node latency ~3.9 µs (ours: 3.88 µs on the faster pairs, 4.33 µs on the slower), bandwidth ~12,000 MB/s (ours: 12,330 MB/s inter-node).
- **Run-to-run variation** differs by test: intra-node latency < 1 % (max 1.6 %), inter-node latency 2.5–6 % (mostly the two node-pair groups above), intra-node bandwidth up to 6 % with single runs up to 19 % off. This is why tolerances are set per test (10–25 %).
- **Limitation:** Iris has only 1–3 runs per test and binary source (exclusive jobs wait 20+ hours), against 10–11 on Aion, so its references are less certain. On Iris Broadwell many runs landed on the faulty nodes and were removed as outliers: all six EasyBuild references, five of the six module references and two generic references rest on a single healthy run, and their tolerances are the 10 % minimum rather than a measured spread.

### Faulty nodes

The tests found three slow nodes:

| Node | Test | Measured | Healthy |
| ---- | ---- | -------- | ------- |
| aion-0065 | inter-node latency / bandwidth | 7.9–9.9 µs / 4,800–6,900 MB/s | 4.2 µs / 12,330 MB/s |
| iris-102 (30 Nov) | same-socket latency / bandwidth | 4.7 µs / 7,100 MB/s | 1.8 µs / 16,400 MB/s |
| iris-104 (5 Dec) | same-socket latency / bandwidth | 4.7 µs / ~7,000 MB/s | 1.8 µs / 16,400 MB/s |

On each node, every binary source that ran there was equally slow, so the cause is the node, not the build. On iris-102 and iris-104, cross-socket results were degraded too (6.8–7.7 µs, 6,800–6,900 MB/s) and inter-node latency was 5.6 µs instead of 3.9 µs, while inter-node bandwidth was normal, which points to a problem inside the node rather than in the network.

aion-0065 and iris-102 were reported to the ULHPC team and taken out of production. iris-104 was found later and has not been reported yet.

## Problems and Fixes

### EasyBuild binaries crashed on Broadwell (`Illegal instruction`)

EasyBuild compiles with `-march=native` by default. When the build ran on the node of the ReFrame controller (a Skylake node), the "Broadwell" binaries contained AVX-512 instructions and crashed on Broadwell with `Illegal instruction`. Fix: `build_locally = False` in both build tests, so each build runs on a node of its target partition (see [Builds run on the target node type](#builds-run-on-the-target-node-type)).

### PMIx initialization on Iris

On Iris, MPI start-up failed because of a PMIx initialization issue. All three implementations set `PMIX_MCA_gds=hash` on Iris (in `reframe/config/iris.py`) to work around it.

### Jobs preempted with QOS `low`

Jobs submitted without an explicit QOS ran with QOS `low` and could be preempted. Fix: `--qos=normal` in the partition access options (see [QOS `normal`](#qos-normal)).

### Long queue waits on Iris

The benchmark jobs need exclusive nodes, and on Iris they waited more than 20 hours in the queue. The Iris controller job therefore has a 24 h time limit, and Iris has only 1–3 runs per test and binary source so far.

### Slurm database outage

A Slurm database outage stopped two runs, which were resubmitted.
