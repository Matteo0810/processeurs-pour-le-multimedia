"""Depuis la racine du projet sur Barn-e-02, python3 compte_rendu/barn.py."""
import csv
from pathlib import Path
from statistics import median

import argparse
root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description="Calcul des médianes sur 100 mesures par image.")
parser.add_argument('--runs', type=Path, default=root.parent/'results/rapport-python')
parser.add_argument('--output', type=Path, default=root/'barn.csv')
args = parser.parse_args()
runs = args.runs
threads = [1, 2, 4, 8, 16, 32]

def measurement(folder, image, variant, field='time_ms'):
    with (runs/folder/'results.csv').open() as f:
        samples = [float(r[field]) for r in csv.DictReader(f)
                   if r['image'] == image+'.pgm' and r['implementation'] == variant]
    if len(samples) != 100:
        raise ValueError((folder, image, variant, len(samples)))
    return median(samples)

rows = []
for image in ['image1','MontagneFoncee','Ordi-1970','stavrovouni']:
    row = [image]
    row.extend(measurement('cpu',image,'code_'+v)
               for v in ['sequentiel','avx_short','avx_int','avx_char'])
    row.extend(measurement(f'omp{n}',image,'code_openmp') for n in threads)
    row.append(measurement('hybride16',image,'code_avx_openmp'))
    row.extend(measurement('',image,'CUDA total',k) for k in ['time_ms','kernel_ms'])
    rows.append(row)
with args.output.open('w',newline='') as f:
    writer = csv.writer(f)
    writer.writerow(['image','seq','short','int','char',*[f'omp{n}' for n in threads],'hybride16','cuda','kernel'])
    writer.writerows(rows)
