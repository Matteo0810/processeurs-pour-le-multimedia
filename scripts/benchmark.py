import csv
import argparse
import subprocess
import re
import statistics
import platform
from pathlib import Path

import sys

# Même protocole et mêmes figures pour les deux points d'entrée.
if __name__ == '__main__' and any(a in sys.argv[1:] for a in ('--rapport', '--mesurer')):
    script = Path(__file__).with_name('global_benchmarking.py')
    raise SystemExit(subprocess.call([sys.executable, str(script), *sys.argv[1:]]))

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

def plot(results, output, cpu, os_name, program):
    times = [result["time"] for result in results]
    occurrences = list(range(1, len(times) + 1))
    mean = statistics.mean(times)

    # Graphique
    plt.figure(figsize=(12, 7))

    plt.plot(
        occurrences,
        times,
        color="steelblue",
        alpha=0.6,
        linewidth=1,
        marker="o",
        markersize=4,
        label="Temps mesurés"
    )

    plt.axhline(
        mean,
        color="red",
        linestyle="-",
        linewidth=2,
        label=f"Moyenne : {mean:.3f} ms"
    )

    plt.xlabel("Numéro de l'essai" + (" • OpenMP, mise en place de l’équipe incluse, sans échauffement"
                                   if program.lower() == "code openmp" else ""))
    plt.ylabel("Temps d'exécution (ms)")

    plt.suptitle(
        f"Benchmark - {len(times)} exécutions - {program}\n"
        f"CPU : {cpu} | OS : {os_name}",
        fontsize=12
    )

    plt.legend()
    plt.grid(alpha=0.3)
    plt.tight_layout(rect=[0, 0, 1, 0.92])
    plt.savefig(output / "benchmark.png", dpi=200)
    plt.close()
    return mean


parser = argparse.ArgumentParser(epilog="Comparaisons sur quatre images : --rapport pour relire les mesures, --mesurer pour les refaire. Ajouter --help au mode choisi pour ses options.")

parser.add_argument("images", nargs="*")
parser.add_argument("-n", "--iterations", type=int, default=100)
parser.add_argument("-e", "--executable", default="./build/code_sequentiel")
parser.add_argument("-o", "--output", default="results")

parser.add_argument('--replay', type=Path, help='Relire le CSV archivé sans exécuter les programmes')
parser.add_argument('--system', type=Path, help='Fichier system.txt de la machine de mesure')
args = parser.parse_args()

if args.replay:
    metadata = args.system or args.replay.with_name('system.txt')
    info = dict(line.split(' : ', 1) for line in metadata.read_text(encoding='utf-8').splitlines() if ' : ' in line)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    with args.replay.open(encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    if not rows:
        parser.error('CSV vide')
    results = [{'image': row['image'], 'time': float(row['time_ms'])} for row in rows]
    program = Path(info['Exécutable']).stem.replace('_', ' ').title()
    plot(results, output, info['Processeur'], info['OS'], program)
    print('Graphique régénéré dans', output)
    raise SystemExit(0)
if args.iterations < 1:
    parser.error('Le nombre de répétitions doit être positif.')

if not args.images:
    parser.error('Indiquer une image ou --replay')


cpu = platform.processor()

if platform.system() == "Darwin":
    cpu = subprocess.getoutput("sysctl -n machdep.cpu.brand_string")
    cores = subprocess.getoutput("sysctl -n hw.physicalcpu")
    ram = subprocess.getoutput("sysctl -n hw.memsize")
    ram = f"{int(ram) / (1024 ** 3):.2f} Go" if ram.isdigit() else "Non disponible"
    if cpu.startswith("sysctl:"):
        cpu = platform.machine()
    if not cores.isdigit():
        cores = "Non disponible"

elif platform.system() == "Linux":
    cpu = subprocess.getoutput(
        "grep -m1 'model name' /proc/cpuinfo"
    ).split(":", 1)[-1].strip()
    cores = subprocess.getoutput(
        "lscpu | grep '^Core(s) per socket:' | awk '{print $4}'"
    )
    ram = subprocess.getoutput(
        "free -h | awk '/^Mem:/ {print $2}'"
    )
else:
    cores = "Non disponible"
    ram = "Non disponible"

os_name = f"{platform.system()} {platform.release()}"
program = Path(args.executable).stem.replace("_", " ").title()

results = []

for image in args.images:
    for i in range(args.iterations):
        process = subprocess.run(
            [args.executable, image],
            capture_output=True,
            text=True,
            check=True
        )

        match = re.search(
            r"Temps de calcul\s+([\d.,]+)\s*s",
            process.stdout
        )

        if not match:
            raise RuntimeError("Temps de calcul introuvable.")

        # Conversion des secondes en millisecondes
        execution_time = float(match.group(1).replace(",", ".")) * 1000

        results.append({
            "image": Path(image).name,
            "time": execution_time
        })

output = Path(args.output)
output.mkdir(parents=True, exist_ok=True)

mean = plot(results, output, cpu, os_name, program)
times = [result["time"] for result in results]

# Export CSV
with open(output / "results.csv", "w", encoding="utf-8") as file:
    file.write("occurrence,image,time_ms\n")

    for i, result in enumerate(results, start=1):
        file.write(
            f"{i},{result['image']},{result['time']:.3f}\n"
        )

# Informations système
gcc = subprocess.getoutput("gcc --version").splitlines()[0]

specs = [
    f"OS : {os_name}",
    f"Version OS : {platform.version()}",
    f"Architecture : {platform.machine()}",
    f"Processeur : {cpu}",
    f"Cœurs : {platform.os.cpu_count() if False else __import__('os').cpu_count()}",
    f"RAM : {ram}",
    f"Compilateur : {gcc}",
    f"Python : {platform.python_version()}",
    f"Exécutable : {args.executable}",
    f"Images : {', '.join(args.images)}",
    f"Itérations par image : {args.iterations}",
    f"Nombre total d'exécutions : {len(results)}",
    f"Temps moyen : {mean:.3f} ms",
    "Options de compilation : -Wall -Wextra -O2 -std=c11",
]

(output / "system.txt").write_text(
    "\n".join(specs),
    encoding="utf-8"
)
