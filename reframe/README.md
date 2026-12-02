# HPC Software Environment — OSU Micro-Benchmarks

ReFrame tests for OSU Micro-Benchmarks (OMB) 7.5 on the ULHPC Aion and Iris clusters.

The **Existing Module**, **Generic Compilation**, and **EasyBuild Compilation** cases are implemented.

The only ReFrame configuration is in `reframe/config/`: use `config/aion.py` on Aion and `config/iris.py` on Iris.

## Directory Structure

```text
hpc-software-environment-project/
├── run_aion.sh                  # batch script: all tests on Aion
├── run_iris.sh                  # batch script: all tests on one Iris node type
├── analysis/analyze.py          # perflogs -> tables, plots, reference values
├── docs/images/                 # Aion and Iris CPU topology diagrams
└── reframe/
    ├── README.md               # ReFrame test documentation
    ├── config/
    │   ├── aion.py              # ReFrame configuration for Aion
    │   └── iris.py              # ReFrame configuration for Iris
    ├── easyconfigs/
    │   └── OSU-Micro-Benchmarks-7.5-foss-2025a-project.eb
    │                           # Build OMB 7.5 with foss/2025a; use the -project version suffix
    ├── scripts/
    │   └── prepare_omb.py       # Download, verify, cache, and extract OMB sources
    ├── src/                     # OSU source archive cache for generic compile (created automatically)
    ├── osu_existing_module.py   # OMB tests using the existing module
    ├── osu_generic_compile.py   # Build OMB from source
    └── osu_easybuild_compile.py # Build OMB with EasyBuild
```

## Prerequisites

- All three cases use the `env/testing/2025a` software set and ReFrame from the
  cluster module `devel/ReFrame/4.8.4-GCCcore-14.2.0` (no installation needed).
  Lmod is not available on the login nodes, so ReFrame must run inside a Slurm
  job: use the batch scripts `run_aion.sh` / `run_iris.sh` in the repository
  root, or an interactive allocation (`salloc`).
- All test jobs are submitted with `--partition=batch --qos=normal`
  (set in `config/aion.py` and `config/iris.py`). Without an explicit QOS, jobs
  run with QOS `low`, which has lower priority and can be preempted.
- Existing-module tests load
  `perf/OSU-Micro-Benchmarks/7.5-gompi-2025a`.
- For generic compilation,
  `toolchain/foss/2025a` is used, and write access to `reframe/src/` and network access
  from the build host when the source archive is missing or fails verification.
- EasyBuild compilation requires `tools/EasyBuild` and write access
  to the ReFrame staging directory, with network access for missing sources or
  dependencies. It uses a project-local EasyConfig with `toolchain/foss/2025a`.
- The Iris Slurm `batch` partition mixes Broadwell and Skylake nodes.
  `config/iris.py` defines one ReFrame partition per node type, `iris:broadwell` (`--constraint=broadwell`) and `iris:skylake` (`--constraint=skylake`), so their results are never mixed.
  The Iris CPU placements were checked on both node types (the binding check
  passes on Broadwell and Skylake).

## Usage

The tests use ReFrame and Slurm to run `osu_latency` and `osu_bw` with different MPI process placements.

The easiest way to run everything is the batch scripts in the repository root
(see the main [README](../README.md)):

```bash
sbatch run_aion.sh                                   # on Aion
sbatch -J iris-broadwell run_iris.sh broadwell       # on Iris
sbatch -J iris-skylake   run_iris.sh skylake         # on Iris
```

To run single test files by hand, start an interactive allocation, load
ReFrame and enter the test directory:

```bash
salloc -p batch --qos=normal -N 1 -t 2:00:00
module load env/testing/2025a devel/ReFrame/4.8.4-GCCcore-14.2.0
cd ~/hpc-software-environment-project/reframe
```

**Aion:**

```bash
reframe -C config/aion.py -c osu_existing_module.py -r -v
```

**Iris:**

```bash
reframe -C config/iris.py --system iris:broadwell -c osu_existing_module.py -r -v
reframe -C config/iris.py --system iris:skylake   -c osu_existing_module.py -r -v
```

On Iris, `--system` selects the node type. Without it, ReFrame runs the tests on both partitions separately. The same applies to the commands below.

To list the available tests without executing them, replace `-r -v` with `-l`.

**Generic compilation:**

```bash
# Aion
reframe -C config/aion.py -c osu_generic_compile.py -r -v

# Iris
reframe -C config/iris.py --system iris:broadwell -c osu_generic_compile.py -r -v
```

This case builds OMB 7.5 once per system partition using `toolchain/foss/2025a`
and reuses the build for the latency and bandwidth tests through ReFrame
dependencies. The source archive is verified with SHA-256 and cached as
`reframe/src/osu-micro-benchmarks-7.5.tar.gz`. A missing or invalid archive is
downloaded automatically. Each build extracts a fresh source tree into its
staging directory and installs the binaries under that directory's `osu/` prefix.

**EasyBuild compilation:**

```bash
# Aion
reframe -C config/aion.py -c osu_easybuild_compile.py -r -v

# Iris
reframe -C config/iris.py --system iris:broadwell -c osu_easybuild_compile.py -r -v
```

This case builds OMB 7.5 once per system partition using the project-local
EasyConfig in `reframe/easyconfigs/`. EasyBuild uses `--robot --rebuild` and
eight parallel build jobs. Installation, build files, and downloaded sources
are kept under the shared build test's staging directory in `eb/`, `eb-build/`,
and `eb-sources/`, respectively. The latency and bandwidth tests reuse the
installed binaries through ReFrame dependencies.

The script uses `OSU-Micro-Benchmarks-7.5-foss-2025a-project.eb` (its
`EASYCONFIG` value). The EasyConfig's `versionsuffix = '-project'` sets the
installation version to `7.5-foss-2025a-project` independently of its filename.

**Where the builds run:** both build tests set `build_locally = False`, so each
build is submitted as a Slurm job on a node of the partition it is built for
(Broadwell binaries on a Broadwell node, Skylake binaries on a Skylake node).
EasyBuild compiles with `-march=native` by default; when the build ran on the
node of the ReFrame controller (a Skylake node), the "Broadwell" binaries
contained AVX-512 instructions and crashed on Broadwell with
`Illegal instruction`.

ReFrame automatically handles Slurm job submission, CPU binding verification, benchmark execution, and performance extraction.

With the default ReFrame paths and the working directory shown above, staging
files and saved outputs are stored in `reframe/stage/` and `reframe/output/`.
These folders, `reframe/perflogs/`, and the source cache `reframe/src/` are
ignored by Git.

## Test Procedure

**Existing Module (`osu_existing_module.py`):** ReFrame loads the prebuilt
OMB 7.5 module and submits a Slurm job for each benchmark and process placement.
Each job verifies the two ranks' CPU bindings, then runs the module-provided
`osu_latency` or `osu_bw` executable.

**Generic Compilation (`osu_generic_compile.py`):** The `OMBGenericBuild` test
loads the foss toolchain, verifies or downloads the cached source archive, and
extracts it into a fresh staging directory. It runs `./configure` with `mpicc`
and `mpicxx`, builds with `make -j 8`, and installs with `make install` into
the staging directory's `osu/` prefix. The dependent benchmark tests reuse
these binaries and follow the same Slurm allocation and binding checks as the
existing-module tests.

**EasyBuild Compilation (`osu_easybuild_compile.py`):** The `OMBEasyBuildBuild`
test loads `env/testing/2025a` and `tools/EasyBuild`, stages the project-local
EasyConfig, and builds and installs OMB with EasyBuild. The build checks that
both benchmark executables exist. The dependent benchmark tests load
`toolchain/foss/2025a` and run those executables from
`eb/software/OSU-Micro-Benchmarks/7.5-foss-2025a-project/` under the build stage,
using the same placement, binding, sanity, and performance checks as the other
cases.

All three implementations run the following measurements for each applicable placement:

- **Latency (`OSULatency` / `OSULatencyGeneric` / `OSULatencyEasyBuild`):** Run
  `osu_latency -m 8192:8192` with two MPI ranks and extract the 8,192-byte
  result in microseconds.
- **Bandwidth (`OSUBandwidth` / `OSUBandwidthGeneric` / `OSUBandwidthEasyBuild`):** Run
  `osu_bw -m 1048576:1048576` with two MPI ranks and extract the 1 MiB
  result in `MB/s`.

After each run, ReFrame checks the exit code, successful binding checks, expected
same-node or cross-node rank placement, and the benchmark result row. It then
compares the extracted metric against the reference for the cluster and
placement. The reference values are stored in `reframe/references.py`, one per
binary source, partition, placement and benchmark, and are shared by all three
test files. They are generated from the measurement campaign by
`analysis/analyze.py`:

- value: median of all runs of that test that are not outliers;
- tolerance: based on the measured run-to-run spread (at least 10 %);
- one-sided: latency fails only when it is higher than value + tolerance,
  bandwidth only when it is lower than value - tolerance. A faster node is not a
  regression (e.g. aion-0292 has about 30 % higher intra-node bandwidth).

If `references.py` is missing, the tests still run and check the CPU binding,
but skip the performance check.

## CPU Topology

The following diagrams show the CPU topology of Aion and Iris for reference
when interpreting the MPI process placements below. Open a diagram to view
its details at full size.

### Aion

[![Aion CPU topology](../docs/images/aion_full_topology.svg)](../docs/images/aion_full_topology.svg)

### Iris

[![Iris CPU topology](../docs/images/iris_full_topology.svg)](../docs/images/iris_full_topology.svg)

## Benchmark Coverage

All three implementations use two MPI ranks and exclusive node access.
Existing-module and generic-compilation benchmarks have a 15-minute job time
limit; EasyBuild benchmarks have a 30-minute limit. Latency is measured at 8,192 bytes in microseconds (`us`), and
bandwidth at 1,048,576 bytes in `MB/s`.

| Placement | Description | Aion CPU IDs (rank 0, rank 1) | Iris CPU IDs (rank 0, rank 1) |
| --- | --- | --- | --- |
| `same_numa` | Same node, socket, and NUMA domain | 0, 1 | 0, 2 |
| `cross_numa` | Same node and socket, different NUMA domains | 0, 16 | Skipped |
| `cross_socket` | Same node, different sockets | 0, 64 | 0, 1 |
| `inter_node` | Two nodes, one rank per node | 0 on each node | 0 on each node |

Each implementation runs eight benchmark cases on Aion and six applicable cases
on each Iris partition. Generic and EasyBuild compilation each also include a
build test per partition. Iris has one NUMA domain per socket, so its
`cross_numa` cases are automatically skipped.

Before each benchmark, a preflight step checks the CPU, socket, and NUMA binding
using the same `srun` options as the benchmark. A mismatch aborts the job. Sanity
checks also verify rank placement across hosts and the expected result row.
All three implementations set `PMIX_MCA_gds=hash` on Iris to work around a PMIx
initialization issue.

## Implementation Status

- **Existing Module:** Implemented and tested on Aion and Iris.
- **Generic Compilation:** Implemented and tested on Aion and Iris.
- **EasyBuild Compilation:** Implemented and tested on Aion and Iris.
