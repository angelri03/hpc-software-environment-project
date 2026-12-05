#!/bin/bash -l
#SBATCH -J osu-campaign
#SBATCH -p batch
#SBATCH --qos=normal
#SBATCH -N 1
#SBATCH -c 1
#SBATCH -t 6:00:00
#SBATCH -o campaign-%j.out

module load env/testing/2025a devel/ReFrame/4.8.4-GCCcore-14.2.0
# Run from the repository folder the job was submitted from
# (submit with "sbatch run_X.sh" from the repository root).
REPO="${SLURM_SUBMIT_DIR:-$(pwd)}"
if [ ! -f "$REPO/reframe/config/aion.py" ]; then
  echo "Error: submit this script from the repository root (cd hpc-software-environment-project)" >&2
  exit 1
fi
cd "$REPO/reframe"

reframe -C config/aion.py \
  -c osu_existing_module.py \
  -c osu_generic_compile.py \
  -c osu_easybuild_compile.py \
  -r --performance-report
