
import argparse
import csv
from statistics import mean
import subprocess
import re
import platform
import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


PROJECT_DIR = Path(__file__).resolve().parent.parent
IMPLEMENTATIONS_DIR = PROJECT_DIR / "implementations"
IMAGES_DIR = PROJECT_DIR / "img"
BUILD_DIR = PROJECT_DIR / "build"


def plot(results, output, cpu, os_name, iterations):
    averages = {
        program: mean(measurement["time"] for measurement in measurements)
        for program, measurements in results.items()
    }

    plt.figure(figsize=(14, 8))

    colors = plt.get_cmap("tab20").colors

    for index, (program, measurements) in enumerate(results.items()):
        color = colors[index % len(colors)]

        times = [
            measurement["time"]
            for measurement in measurements
        ]

        occurrences = list(range(1, len(times) + 1))


        plt.plot(
            occurrences,
            times,
            color=color,
            alpha=0.65,
            linewidth=1,
            marker="o",
            markersize=4,
            label=f"{program} (moyenne : {averages[program]:.6f} ms)"
        )

    plt.xlabel("Numéro de l'occurrence")
    plt.ylabel("Temps d'exécution (ms)")

    if "code_openmp" in results or "code_avx_openmp" in results:
        plt.xlabel("Exécution • OpenMP, première région parallèle chronométrée, sans échauffement")
    plt.title(
        f"Benchmark comparatif - {iterations} répétitions par image et par implémentation\n"
        f"CPU : {cpu} | OS : {os_name}"
    )

    plt.legend()
    plt.grid(alpha=0.3)
    plt.tight_layout()

    plt.savefig(output / "benchmark_comparatif.png", dpi=200)
    plt.close()
    return averages


def measure_campaign(output, iterations):
    """Compile puis lance le protocole local sans écraser les CSV publiés."""
    import sys
    import shutil
    import json
    from datetime import datetime
    from tempfile import TemporaryDirectory

    mac = platform.system() == 'Darwin'
    if mac and not shutil.which('gcc-12'):
        raise SystemExit('GCC 12 requis sur macOS : gcc-12 absent du PATH.')
    if not mac and (platform.system() != 'Linux' or platform.machine() != 'x86_64'
                    or 'avx' not in Path('/proc/cpuinfo').read_text().split()
                    or not shutil.which('nvcc')):
        raise SystemExit('Utiliser un Mac avec GCC 12 ou Linux x86-64 avec AVX et CUDA.')
    machine = 'mac' if mac else 'barn'
    runs = output / machine
    runs.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, MPLBACKEND='Agg', OMP_DYNAMIC='FALSE', CUDA_VISIBLE_DEVICES='0')
    compiler = 'gcc-12' if mac else 'gcc'

    env['BENCH_CC'] = compiler

    def info(*cmd):
        return subprocess.check_output(cmd, text=True, env=env).strip()

    def run(*cmd, **params):
        print('+', *cmd, flush=True)
        subprocess.run(cmd, check=True, cwd=PROJECT_DIR, env={**env, **params})

    threads = [1,2,4,8,12] if mac else [1,2,4,8,16,32]
    meta = dict(date=datetime.now().astimezone().isoformat(), host=platform.node(), os=platform.platform(),
                cpu=info('sysctl','-n','machdep.cpu.brand_string') if mac else info('lscpu'),
                compiler=info(compiler,'--version').splitlines()[0], python=platform.python_version(),
                flags='-O2 -std=c11', threads=threads, iterations=iterations, dynamic=False)
    flags = [f'CC={compiler}']
    variants = ['code_sequentiel','code_openmp']
    if mac:
        sdk = info('xcrun','--sdk','macosx','--show-sdk-path')
        flags.append(f'CPPFLAGS=-D_POSIX_C_SOURCE=200809L -isysroot {sdk} -isystem {sdk}/usr/include')
        meta['os'] = 'macOS '+info('sw_vers','-productVersion')
        meta['cores'] = int(info('sysctl','-n','hw.physicalcpu'))
        meta['ram_bytes'] = int(info('sysctl','-n','hw.memsize'))
        meta['label'] = f"{meta['host']} · {meta['cpu']} · {meta['os']} · GCC {info(compiler,'-dumpfullversion')}"
    else:
        cpu = next(l.split(':',1)[1].strip() for l in Path('/proc/cpuinfo').read_text().splitlines() if l.startswith('model name'))
        meta['nvcc'] = info('nvcc','--version')
        meta['gpu'] = info('nvidia-smi','-i','0','--query-gpu=name,driver_version','--format=csv,noheader')
        meta['label'] = f"{meta['host']} · {cpu} · Linux {platform.release()} · GCC {info(compiler,'-dumpfullversion')}"
        variants += ['code_avx_short','code_avx_int','code_avx_char']
        meta['hybrid_threads'] = 16
        run('make','-B','SRC=implementations/cuda/code_cuda.cu')
        run('make','-B',*flags,'SRC=implementations/code_avx_openmp.c')
    (runs/'machine.json').write_text(json.dumps(meta,indent=2,ensure_ascii=False),encoding='utf-8')
    for v in variants:
        run('make','-B',*flags,f'SRC=implementations/{v}.c')
    names = ['image1.pgm','MontagneFoncee.pgm','Ordi-1970.pgm','stavrovouni.pgm']
    with TemporaryDirectory() as tmp:
        images = [shutil.copy(IMAGES_DIR/name,tmp) for name in names]
        def compare(folder, programs, n):
            run(sys.executable, __file__, *images, '-n',str(iterations),'-c',*programs,'-o',runs/folder,
                OMP_NUM_THREADS=str(n))
        if not mac:
            compare('cpu',[v for v in variants if v != 'code_openmp'],1)
        for n in threads:
            compare(f'omp{n}',variants if mac and n==1 else ['code_openmp'],n)
        if not mac:
            run(sys.executable,'scripts/suite.py','cuda',str(iterations),runs,*names,'--threads')
            from check_hybrid import check_hybrid
            check_hybrid(images, BUILD_DIR, run, runs)
            compare('hybride16',['code_avx_openmp'],16)
    return machine, runs


def compare_campaigns(barn, mac, output):
    """Compare les mêmes images par nom, indépendamment de l'ordre des essais."""
    import numpy as np
    from matplotlib.colors import LinearSegmentedColormap

    names = ['image1', 'MontagneFoncee', 'Ordi-1970', 'stavrovouni']
    sizes = ['221 × 221', '640 × 480', '1 316 × 1 344', '5 177 × 2 912']
    pixels = np.array([221**2, 640*480, 1316*1344, 5177*2912])
    output.mkdir(parents=True, exist_ok=True)

    import json
    def count(root):
        path = root / 'machine.json'
        n = json.loads(path.read_text(encoding='utf-8'))['iterations'] if path.is_file() else 100
        if type(n) is not int or n < 2:
            raise ValueError(f'Effectif invalide dans {path}')
        return n

    nb, nm = count(barn), count(mac)
    def series(folder, impl, field='time_ms'):
        with (folder/'results.csv').open(encoding='utf-8') as f:
            rows = [r for r in csv.DictReader(f) if r['implementation'] == impl]
        groups = [[float(r[field]) for r in rows if r['image'] == n+'.pgm'] for n in names]
        expected = nm if folder.parent == mac else nb
        if any(len(g) != expected for g in groups) or len(rows) != 4 * expected:
            raise ValueError(f'{folder} / {impl} : {expected} mesures attendues par image')
        if 'iteration' in rows[0]:
            valid = all(sorted(int(r['iteration']) for r in rows if r['image'] == name+'.pgm') == list(range(1,expected+1)) for name in names)
        else:
            valid = sorted(int(r['occurrence']) for r in rows) == list(range(1,4*expected+1))
        if not valid:
            raise ValueError(f'Identifiants manquants ou dupliqués dans {folder} / {impl}')
        values = np.array(groups)
        if not np.all(np.isfinite(values) & (values > 0)):
            raise ValueError(f'Durée invalide dans {folder}')
        return values

    threads = [1, 2, 4, 8, 16, 32]
    apple = [1, 2, 4, 8, 12]
    cpu = [series(barn/'cpu', 'code_'+v) for v in ['sequentiel','avx_short','avx_int','avx_char']]
    omp = [series(barn/f'omp{n}', 'code_openmp') for n in threads]
    arm = [series(mac/f'omp{n}', 'code_openmp') for n in apple]
    macseq = series(mac/'omp1','code_sequentiel')
    cuda = series(barn,'CUDA total')
    kernel = series(barn,'CUDA total','kernel_ms')
    def med(x):
        return np.median(x, axis=-1)

    hybrid = series(barn/'hybride16','code_avx_openmp')
    raw = np.array(cpu + omp + [hybrid, cuda])
    times = med(raw)
    speed = times[0] / times
    labels = ['Séquentiel','AVX short','AVX int','AVX char'] + [f'OMP {n}' for n in threads] + ['AVX + OMP 16', 'CUDA total']
    def machine(folder, host, label, gpu=''):
        path = folder / 'machine.json'
        if path.exists():
            return json.loads(path.read_text(encoding='utf-8'))
        return dict(host=host, label=label, gpu=gpu)

    server = machine(barn, 'Barn-e-02', 'Barn-e-02 · 2 Xeon E5-2620 v4 · Ubuntu 22.04.5 · GCC 11.4',
                     'GTX 1080 · CUDA 11.5')
    laptop = machine(mac, 'Mac M4 Pro', 'MacBook Pro · Apple M4 Pro · macOS 26.6.2 · GCC 12.4')
    server_name = server['host']
    tables = [
        ('barn', server, labels + ['Kernel seul'], [*raw, kernel]),
        ('mac', laptop, ['Séquentiel'] + [f'OMP {n}' for n in apple], [macseq, *arm]),
    ]
    from report_tables import write_tables, median_interval
    write_tables(output, names, pixels, tables)
    with (output/'statistiques.csv').open('w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['machine','image','version','n','moyenne_ms','mediane_ms','ecart_type_ms','gain_median','q1_ms','q3_ms','ic95_inf_ms','ic95_sup_ms','cv_pct'])
        for key, metadata, versions, samples in tables:
            rows = []
            for label, values in zip(versions,samples):
                means = values.mean(axis=1)
                rows.append(' & '.join([label]+[f'{x:.4f}'.replace('.',',') for x in means])+r' \\')
                for i,name in enumerate(names):
                    gain = '' if label == 'Kernel seul' else med(samples[0][i])/med(values[i])
                    writer.writerow([metadata['host'],name,label,len(values[i]),means[i],med(values[i]),
                                     np.std(values[i],ddof=1),gain,*np.percentile(values[i],[25,75]),
                                     *median_interval(values[i]),100*np.std(values[i],ddof=1)/means[i]])
            (output/f'moyennes-{key}.tex').write_text('\n'.join(rows)+'\n\\bottomrule\n',encoding='utf-8')

    ink, teal, amber, purple, blue = '#162d45','#00786d','#c55520','#7952ac','#2864ab'
    palette = [blue, amber, purple, teal]
    plt.rcParams.update({'font.size':11, 'text.color':ink, 'axes.labelcolor':ink,
        'xtick.color':ink,'ytick.color':ink,'axes.spines.top':False,'axes.spines.right':False,
        'axes.spines.left':False,'axes.spines.bottom':False,'axes.axisbelow':True})

    def save(fig, key):
        from textwrap import fill
        params = {'avx': 'AVX 256 bits', 'openmp': 'OpenMP, 1 à 32 threads',
                  'mac': 'OpenMP, 1 à 12 ou 32 threads', 'cuda': '256 threads par bloc',
                  'hybride': 'AVX char 256 bits, OpenMP 16 threads',
                  'comparaison': 'AVX 256 bits, OpenMP et CUDA', 'dispersion': 'AVX, OpenMP et CUDA'}
        footer = server['label']
        if key in ('comparaison','cuda','dispersion'):
            footer += ' · ' + server['gpu']
        if key == 'mac':
            footer += '\n' + laptop['label']
        footer += ' · -O2 · ' + params[key] + (f' · {nb} essais' if key != 'mac' or nb == nm else f' · Linux {nb} essais, Mac {nm} essais')
        if key in ('comparaison', 'mac', 'openmp', 'dispersion', 'hybride'):
            footer += '\nOpenMP · nouveau processus par essai · mise en place de l’équipe incluse · sans échauffement'
        fig.canvas.draw()
        bounds = fig.get_tightbbox(fig.canvas.get_renderer())
        fig.text(.01, (bounds.y0-.14)/fig.get_figheight(),
                 '\n'.join(fill(line,115) for line in footer.splitlines()),
                 color='#415b70',fontsize=9.6,va='top')
        for ext in ('png','pdf'):
            fig.savefig(output/f'{key}.{ext}', dpi=190, bbox_inches='tight', pad_inches=.12,
                        metadata={'CreationDate': None, 'ModDate': None} if ext == 'pdf' else None)
        plt.close(fig)

    def grid(title, note):
        fig, ax = plt.subplots(figsize=(11.8,5.6))
        fig.subplots_adjust(left=.18,top=.81,bottom=.18,right=.985)
        fig.text(.02,.91,title,fontsize=19,weight='bold')
        fig.text(.02,.845,note,fontsize=11)
        ax.tick_params(length=0,pad=8)
        return fig, ax

    fig,ax = grid(f'Gain par rapport au séquentiel sur {server_name}',
        f'Médianes de {nb} essais par image   •   Orange : ralentissement    /    Vert : accélération    /    Cadre : meilleur temps')
    cmap = LinearSegmentedColormap.from_list('gain',['#a43d17','#ffd6b5','#f3f5f7','#a1e2d4','#006754'])
    z = np.log2(speed.T)
    ax.imshow(z, aspect='auto', vmin=-2.4, vmax=2.4, cmap=cmap)
    ax.set_yticks(range(4),[n+'\n'+s for n,s in zip(names,sizes)])
    ax.set_xticks(range(12),['Séq.','short','int','char','1','2','4','8','16','32','AVX+16','CUDA'])
    for j,title in [(2,'AVX 256 bits'),(6.5,'Threads OpenMP')]:
        ax.text(j,4.23,title,ha='center',weight='bold')
    for j in [.5,3.5,9.5,10.5]:
        ax.axvline(j,color='white',lw=3)
    for i,j in np.ndindex(z.shape):
        val = speed[j,i]
        ax.text(j,i,(f'{val:.3f}' if .99<val<1.01 and j else f'{val:.2f}').replace('.',',')+'×',
                color='white' if abs(z[i,j])>1.75 else ink,ha='center',va='center',weight='bold')
        if j==speed[:,i].argmax():
            ax.add_patch(plt.Rectangle((j-.46,i-.46),.92,.92,fill=False,ec=ink,lw=2))
    save(fig,'comparaison')

    fig,ax = grid(f'AVX et séquentiel  /  débit sur {server_name}',
        'Millions de pixels par seconde   •   Plus la barre est longue, plus le traitement est rapide')
    for j in range(4):
        y=np.arange(4)+(j-1.5)*.208
        values=pixels/times[j]/1000
        ax.barh(y,values,height=.178,color=palette[j],label=labels[j])
        for x,h in zip(values,y):
            ax.text(x+24,h,f'{x:.0f}',va='center',fontsize=10)
    ax.set_yticks(range(4),names)
    ax.invert_yaxis()
    ax.margins(x=.12,y=.025)
    ax.grid(axis='x',alpha=.25)
    ax.legend(loc='upper center',bbox_to_anchor=(.5,-.09),frameon=False,ncol=4)
    save(fig,'avx')

    fig,ax = grid(f'OpenMP  /  accélération sur {server_name}',
        'Les quatre courbes utilisent leur propre référence séquentielle. Sous 1×, OpenMP est plus lent.')
    ax.axhline(1,ls='--',color=ink,lw=1)
    for i,name in enumerate(names):
        y=speed[4:10,i]
        ax.plot(range(6),y,'o-',color=palette[i],lw=2.6,label=name)
        j=y.argmax()
        ax.annotate(f'{y[j]:.2f}×'.replace('.',','),(j,y[j]),xytext=(0,10),textcoords='offset points',ha='center',color=palette[i],weight='bold')
    ax.set_xticks(range(6),[f'{n} th.' for n in threads])
    ax.set_ylim(0, max(1.2, 1.16 * speed[4:10].max()))
    ax.set_ylabel('Accélération (×)')
    ax.grid(axis='y',alpha=.3)
    ax.legend(loc='upper center',bbox_to_anchor=(.5,-.1),ncol=4,frameon=False)
    save(fig,'openmp')

    fig,ax = grid(f'CUDA  /  coût du traitement complet sur {server_name}',
        'Temps médian en ms, échelle logarithmique   •   Le kernel est inclus dans le total CUDA.')
    for j,(values,label) in enumerate([(times[0],'Séquentiel'),(times[-1],'CUDA total'),(med(kernel),'Kernel seul')]):
        y=np.arange(4)+(j-1)*.26
        ax.scatter(values,y,color=palette[j],s=75,label=label)
        for x,h in zip(values,y):
            ax.annotate(f'{x:.4g}'.replace('.',','),(x,h),xytext=(10,0),textcoords='offset points',va='center')
    ax.set_xscale('log')
    ax.set_xlim(min(.002, med(kernel).min()*.7), max(100, times.max()*3))
    ax.set_yticks(range(4),names)
    ax.invert_yaxis()
    ax.grid(axis='x',alpha=.35)
    ax.legend(loc='upper center',bbox_to_anchor=(.5,-.12),frameon=False,ncol=3)
    save(fig,'cuda')

    def panels():
        fig,axes=plt.subplots(2,2,figsize=(11.8,6.3),layout='constrained')
        for i,ax in enumerate(axes.flat):
            ax.set_title(names[i]+'   ·   '+sizes[i],weight='bold',loc='left',fontsize=12)
            ax.grid(axis='y',alpha=.25)
        return fig,axes

    fig,axes=panels()
    for i,ax in enumerate(axes.flat):
        for x,ref,v,c,label in [(threads,cpu[0],omp,teal,server_name),(apple,macseq,arm,amber,laptop['host'])]:
            ax.plot([0,*np.log2(x)+1],[med(ref)[i],*med(v)[:,i]],'o-',color=c,label=label,lw=2.4)
        ax.set_yscale('log')
        ax.set_xticks([0,1,2,3,4,1+np.log2(12),5,6],['Séq.','1','2','4','8','12','16','32'])
        ax.set_yticks([[.05,.1,.5,1,5,10],[.2,.5,1,2,5,10],[.5,1,2,5,10],[2,5,10,20,30]][i])
        ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x,pos:f'{x:g}'.replace('.',',')))
        ax.yaxis.set_minor_formatter(plt.NullFormatter())
        ax.set_ylabel('Temps (ms)')
    axes[0,0].legend(frameon=False,loc='upper left')
    fig.supxlabel('Référence séquentielle puis nombre de threads OpenMP  •  échelle verticale logarithmique',fontsize=11)
    save(fig,'mac')

    fig,axes=panels()
    for i,ax in enumerate(axes.flat):
        for j,k in enumerate([0,1,2,3,7,8,9,11]):
            samples=raw[k,i]
            c=[blue,amber,purple,teal,ink,ink,ink,'#af375a'][j]
            ax.scatter(j+np.linspace(-.22,.22,len(samples)),samples,s=12,alpha=.55,color=c)
            ax.hlines(np.median(samples),j-.32,j+.32,color=ink,lw=2)
        ax.set_yscale('log')
        ax.set_xticks(range(8),['Séq.','short','int','char','8 th.','16 th.','32 th.','CUDA'],fontsize=9)
        ax.set_ylabel('Temps (ms)')
        ax.set_yticks([[.03,.1,.3,1,3,10],[.15,.3,1,3,10],[.5,1,2,5,10],[5,10,20,40]][i])
        ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x,pos:f'{x:g}'.replace('.',',')))
        ax.yaxis.set_minor_formatter(plt.NullFormatter())
    fig.supxlabel(f'{server_name}   •   {nb} points par configuration   /   trait horizontal = médiane   /   échelle logarithmique',fontsize=11)
    save(fig,'dispersion')
    fig,ax = grid(f'AVX char et OpenMP  /  combinaison sur {server_name}',
                  'Temps médian en ms et intervalle de confiance par rangs (≥ 95 % si disponible)   •   Plus à gauche = plus rapide')
    for j,(k,color) in enumerate([(3,blue),(8,amber),(10,teal)]):
        y = np.arange(4)+(j-1)*.24
        x = times[k]
        for i,v in enumerate(x):
            low,high = median_interval(raw[k,i])
            if low != '':
                ax.hlines(y[i],low,high,color=color,linewidth=3)
            ax.annotate(f'{v:.4f}'.replace('.',','),(high if high != '' else v,y[i]),
                        xytext=(7,0),textcoords='offset points',va='center',fontsize=9)
        ax.scatter(x,y,color=color,s=44,label=labels[k],zorder=3)
    ax.set_xscale('log')
    ax.set_xlim(times[[3,8,10]].min()*.65,times[[3,8,10]].max()*2.5)
    ax.set_yticks(range(4),names)
    ax.invert_yaxis()
    ax.grid(axis='x',alpha=.3)
    ax.legend(loc='upper center',bbox_to_anchor=(.5,-.1),ncol=3,frameon=False)
    save(fig,'hybride')
    print(f'4 images, {48*nb+24*nm} essais vérifiés (48 groupes de {nb} sur Linux, 24 de {nm} sur Mac). Graphiques dans {output}')


parser = argparse.ArgumentParser(
    description="Benchmark comparatif des implémentations C."
)

parser.add_argument(
    "images",
    nargs="*",
    help="Images PGM à utiliser. Par défaut, toutes les images du dossier img/."
)

parser.add_argument(
    "-n", "--iterations",
    type=int,
    default=100,
    help="Nombre d'exécutions par image (défaut : 100)."
)

parser.add_argument(
    "-o", "--output",
    default="results/comparaison",
    help="Dossier de sortie des résultats."
)

parser.add_argument(
    "-c", "--compare",
    nargs="+",
    help="Implémentations à comparer (noms des fichiers sans .c)."
)

parser.add_argument('--replay', type=Path, help='Relire le CSV archivé sans exécuter les programmes')
parser.add_argument('--system', type=Path, help='Fichier system.txt de la machine de mesure')
parser.add_argument('--mesurer', action='store_true', help='Mesurer les quatre images sur la machine locale puis produire les graphiques')
parser.add_argument('--rapport', action='store_true', help='Comparer les quatre images des deux campagnes')
parser.add_argument('--barn', type=Path, default=PROJECT_DIR/'results/rapport-python')
parser.add_argument('--mac', type=Path, default=PROJECT_DIR/'results/rapport-mac')
args = parser.parse_args()

if args.mesurer:
    from datetime import datetime
    if args.rapport or args.replay or args.compare or args.images or args.iterations < 2:
        parser.error('--mesurer utilise les quatre images et au moins deux répétitions par configuration')
    dest = Path(args.output).resolve() / datetime.now().strftime('%Y%m%d-%H%M%S')
    dest.mkdir(parents=True, exist_ok=False)
    machine, runs = measure_campaign(dest, args.iterations)
    if machine == 'mac':
        args.mac = runs
    else:
        args.barn = runs
    print('Campagnes comparées :', args.barn, args.mac)
    compare_campaigns(args.barn, args.mac, dest/'comparatifs')
    raise SystemExit(0)

if args.rapport:
    compare_campaigns(args.barn, args.mac, Path(args.output))
    raise SystemExit(0)

if args.replay:
    metadata = args.system or args.replay.with_name('system.txt')
    info = dict(line.split(' : ', 1) for line in metadata.read_text(encoding='utf-8').splitlines() if ' : ' in line)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    with args.replay.open(encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    if not rows:
        parser.error('CSV vide')
    results = {}
    for row in rows:
        results.setdefault(row['implementation'], []).append({'image': row['image'], 'time': float(row['time_ms'])})
    plot(results, output, info['Processeur'], info['OS'], int(info['Itérations par image']))
    print('Graphique régénéré dans', output)
    raise SystemExit(0)


if args.iterations < 1:
    parser.error("Le nombre d'itérations doit être supérieur à 0.")



all_implementations = sorted(IMPLEMENTATIONS_DIR.glob("*.c"))

if not all_implementations:
    raise RuntimeError(
        f"Aucun fichier C trouvé dans {IMPLEMENTATIONS_DIR}"
    )

if args.compare:
    requested = set(args.compare)

    implementations = [
        source
        for source in all_implementations
        if source.stem in requested
    ]

    missing = requested - {source.stem for source in implementations}

    if missing:
        raise ValueError(
            f"Implémentations introuvables : {', '.join(sorted(missing))}"
        )
else:
    implementations = all_implementations



if args.images:
    images = [Path(image).resolve() for image in args.images]
else:
    images = sorted(p for p in IMAGES_DIR.glob("*.pgm") if not p.name.endswith("_new.pgm"))

if not images:
    raise RuntimeError("Aucune image PGM trouvée.")

for image in images:
    if not image.is_file():
        raise FileNotFoundError(f"Image introuvable : {image}")



cpu = platform.processor()

if platform.system() == "Darwin":
    cpu = subprocess.getoutput(
        "sysctl -n machdep.cpu.brand_string"
    )

    cores = subprocess.getoutput(
        "sysctl -n hw.physicalcpu"
    )

    ram = subprocess.getoutput(
        "sysctl -n hw.memsize"
    )
    ram = f"{int(ram) / (1024 ** 3):.2f} Go" if ram.isdecimal() else "Non disponible"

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



results = {
    source.stem: []
    for source in implementations
}

total_runs = len(implementations) * len(images) * args.iterations
current_run = 0



for source in implementations:
    program = source.stem
    executable = BUILD_DIR / program

    print(f"\n=== {program} ===")


    subprocess.run(
        [
            "make",
            "-C", str(PROJECT_DIR),
            f"SRC=implementations/{source.name}"
        ],
        check=True
    )


    for image in images:
        print(f"\nImage : {image.name}")

        for iteration in range(args.iterations):
            current_run += 1

            process = subprocess.run(
                [str(executable), str(image)],
                capture_output=True,
                text=True
            )
            if process.returncode:
                raise SystemExit(
                    f"{program} a échoué sur {image.name} : "
                    f"{process.stderr.strip() or process.returncode}"
                )

            match = re.search(
                r"Temps de calcul\s*:?\s*([\d.,]+)\s*s",
                process.stdout
            )

            if not match:
                raise RuntimeError(
                    f"Temps de calcul introuvable pour {program} "
                    f"sur {image.name}."
                )


            execution_time = (
                float(match.group(1).replace(",", ".")) * 1000
            )

            results[program].append({
                "image": image.name,
                "time": execution_time
            })

            print(
                f"\rExécution {current_run}/{total_runs}",
                end="",
                flush=True
            )

        print()



output = Path(args.output)

if not output.is_absolute():
    output = PROJECT_DIR / output

output.mkdir(parents=True, exist_ok=True)



averages = plot(results, output, cpu, os_name, args.iterations)



with open(
    output / "results.csv",
    "w",
    encoding="utf-8"
) as file:
    file.write("implementation,occurrence,image,time_ms\n")

    for program, measurements in results.items():
        for occurrence, measurement in enumerate(
            measurements,
            start=1
        ):
            file.write(
                f"{program},"
                f"{occurrence},"
                f"{measurement['image']},"
                f"{measurement['time']:.6f}\n"
            )



with (output / "summary.csv").open("w", encoding="utf-8", newline="") as file:
    writer = csv.writer(file)
    writer.writerow(["implementation", "executions", "mean_time_ms"])
    for program, average in averages.items():
        writer.writerow([program, len(results[program]), f"{average:.6f}"])


gcc = subprocess.check_output([os.environ.get('BENCH_CC', 'gcc'), '--version'], text=True).splitlines()[0]

specs = [
    f"OS : {os_name}",
    f"Version OS : {platform.version()}",
    f"Architecture : {platform.machine()}",
    f"Processeur : {cpu}",
    f"Cœurs : {os.cpu_count()}",
    f"RAM : {ram}",
    f"Compilateur : {gcc}",
    f"Python : {platform.python_version()}",
    f"Images : {', '.join(image.name for image in images)}",
    f"Itérations par image : {args.iterations}",
    f"Implémentations : {', '.join(results.keys())}",
    f"Nombre d'implémentations : {len(implementations)}",
    f"Nombre total d'exécutions : {total_runs}",
    "Options de compilation : -Wall -Wextra -O2 -std=c11" +
    (" -fopenmp (OpenMP)" if "code_openmp" in results or "code_avx_openmp" in results else "") +
    (" -mavx (AVX)" if any(k.startswith("code_avx") for k in results) else ""),
    "OMP_NUM_THREADS : " + os.environ.get("OMP_NUM_THREADS", "défaut"),
    "OMP_DYNAMIC : " + os.environ.get("OMP_DYNAMIC", "défaut"),
]

(output / "system.txt").write_text(
    "\n".join(specs),
    encoding="utf-8"
)



print("\n=== Benchmark terminé ===")
print(f"Implémentations testées : {len(implementations)}")
print(f"Images utilisées : {len(images)}")
print(f"Nombre total d'exécutions : {total_runs}")
for program, average in averages.items():
    print(f"{program} : {average:.6f} ms en moyenne")
print(f"Résultats enregistrés dans : {output}")
