# Documentation

The written report can be found here: [Report](https://www.overleaf.com/project/6af4593cada2c998fe33b0e6).

This document explains the design decisions behind the OSU Micro-Benchmarks tests, how the reference values were derived, and the problems we ran into.
For how to run the tests see the main [README](../README.md); for what each test does see [reframe/README.md](../reframe/README.md).

## CPU Topology

The MPI process placements (`same_numa`, `cross_numa`, `cross_socket`, `inter_node`) are chosen from the CPU topology of the compute nodes.

### Aion topology

Aion nodes have two sockets with several NUMA domains per socket, so all four placements apply (rank CPU IDs 0/1, 0/16, 0/64 and one rank per node).

[![Aion CPU topology](images/aion_full_topology.svg)](images/aion_full_topology.svg)

### Iris topology

Iris nodes have one NUMA domain per socket, so `cross_numa` does not exist and its cases are skipped (rank CPU IDs 0/2 for `same_numa`, 0/1 for
`cross_socket`).

[![Iris CPU topology](images/iris_full_topology.svg)](images/iris_full_topology.svg)

## Design Decisions

### Separate ReFrame partitions for Broadwell and Skylake

The Iris Slurm `batch` partition mixes Broadwell and Skylake nodes. To keep their results apart, `reframe/config/iris.py` defines one ReFrame partition per node type: `iris:broadwell` (`--constraint=broadwell`) and `iris:skylake` (`--constraint=skylake`).
Each partition has its own reference values. The CPU placements were checked on both node types (the binding check passes on Broadwell and Skylake).

### QOS `normal`

All test jobs are submitted with `--partition=batch --qos=normal` (set in `reframe/config/aion.py` and `reframe/config/iris.py`). Without an explicit QOS, jobs run with QOS `low`, which has lower priority and can be preempted.

### Builds run on the target node type

Both build tests (generic and EasyBuild) set `build_locally = False`, so each build is submitted as a Slurm job on a node of the partition it is built for:
Broadwell binaries are built on a Broadwell node, Skylake binaries on a Skylake node.

## Reference Values

The reference values in `reframe/references.py` are generated from the measurement campaign by `analysis/analyze.py`. There is one reference per binary source, partition, placement and benchmark.

- **Outliers:** a run counts as an outlier when it is more than 25 % away from the median of all runs of the same test (same partition, benchmark and placement, all three binary sources pooled, since they use the same MPI library). Outliers stay in `all_runs.csv` and in the plots, but are left out of reference values and tolerances.
- **Value:** median of the non-outlier runs of that test and binary source.
- **Tolerance:** the larger of the per-source spread and the pooled spread (maximum relative distance from the median), rounded up to the next 5 %, plus a 5 % safety margin, and at least 10 %.
- **One-sided:** latency fails only when it is higher than value + tolerance, bandwidth only when it is lower than value - tolerance. A faster node is not a regression (e.g. aion-0292 has about 30 % higher intra-node bandwidth).

If `references.py` is missing, the tests still run and check the CPU binding, but skip the performance check.

## Results

The full numbers are in [results/csv/summary.csv](../results/csv/summary.csv) (one row per test) and [results/csv/all_runs.csv](../results/csv/all_runs.csv) (one row per run, with the nodes it ran on).

### Aion

![Aion latency](images/aion_batch_latency.png)
![Aion bandwidth](images/aion_batch_bandwidth.png)

### Iris Broadwell

![Iris Broadwell latency](images/iris_broadwell_latency.png)
![Iris Broadwell bandwidth](images/iris_broadwell_bandwidth.png)

### Iris Skylake

![Iris Skylake latency](images/iris_skylake_latency.png)
![Iris Skylake bandwidth](images/iris_skylake_bandwidth.png)

TODO: discussion of the results (trend across placements, differences between binary sources and clusters, outliers).

## Problems and Fixes

### EasyBuild binaries crashed on Broadwell (`Illegal instruction`)

EasyBuild compiles with `-march=native` by default. When the build ran on the node of the ReFrame controller (a Skylake node), the "Broadwell" binaries contained AVX-512 instructions and crashed on Broadwell with `Illegal instruction`. Fix: `build_locally = False` in both build tests, so each build runs on a node of its target partition (see [Builds run on the target node type](#builds-run-on-the-target-node-type)).

### PMIx initialization on Iris

On Iris, MPI start-up failed because of a PMIx initialization issue. All three implementations set `PMIX_MCA_gds=hash` on Iris (in `reframe/config/iris.py`) to work around it.

### Jobs preempted with QOS `low`

Jobs submitted without an explicit QOS ran with QOS `low` and could be preempted. Fix: `--qos=normal` in the partition access options (see [QOS `normal`](#qos-normal)).
