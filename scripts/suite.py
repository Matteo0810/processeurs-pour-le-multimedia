"""Suite lancée depuis bench.sh après compilation."""
import argparse
import csv
import os
from pathlib import Path
import re
import shutil
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

import matplotlib.pyplot as plt

parser = argparse.ArgumentParser()
parser.add_argument("machine", choices=["mac", "x86", "cuda"])
parser.add_argument("iterations", type=int)
parser.add_argument("output", type=Path)
parser.add_argument("images", nargs="+")
parser.add_argument("--threads", nargs="*", type=int, default=[])
parser.add_argument('--replay', type=Path, help='CSV des mesures CUDA à retracer')
args = parser.parse_args()
args.output.mkdir(parents=True, exist_ok=True)

avx = {f"AVX {kind}": (f"avx_{kind}", None) for kind in ("short", "int", "char")}
programs = {"Séquentiel": ("sequentiel", None)}
if args.machine == "x86":
    programs.update(avx)
for n in (args.threads or []):
    programs[f"OpenMP ×{n}"] = ("openmp", n)
if args.machine == "cuda":
    programs = {"CUDA total": ("cuda", None)}

times = {label: [] for label in programs}
if args.machine == "cuda":
    times["Kernel seul"] = []


def measure(image, program, threads):
    env = os.environ.copy()
    if threads:
        env["OMP_NUM_THREADS"] = str(threads)
    output = subprocess.check_output(
        [f"build/code_{program}", str(image)], env=env, text=True
    )
    total = re.search(r"Temps de calcul\s+([\d.]+) s\b", output)
    if not total:
        raise ValueError(output)
    values = [float(total[1]) * 1000]
    if program == "cuda":
        values.append(float(re.search(r"Temps du kernel GPU ([\d.]+) ms", output)[1]))
    return values


if args.replay:
    if args.machine != 'cuda':
        parser.error('--replay est prévu pour les relevés CUDA')
    with args.replay.open() as f:
        rows = list(csv.DictReader(f))
    for name in args.images:
        samples = [row for row in rows if row['image'] == name]
        if len(samples) != args.iterations:
            parser.error(f'Nombre de mesures incorrect pour {name}')
        times['CUDA total'].append(median(float(row['time_ms']) for row in samples))
        times['Kernel seul'].append(median(float(row['kernel_ms']) for row in samples))
else:
    with TemporaryDirectory() as tmp, (args.output / "results.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["image", "implementation", "iteration", "time_ms", "kernel_ms"])
        for name in args.images:
            image = Path(tmp) / name
            shutil.copyfile(Path("img") / name, image)
            for label, (program, threads) in programs.items():
                print(name, label, flush=True)
                samples = []
                for i in range(args.iterations):
                    values = measure(image, program, threads)
                    samples.append(values)
                    writer.writerow([name, label, i + 1, *values, *([] if program == "cuda" else [""])])
                times[label].append(median(row[0] for row in samples))
                if program == "cuda":
                    times["Kernel seul"].append(median(row[1] for row in samples))
                file.flush()

with (args.output / "summary.csv").open("w", newline="") as file:
    writer = csv.writer(file)
    writer.writerow(["image", "implementation", "median_ms", "speedup_vs_seq"])
    for i, name in enumerate(args.images):
        for label, series in times.items():
            speedup = ""
            if "Séquentiel" in times and series[i]:
                speedup = times["Séquentiel"][i] / series[i]
            writer.writerow([name, label, series[i], speedup])


def plot(filename, labels):
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), layout="constrained")
    for i, ax in enumerate(axes.flat):
        for j, label in enumerate(labels):
            ax.barh(j, times[label][i], color=f"C{j % 10}")
        ax.set_yticks(range(len(labels)), labels)
        ax.invert_yaxis()
        ax.set_title(args.images[i])
        ax.set_xlabel("Temps médian (ms)")
        ax.grid(axis="x", alpha=0.25)
    fig.suptitle(f"{args.machine} · {args.iterations} exécution(s) par configuration")
    fig.savefig(args.output / filename, dpi=160)
    plt.close(fig)


plot("comparaison.png", times)
if args.machine == "x86":
    plot("avx.png", avx)
