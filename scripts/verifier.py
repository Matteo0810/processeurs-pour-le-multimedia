"""Contrôle indépendant des mesures archivées et des graphiques du rapport."""
import csv
import hashlib
import math
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / 'compte_rendu/figures/comparatifs'
FIGURES = ('comparaison', 'avx', 'openmp', 'cuda', 'mac', 'dispersion', 'hybride')


def require(ok, message):
    if not ok:
        raise SystemExit('Échec : ' + message)


def verify_inputs():
    manifest = ROOT/'compte_rendu/mesures.sha256'
    paths = set()
    for line in manifest.read_text(encoding='utf-8').splitlines():
        digest, name = line.split('  ', 1)
        path = ROOT/name
        require(path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest,
                f'fichier absent ou modifié : {name}')
        paths.add(name)
    require(len(paths) >= 19, 'inventaire incomplet')


def check_stats(folder):
    with (folder/'statistiques.csv').open(encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    require(len(rows) == 76, '76 séries attendues, dont quatre séries kernel')
    data = {(r['machine'], r['image'], r['version']):r for r in rows}
    require(len(data) == 76, 'série en double')
    total = 0
    for (machine, image, variant), r in data.items():
        require(int(r['n']) == 100, '100 essais attendus par configuration')
        mac = machine == 'Mac M4 Pro'
        source = ROOT/'results'/('rapport-mac' if mac else 'rapport-python')
        if variant == 'AVX + OMP 16':
            source /= 'hybride16'
            impl = 'code_avx_openmp'
        elif variant.startswith('OMP '):
            source /= 'omp'+variant.split()[1]
            impl = 'code_openmp'
        elif variant in ('Kernel seul', 'CUDA total'):
            impl = 'CUDA total'
        else:
            source /= 'omp1' if mac else 'cpu'
            impl = 'code_sequentiel' if variant == 'Séquentiel' else 'code_avx_'+variant.split()[1]
        field = 'kernel_ms' if variant == 'Kernel seul' else 'time_ms'
        with (source/'results.csv').open(encoding='utf-8') as f:
            values = [float(x[field]) for x in csv.DictReader(f)
                      if x['image'] == image+'.pgm' and x['implementation'] == impl]
        require(len(values) == 100, f'{machine} / {image} / {variant}')
        values.sort()
        expected = dict(mediane_ms=statistics.median(values), moyenne_ms=statistics.mean(values),
                        ecart_type_ms=statistics.stdev(values), ic95_inf_ms=values[39],
                        ic95_sup_ms=values[60])
        if field == 'time_ms':
            total += len(values)
            seq = data[machine, image, 'Séquentiel']
            expected['gain_median'] = float(seq['mediane_ms']) / expected['mediane_ms']
        for key, value in expected.items():
            require(math.isclose(float(r[key]), value, rel_tol=1e-10, abs_tol=1e-12),
                    f'{machine} / {image} / {variant} / {key}')
    require(total == 7200, '7 200 essais attendus')


def main():
    verify_inputs()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        subprocess.run([sys.executable, 'scripts/benchmark.py', '--rapport', '-o', tmp],
                       cwd=ROOT, check=True)
        check_stats(folder)
        check_stats(REFERENCE)
        for f in folder.glob('*.tex'):
            require(f.read_bytes() == (REFERENCE/f.name).read_bytes(), f.name)
        for stem in FIGURES:
            img = stem+'.png'
            with Image.open(folder/img) as a, Image.open(REFERENCE/img) as b:
                require(a.size == b.size and not ImageChops.difference(
                    a.convert('RGB'), b.convert('RGB')).getbbox(), f'{img} différent (vérifier les versions des bibliothèques et polices)')
            require((folder/(stem+'.pdf')).read_bytes().startswith(b'%PDF'), stem+'.pdf manquant')
            print('PNG identique pixel par pixel :', img)
        print('OK — 7 200 essais, 76 séries statistiques, sept graphiques et tableaux LaTeX.')


if __name__ == '__main__':
    main()
