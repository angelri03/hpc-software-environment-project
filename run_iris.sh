#!/bin/bash -l
#SBATCH -J osu-campaign-iris
#SBATCH -p batch
#SBATCH --qos=normal
#SBATCH -N 1
#SBATCH -c 1
#SBATCH -t 24:00:00
#SBATCH -o campaign-iris-%x-%j.out

# Usage: sbatch run_iris.sh broadwell   OR   sbatch run_iris.sh skylake
PART=${1:-broadwell}

module load env/testing/2025a devel/ReFrame/4.8.4-GCCcore-14.2.0
cd ~/hpc-software-environment-project/reframe

reframe -C config/iris.py --system iris:$PART \
  -c osu_existing_module.py \
  -c osu_generic_compile.py \
  -c osu_easybuild_compile.py \
  -r --performance-report
