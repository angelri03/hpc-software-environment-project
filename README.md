# HPC Software Environment Project

ReFrame regression tests that measure MPI point-to-point **latency**
(`osu_latency`, 8 KiB) and **bandwidth** (`osu_bw`, 1 MiB) with the
OSU Micro-Benchmarks 7.5 on the ULHPC **Aion** and **Iris** clusters.
Two MPI ranks are placed on the same NUMA domain, different NUMA domains,
different sockets, and different nodes. The OSU binaries come from three
sources: the existing module, a generic source build, and an EasyBuild build.

## Group Members

- Angelica Rings
- Hai Yu
- Poonam Sartale

## Repository Structure

| Folders / files | Contents                                                              |
|-----------------|-----------------------------------------------------------------------|
| `reframe/`      | ReFrame tests, cluster configuration, and EasyConfig                  |
| `run_aion.sh`   | Batch script: runs all tests on Aion                                  |
| `run_iris.sh`   | Batch script: runs all tests on one Iris node type                    |
| `analysis/`     | Script that turns the results into tables, plots and reference values |
| `results/`      | Results we chose to keep: perflogs and CSV tables                     |
| `docs/`         | Documentation, report, CPU topology diagrams and result plots         |

## Setup

Log in to the cluster and clone the repository (any folder works; the batch
scripts use the folder they are submitted from, so always run `sbatch` from the
repository root):

```sh
git clone https://github.com/angelri03/hpc-software-environment-project.git ~/hpc-software-environment-project
cd ~/hpc-software-environment-project
```

Nothing has to be installed: ReFrame is loaded from the cluster's module
`devel/ReFrame/4.8.4-GCCcore-14.2.0` (software set `env/testing/2025a`).
Modules are not available on the login nodes, so ReFrame is always run inside
a Slurm job (batch script or interactive allocation).

## Running the Tests (recommended: batch scripts)

The batch scripts run all three binary sources (existing module, generic
build, EasyBuild build) and keep working if your SSH connection drops.

```sh
cd ~/hpc-software-environment-project

# on Aion
sbatch run_aion.sh

# on Iris: one job per node type
sbatch -J iris-broadwell run_iris.sh broadwell
sbatch -J iris-skylake   run_iris.sh skylake
```

Check progress with `squeue -u $USER`. When the job has disappeared from the
queue, look at the result summary and the performance table:

```sh
grep -E "PASSED|FAILED" campaign-*.out
tail -n 60 campaign-<jobid>.out          # Aion
tail -n 60 campaign-iris-iris-*.out      # Iris
```

Notes:

- On Aion a full run usually takes 20 min to 3 h, depending on the queue.
- On Iris the benchmark jobs need exclusive nodes and can wait many hours in
  the queue, so the Iris controller job has a 24 h time limit.
- All test jobs are submitted with `--qos=normal` (set in `reframe/config/`).

## Running the Tests Interactively

```sh
salloc -p batch --qos=normal -N 1 -t 2:00:00
cd ~/hpc-software-environment-project/reframe
module load env/testing/2025a devel/ReFrame/4.8.4-GCCcore-14.2.0

# Aion
reframe -C config/aion.py -c osu_existing_module.py -c osu_generic_compile.py -c osu_easybuild_compile.py -r --performance-report

# Iris: pick the node type
reframe -C config/iris.py --system iris:broadwell -c osu_existing_module.py -r --performance-report
reframe -C config/iris.py --system iris:skylake   -c osu_existing_module.py -r --performance-report
```

Replace `-r --performance-report` with `-l` to only list the tests.

## Results and Analysis

Every run appends its measurements to the ReFrame perflogs in
`reframe/perflogs/<system>/<partition>/`. The analysis script reads all of
them and writes a summary, reference values and plots:

```sh
srun -p batch --qos=normal -c 1 -t 0:30:00 --pty bash
cd ~/hpc-software-environment-project
module load env/testing/2025a lang/Python
python3 -m venv .venv && source .venv/bin/activate   # first time only
pip install -r requirements.txt                      # first time only (matplotlib)
python3 analysis/analyze.py
```

| Output                       | Contents                                                       |
|------------------------------|----------------------------------------------------------------|
| `results/csv/all_runs.csv`   | one row per benchmark run, including the nodes it ran on       |
| `results/csv/summary.csv`    | median, spread and suggested tolerance per test                |
| `reframe/references.py`      | reference values the tests check against (per source, partition, placement) |
| `docs/images/*.png`          | latency and bandwidth plots per cluster / node type            |

Runs that are more than 25 % away from the median of their test are reported
as outliers and left out of the reference values (for example a slow node pair).

The tests read their reference values from `reframe/references.py`. To update
them after new runs, rerun `python3 analysis/analyze.py` and commit that file.
Tolerances are one-sided: latency fails only when it is too high, bandwidth
only when it is too low.

See [reframe/README.md](reframe/README.md) for the details of the tests and
[docs/documentation.md](docs/documentation.md) for design decisions, how the
reference values are computed, the results, and problems we ran into.
