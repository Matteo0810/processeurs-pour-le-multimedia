CC = gcc
NVCC ?= nvcc
NVCCFLAGS ?= -O2 -std=c++14
CFLAGS = -Wall -Wextra -O2 -std=c11
CPPFLAGS += -D_POSIX_C_SOURCE=200809L

SRC ?= implementations/code_sequentiel.c
TARGET = build/$(basename $(notdir $(SRC)))

ifneq ($(filter code_avx_short.c code_avx_char.c code_avx_int.c code_avx_openmp.c,$(notdir $(SRC))),)
SIMD_FLAGS = -mavx
endif

ifneq ($(filter code_openmp.c code_avx_openmp.c,$(notdir $(SRC))),)
OPENMP_FLAGS = -fopenmp
endif

.PHONY: all run clean

all: $(TARGET)

build/code_avx_openmp: implementations/code_avx_char.c

$(TARGET): $(SRC)
	mkdir -p build
ifeq ($(suffix $(SRC)),.cu)
	$(NVCC) $(NVCCFLAGS) -o $(TARGET) $(SRC)
else
	$(CC) $(CPPFLAGS) $(CFLAGS) $(SIMD_FLAGS) $(OPENMP_FLAGS) -o $(TARGET) $(SRC)
endif

run: $(TARGET)
	@if [ -z "$(IMAGE)" ]; then \
		echo "Usage : make run IMAGE=img/image1.pgm"; \
		exit 1; \
	fi
	./$(TARGET) $(IMAGE)

clean:
	rm -rf build *_new.pgm

# Relecture des relevés archivés, sans compilateur C ni GPU.
PYTHON ?= python3
BARN = results/rapport-python
MAC = results/rapport-mac
FIG = compte_rendu/figures
IMAGES = image1.pgm MontagneFoncee.pgm Ordi-1970.pgm stavrovouni.pgm
export MPLBACKEND = Agg

.PHONY: figures rapport
figures:
	$(PYTHON) compte_rendu/barn.py --runs $(BARN)
	$(PYTHON) compte_rendu/mac.py --runs $(MAC)
	$(PYTHON) scripts/benchmark.py --rapport --barn $(BARN) --mac $(MAC) -o $(FIG)/comparatifs

rapport: figures
	$(MAKE) -C compte_rendu pdf

.PHONY: images
images:
	$(MAKE) -B SRC=implementations/code_sequentiel.c
	$(PYTHON) compte_rendu/images.py

.PHONY: verifier
verifier:
	$(PYTHON) scripts/verifier.py
