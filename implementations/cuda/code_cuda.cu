#include <cuda_runtime.h>

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

constexpr int MAX_PIXEL = 255;
constexpr int THREADS_PAR_BLOC = 256;

static std::string lire_champ(std::istream &flux) {
    while (flux >> std::ws && flux.peek() == '#') {
        std::string commentaire;
        std::getline(flux, commentaire);
    }
    std::string champ;
    if (!(flux >> champ))
        throw std::runtime_error("Fichier PGM incomplet");
    return champ;
}

static int lire_entier(std::istream &flux) {
    const std::string champ = lire_champ(flux);
    std::size_t fin;
    const int valeur = std::stoi(champ, &fin);
    if (fin != champ.size())
        throw std::runtime_error("Entier PGM invalide");
    return valeur;
}

static void verifier_cuda(cudaError_t statut, const char *operation) {
    if (statut != cudaSuccess)
        throw std::runtime_error(std::string(operation) + " : " + cudaGetErrorString(statut));
}

__global__ void etalement_gpu(std::uint8_t *pixels, std::size_t taille,
                              int minimum, float facteur) {
    const std::size_t i = static_cast<std::size_t>(blockIdx.x) * blockDim.x + threadIdx.x;
    if (i < taille)
        pixels[i] = static_cast<std::uint8_t>((pixels[i] - minimum) * facteur);
}

static void appliquer_gpu(const std::vector<std::uint8_t> &pixels,
                          std::vector<std::uint8_t> &resultat, std::uint8_t *device,
                          cudaEvent_t debut, cudaEvent_t fin, float &temps_ms) {
    const auto extrema = std::minmax_element(pixels.begin(), pixels.end());
    const int minimum = *extrema.first;
    const int maximum = *extrema.second;
    const float facteur = maximum == minimum ? 0.0f : float(MAX_PIXEL) / (maximum - minimum);
    const std::size_t octets = pixels.size() * sizeof(pixels[0]);
    const auto blocs = static_cast<unsigned int>((pixels.size() - 1) / THREADS_PAR_BLOC + 1);

    verifier_cuda(cudaMemcpy(device, pixels.data(), octets, cudaMemcpyHostToDevice),
                  "Copie CPU vers GPU");
    verifier_cuda(cudaEventRecord(debut), "Début du chronométrage GPU");
    etalement_gpu<<<blocs, THREADS_PAR_BLOC>>>(device, pixels.size(), minimum, facteur);
    verifier_cuda(cudaGetLastError(), "Lancement du kernel");
    verifier_cuda(cudaEventRecord(fin), "Fin du chronométrage GPU");
    verifier_cuda(cudaEventSynchronize(fin), "Synchronisation du kernel");
    verifier_cuda(cudaEventElapsedTime(&temps_ms, debut, fin), "Mesure du temps GPU");
    verifier_cuda(cudaMemcpy(resultat.data(), device, octets, cudaMemcpyDeviceToHost),
                  "Copie GPU vers CPU");
}

struct Mesures {
    double traitement_s;
    double kernel_ms;
};

static Mesures traiter_gpu(const std::vector<std::uint8_t> &pixels,
                           std::vector<std::uint8_t> &resultat, int iterations) {
    std::uint8_t *device = nullptr;
    cudaEvent_t debut = nullptr;
    cudaEvent_t fin = nullptr;
    Mesures total{};

    try {
        verifier_cuda(cudaMalloc(&device, pixels.size() * sizeof(pixels[0])), "cudaMalloc");
        verifier_cuda(cudaEventCreate(&debut), "Création de l'événement de début");
        verifier_cuda(cudaEventCreate(&fin), "Création de l'événement de fin");

        float kernel_ms;
        appliquer_gpu(pixels, resultat, device, debut, fin, kernel_ms);
        for (int i = 0; i < iterations; ++i) {
            const auto start = std::chrono::steady_clock::now();
            appliquer_gpu(pixels, resultat, device, debut, fin, kernel_ms);
            const std::chrono::duration<double> duree = std::chrono::steady_clock::now() - start;
            total.traitement_s += duree.count();
            total.kernel_ms += kernel_ms;
        }
    } catch (...) {
        if (fin)
            cudaEventDestroy(fin);
        if (debut)
            cudaEventDestroy(debut);
        if (device)
            cudaFree(device);
        throw;
    }

    cudaEventDestroy(fin);
    cudaEventDestroy(debut);
    cudaFree(device);
    return {total.traitement_s / iterations, total.kernel_ms / iterations};
}

int main(int argc, char **argv) {
    if (argc < 2 || argc > 4) {
        std::cerr << "Usage : " << argv[0] << " image.pgm [sortie.pgm [iterations]]\n";
        return 1;
    }

    try {
        int iterations = 1;
        if (argc == 4) {
            std::size_t fin;
            iterations = std::stoi(argv[3], &fin);
            if (argv[3][fin] != '\0' || iterations < 1)
                throw std::runtime_error("Le nombre d’itérations doit être un entier positif");
        }

        std::ifstream source(argv[1]);
        if (!source)
            throw std::runtime_error("Impossible d'ouvrir l'image source");
        if (lire_champ(source) != "P2")
            throw std::runtime_error("Format PGM ASCII P2 attendu");

        const int largeur = lire_entier(source);
        const int hauteur = lire_entier(source);
        const int max_pgm = lire_entier(source);
        if (largeur <= 0 || hauteur <= 0 || max_pgm <= 0 || max_pgm > MAX_PIXEL)
            throw std::runtime_error("Dimensions invalides ou image PGM sur plus de 8 bits");

        std::vector<std::uint8_t> pixels(static_cast<std::size_t>(largeur) * hauteur);
        for (auto &pixel : pixels) {
            const int valeur = lire_entier(source);
            if (valeur < 0 || valeur > max_pgm)
                throw std::runtime_error("Pixel hors de la plage déclarée");
            pixel = static_cast<std::uint8_t>(valeur);
        }

        std::vector<std::uint8_t> resultat(pixels.size());
        const Mesures mesures = traiter_gpu(pixels, resultat, iterations);

        const std::string destination = argc >= 3 ? argv[2] : std::string(argv[1]) + "_new.pgm";
        std::ofstream sortie(destination);
        if (!sortie)
            throw std::runtime_error("Impossible d'ouvrir l'image de destination");
        sortie << "P2\n" << largeur << ' ' << hauteur << '\n' << MAX_PIXEL << '\n';
        for (std::size_t i = 0; i < resultat.size(); ++i)
            sortie << int(resultat[i]) << ((i + 1) % 15 == 0 ? '\n' : ' ');
        sortie << '\n';
        sortie.close();
        if (!sortie)
            throw std::runtime_error("Erreur d'écriture de l'image de destination");

        std::cout << std::fixed << std::setprecision(9)
                  << "Temps de calcul " << mesures.traitement_s << " s\n"
                  << "Temps du kernel GPU " << mesures.kernel_ms << " ms\n"
                  << "Image générée : " << destination << '\n';
    } catch (const std::exception &erreur) {
        std::cerr << erreur.what() << '\n';
        return 1;
    }
}
