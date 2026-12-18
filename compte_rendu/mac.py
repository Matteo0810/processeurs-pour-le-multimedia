from pathlib import Path
import csv,statistics
import argparse
root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description="Calcul des médianes sur 100 mesures par image.")
parser.add_argument('--runs', type=Path, default=root.parent/'results/rapport-mac')
parser.add_argument('--output', type=Path, default=root/'mac.csv')
args = parser.parse_args()
runs = args.runs
rows = [['image','seq','omp1','omp2','omp4','omp8','omp12']]
for name in ['image1','MontagneFoncee','Ordi-1970','stavrovouni']:
    row=[name]
    for n in [0,1,2,4,8,12]:
        with (runs/f'omp{n or 1}/results.csv').open() as src:
            v=[float(r['time_ms']) for r in csv.DictReader(src) if r['image']==name+'.pgm' and r['implementation']==('code_openmp' if n else 'code_sequentiel')]
        if len(v) != 100: raise ValueError((name, n, len(v)))
        row.append(statistics.median(v))
    rows.append(row)

with args.output.open('w', newline='') as f:
    csv.writer(f).writerows(rows)
