# Étalement de contraste sur CPU et GPU

[Rapport PDF](compte_rendu/main.pdf) · [Graphiques et statistiques](compte_rendu/figures/comparatifs/)

## Reproduire les résultats du rapport

Depuis la racine contenant ce Makefile, sous macOS ou Linux avec Python 3.10+ et GNU Make, installer les dépendances puis vérifier les figures livrées **avant de les remplacer**.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
make verifier
```

Aucun GPU, compilateur C ou outil LaTeX n'est nécessaire pour cette vérification. La référence a été produite avec Python 3.11.9, Matplotlib 3.10.8, NumPy 2.4.0 et Pillow 11.3.0. Les polices et bibliothèques de rendu peuvent affecter les pixels d'une plateforme à l'autre.

`make verifier` vérifie les empreintes des données, exécute le benchmark en relecture dans un répertoire temporaire, recalcule les statistiques avec la bibliothèque standard, contrôle les tableaux LaTeX et compare les sept PNG pixel par pixel. Les PDF vectoriels peuvent avoir des métadonnées différentes.

Pour générer les sept graphiques directement avec le programme Python, lancer

```bash
python scripts/benchmark.py --rapport -o results/demo/reproduction
```

Pour reconstruire dans les chemins utilisés par le rapport, lancer `make figures`. Pour compiler également le document, lancer `make rapport` avec latexmk, pdfLaTeX, babel-french et Latin Modern installés. Les commandes `--rapport` et `--mesurer` de `benchmark.py` utilisent le même code dans `global_benchmarking.py`. Les valeurs des tableaux et exemples sont calculées par `report_tables.py`. Le texte d'interprétation concerne la campagne publiée.

| Page | Fichier PNG et PDF | Indicateur pour les quatre images |
|---|---|---|
| 5 | comparaison | Gain par rapport au séquentiel sur Barn-e-02 |
| 6 | avx | Millions de pixels par seconde, séquentiel et AVX short, int, char |
| 7 | openmp | Gain pour 1, 2, 4, 8, 16 et 32 threads |
| 8 | cuda | Médianes du séquentiel, du total CUDA et du kernel |
| 9 | mac | Temps séquentiel et OpenMP sur les deux machines |
| 10 | dispersion | Durées individuelles et médianes de huit configurations par image |
| 13 | hybride | AVX char seul, OpenMP 16 seul et combinaison des deux |

## Mesurer à nouveau sur la machine locale

```bash
python scripts/benchmark.py --mesurer -n 100 -o results/demo
```

La valeur par défaut est de **100 répétitions par image et configuration**. Pour une démonstration rapide, privilégier `--rapport`. La mesure complète prend de l'ordre d'une heure sur Barn-e-02 et d'une vingtaine de minutes sur le Mac testé. Chaque processus relit puis réécrit le PGM ASCII. Ces opérations expliquent une grande partie de la durée réelle du benchmark et sont hors du chronométrage présenté. Une nouvelle campagne produit ses propres temps et ne garantit pas les mêmes chiffres. Elle crée un répertoire horodaté sous `results/demo/`, avec un dossier `barn/` ou `mac/` contenant les CSV et `machine.json`, puis `comparatifs/` pour les graphiques. Conserver les métadonnées avec les CSV. Ne pas lancer deux campagnes sur la même machine simultanément.

- **Linux x86-64** avec GCC, AVX 256 bits, OpenMP, NVCC et un GPU NVIDIA compatible disponible. Le script compile puis mesure le séquentiel, trois variantes AVX et six effectifs OpenMP, suivis du test CUDA sur le périphérique 0 et de la combinaison AVX char + OpenMP à 16 threads. La comparaison Mac utilise les CSV archivés.
- **Mac** avec les outils de développement Apple et `gcc-12` dans le PATH. Le script utilise le SDK fourni par `xcrun`. Il mesure le séquentiel et OpenMP à 1, 2, 4, 8 et 12 threads. La comparaison Linux utilise les CSV archivés.

Pour un test court de la chaîne, choisir `--mesurer -n 2`. Les intervalles de confiance sont indisponibles pour moins de six observations. Pour comparer deux nouveaux relevés, remplacer les deux chemins ci-dessous par les dossiers contenant chacun leur fichier `machine.json`.

```bash
python scripts/benchmark.py --rapport --barn results/demo/DATE_LINUX/barn \
  --mac results/demo/DATE_MAC/mac -o results/demo/comparaison
```

## Plan de mesure et contrôle scientifique

Les entrées sont `image1.pgm`, `MontagneFoncee.pgm`, `Ordi-1970.pgm` et `stavrovouni.pgm`. Les versions CPU sont lancées par `global_benchmarking.py` et CUDA par `suite.py`. Les exécutables écrivent des temps internes. Le décodage, l'écriture des PGM et le lancement des processus sont exclus.

- **OpenMP** utilise un processus neuf par essai, sans échauffement. Les appels à `omp_get_wtime()` encadrent la première région parallèle, y compris la mise en place de l'équipe, les calculs, la réduction et les synchronisations. La création des threads n'est pas isolée. `OMP_DYNAMIC=FALSE` est fixé, sans affinité imposée par le script.
- **CUDA** effectue un échauffement avant la mesure. Le total inclut extrema CPU, transferts, kernel et attente. Les événements GPU mesurent le kernel inclus dans ce total. Les deux valeurs sont relevées au cours du même essai. Pour relancer seulement CUDA depuis la racine sous Linux, utiliser les commandes ci-dessous.

```bash
make -B SRC=implementations/cuda/code_cuda.cu
CUDA_VISIBLE_DEVICES=0 python scripts/suite.py cuda 100 results/demo/cuda \
  image1.pgm MontagneFoncee.pgm Ordi-1970.pgm stavrovouni.pgm
```

Les archives de référence `results/rapport-python/` et `results/rapport-mac/` contiennent 4 800 et 2 400 essais. Les quatre séries de durées du kernel portent le total à 76 séries statistiques pour 72 configurations. Les fichiers `statistiques.csv` donnent les durées en ms, moyenne, médiane, écart type d'échantillon, quartiles, bornes de confiance de la médiane et coefficient de variation en pourcentage. Le gain est le rapport des médianes du séquentiel et de la variante pour la même image sur la même machine. Le kernel seul n'effectue pas les deux passes, donc cette colonne est vide pour lui.

## Combinaison AVX et OpenMP

La cible hybride partage le code source de la variante AVX char. Le Makefile lui applique \`-mavx -fopenmp\`. Une équipe répartit les lignes. Chaque thread calcule ses extrema privés, participe une fois à la fusion protégée, attend la barrière puis étale ses lignes. Le benchmark complet contrôle les quatre sorties face au séquentiel avant de mesurer les 400 essais hybrides. Le coût de formation de l'équipe est inclus. Pour relancer uniquement cette variante sous Linux après compilation, utiliser

\`\`\`bash
make -B SRC=implementations/code_avx_openmp.c
OMP_NUM_THREADS=16 OMP_DYNAMIC=FALSE python scripts/global_benchmarking.py \
  img/image1.pgm img/MontagneFoncee.pgm img/Ordi-1970.pgm img/stavrovouni.pgm \
  -n 100 -c code_avx_openmp -o results/demo/hybride16
\`\`\`

## Autres usages

- `make images` régénère les vignettes et histogrammes avec le programme séquentiel. Les captures Termius sont fournies.
- `make -B SRC=implementations/code_openmp.c` compile OpenMP sous Linux. Pour tester une seule image, lancer `OMP_NUM_THREADS=4 OMP_DYNAMIC=FALSE python scripts/benchmark.py img/image1.pgm -e build/code_openmp -n 100 -o results/demo/omp4`. Cette commande écrit aussi un PGM de sortie à côté de l'entrée.
- Les options historiques `--replay` et `global_benchmarking.py -c` restent disponibles. Elles produisent les courbes par occurrence.
