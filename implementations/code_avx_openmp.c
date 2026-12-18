// Même noyau AVX que la version char, avec partage des lignes OpenMP.
#ifndef _OPENMP
#error "Compiler avec -fopenmp et -mavx"
#endif
#include "code_avx_char.c"
