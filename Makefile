CC = gcc
NVCC ?= nvcc
NVCCFLAGS ?= -O2 -std=c++14
CFLAGS = -Wall -Wextra -O2 -std=c11
CPPFLAGS += -D_POSIX_C_SOURCE=200809L

SRC ?= implementations/code_sequentiel.c
TARGET = build/$(basename $(notdir $(SRC)))

ifneq ($(filter code_avx_short.c code_avx_char.c code_avx_int.c,$(notdir $(SRC))),)
SIMD_FLAGS = -mavx
endif

ifeq ($(notdir $(SRC)),code_openmp.c)
OPENMP_FLAGS = -fopenmp
endif

.PHONY: all run clean

all: $(TARGET)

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
