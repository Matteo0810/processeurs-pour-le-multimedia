"""Contrôle numérique du PGM hybride, hors du chronométrage."""
from pathlib import Path
import numpy as np


def read_pgm(path):
    with path.open('r', encoding='utf-8') as stream:
        if stream.readline().strip() != 'P2':
            raise ValueError(f'PGM P2 attendu : {path}')
        data = np.fromstring(' '.join(line.split('#')[0] for line in stream),
                             sep=' ', dtype=np.int32)
    w, h, maximum = data[:3]
    if w <= 0 or h <= 0 or maximum != 255 or data.size != int(w)*int(h) + 3:
        raise ValueError(f'Dimensions ou en-tête invalides : {path}')
    return data


def check_hybrid(images, build, run, output):
    with (output/'controle-hybride.txt').open('w', encoding='utf-8') as log:
        for image in images:
            result = Path(str(image)+'_new.pgm')
            run(build/'code_sequentiel', image)
            reference = read_pgm(result)
            result.unlink()
            run(build/'code_avx_openmp', image, OMP_NUM_THREADS='16')
            test = read_pgm(result)
            if not np.array_equal(test, reference):
                raise ValueError(f'Sortie hybride différente du séquentiel : {image}')
            print(Path(image).stem, test.size-3, 'pixels identiques', file=log, flush=True)
