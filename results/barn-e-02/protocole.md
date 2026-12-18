# Étalement de contraste sur Barn-e-02

Série du 17 décembre 2026, lancée à 15 h 56 CET sur le commit distant 6e78a39e2c8b81adf34b3fcee8a4922c48987438.

- Ubuntu 22.04.5 LTS, Linux 6.8.0-138-generic, deux Intel Xeon E5-2620 v4 à 2,10 GHz, 8 cœurs par socket et 2 threads matériels par cœur.
- Deux NVIDIA GeForce GTX 1080 de 8 Gio. Une seule carte utilisée, GPU 0. Pilote 535.309.01, NVCC 11.5.119, C++14, -O2, 256 threads par bloc.
- Python 3.10.12, GCC 11.4.0, C11, -O2, -mavx pour AVX et -fopenmp pour OpenMP. OMP_DYNAMIC=FALSE. Aucun placement explicite des threads par le script. Le compilateur peut optimiser la référence séquentielle.
- Une copie de bench.sh dans results/barn-e-02/run.sh redirige les résultats vers ce dossier et se place à la racine du dépôt. Les journaux cpu.log et gpu.log contiennent les commandes de compilation. Pour reproduire la série depuis la racine du dépôt sur la machine, avec les chemins de sortie standard, lancer les commandes suivantes.

```bash
source .venv/bin/activate
ITERATIONS=30 bash bench.sh x86 1 2 4 8 16 32
CUDA_VISIBLE_DEVICES=0 ITERATIONS=30 bash bench.sh cuda
```

Le script Python suite.py lance un processus par répétition, lit les durées internes et calcule les médianes par image et configuration. Le temps de lecture et d’écriture du PGM est exclu. Les séries se suivent dans un ordre fixe, ce qui peut introduire un effet de charge ou de fréquence. La mesure ne garantit pas l’équivalence pixel par pixel. L’accélération est le rapport des médianes séquentielle et optimisée sur la même image. Les débits AVX correspondent au nombre de pixels divisé par le temps médian.

## Quand le CPU reprend-il la main ?

Le lancement du kernel est asynchrone côté hôte. Le CPU peut poursuivre après la soumission. Ici, il vérifie le lancement, enregistre un événement dans le même flux, puis attend cet événement avec cudaEventSynchronize(fin). Il récupère la durée entre événements avant de copier le résultat vers le CPU. cudaDeviceSynchronize() attendrait tous les travaux précédemment soumis au périphérique dans le contexte courant. Cette attente plus large est inutile pour chronométrer ce seul flux.

Chaque processus CUDA effectue un échauffement avant la mesure. Le temps total comprend la recherche min/max sur CPU, les deux transferts, le kernel et la synchronisation. Il exclut l’allocation GPU et l’échauffement. Le kernel seul ne réalise que l’étalement. L’écart avec le total ne peut donc pas être attribué aux seuls transferts.

## Peut-on combiner les tâches ?

Les extrema locaux peuvent être calculés en parallèle puis réduits. Pour une même image, l’étalement dépend des extrema globaux. Après cette réduction, les pixels sont indépendants. OpenMP peut distribuer les lignes et AVX traiter plusieurs pixels dans chaque ligne. Sur des images distinctes, on pourrait préparer les extrema de l’image suivante sur CPU pendant que le GPU traite l’image courante, avec des tampons séparés et une synchronisation avant réutilisation. Ces combinaisons n’ont pas été mesurées.

Références NVIDIA — [événements](https://docs.nvidia.com/cuda/cuda-runtime-api/group__CUDART__EVENT.html) et [synchronisation du périphérique](https://docs.nvidia.com/cuda/cuda-runtime-api/group__CUDART__DEVICE.html).
