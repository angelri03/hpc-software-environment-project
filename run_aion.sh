#!/bin/bash -l
#SBATCH -J osu-campaign
#SBATCH -p batch
#SBATCH --qos=normal
#SBATCH -N 1
#SBATCH -c 1
#SBATCH -t 6:00:00
#SBATCH -o campaign-%j.out

module load env/testing/2025a lang/Python
source ~/hpc-software-environment-project/.venv/bin/activate
cd ~/hpc-software-environment-project/reframe

reframe -C config/aion.py \
  -c osu_existing_module.py \
  -c osu_generic_compile.py \
  -c osu_easybuild_compile.py \
  -r --performance-report
