#!/usr/bin/env bash
set -euo pipefail

usage() {
    echo "Usage : bash bench.sh {x86|mac} THREADS [THREADS ...] ou bash bench.sh cuda" >&2
    echo "Exemple : ITERATIONS=2 bash bench.sh mac 2 4" >&2
    exit 2
}

(( $# >= 1 )) || usage
machine=$1
shift

[[ "$machine" == cuda || $# -gt 0 ]] || usage
case "$machine" in
    cuda) (( $# == 0 )) || usage ;;
    x86)
        if [[ -r /proc/cpuinfo ]] && ! grep -qw avx /proc/cpuinfo; then
            echo "AVX indisponible dans la VM." >&2
            exit 2
        fi
        [[ "$(uname -m)" == x86_64 ]] || { echo "La série AVX requiert une machine x86-64." >&2; exit 2; }
        ;;
    mac)
        [[ "$(uname -s)" == Darwin ]] || { echo "La série Mac requiert macOS." >&2; exit 2; }
        ;;
    *) usage ;;
esac

iterations=${ITERATIONS:-30}
[[ "$iterations" =~ ^[1-9][0-9]*$ ]] || usage
for threads in "$@"; do
    [[ "$threads" =~ ^[1-9][0-9]*$ ]] || usage
done

cd "$(git rev-parse --show-toplevel)"
python=${PYTHON:-python3}
export MPLBACKEND=Agg
if ! "$python" -c 'import matplotlib'; then
    echo "Installe les dépendances avec $python -m pip install -r requirements.txt." >&2
    exit 1
fi

images=(image1.pgm MontagneFoncee.pgm Ordi-1970.pgm stavrovouni.pgm)
for image in "${images[@]}"; do
    if [[ ! -f "img/$image" ]]; then
        echo "Image introuvable : img/$image" >&2
        exit 1
    fi
done

results="results/barn-e-02/benchmark_$machine"
mkdir -p "$results"
if [[ "$machine" == mac ]]; then
    sdk=$(xcrun --sdk macosx --show-sdk-path)
    for implementation in code_sequentiel code_openmp; do
        make -B CC=gcc-12 \
        CPPFLAGS="-D_POSIX_C_SOURCE=200809L -isysroot $sdk -isystem $sdk/usr/include" \
            SRC="implementations/$implementation.c"
    done
    compiler=gcc-12
elif [[ "$machine" == cuda ]]; then
    make -B SRC=implementations/cuda/code_cuda.cu
    compiler=nvcc
else
    avx=(code_avx_int code_avx_short code_avx_char)
    for implementation in code_sequentiel "${avx[@]}" code_openmp; do
        make -B CC=gcc SRC="implementations/$implementation.c"
    done
    compiler=gcc
fi

{
    uname -a
    printf 'Processeurs logiques en ligne : %s\n' "$(getconf _NPROCESSORS_ONLN)"
    printf 'Nombres de threads demandés : %s\n' "$*"
    "$compiler" --version
    if [[ "$machine" == mac ]]; then
        system_profiler SPHardwareDataType | awk '/Chip:|Total Number of Cores:/'
    elif command -v lscpu >/dev/null; then
        lscpu
    fi
} > "$results/machine.txt"

export OMP_DYNAMIC=FALSE
"$python" scripts/suite.py "$machine" "$iterations" "$results" "${images[@]}" --threads "$@"
printf 'Résultats dans %s\n' "$results"
