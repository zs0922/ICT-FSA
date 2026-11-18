#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include <sstream>
#include <fstream>
#include <iostream>
#include <vector>
#include <cstdlib>
#include <cstring>
#include "fsa_tsi.h"


void fsa_tsi_t::fsa_host_thread(void *arg) {
    fsa_tsi_t *tsi = static_cast<fsa_tsi_t*>(arg);
    tsi->run();
}

fsa_tsi_t::fsa_tsi_t(int argc, char** argv) : tsi_t(argc, argv)
{
    fsa_host.init(fsa_host_thread, this);
}

void fsa_tsi_t::run() {
    fetch_mode = std::getenv("FSA_SIM_FETCH") && std::string(std::getenv("FSA_SIM_FETCH")) == "1";
    unsigned tasks = 1;
    if (const char *value = std::getenv("FSA_SIM_TASKS")) {
        char *end = nullptr;
        unsigned long parsed = std::strtoul(value, &end, 10);
        if (!*value || *end || parsed < 1 || parsed > 8)
            throw std::runtime_error("FSA_SIM_TASKS must be 1..8");
        tasks = parsed;
    }
    for (unsigned task = 0; task < tasks; ++task) {
        // reset() writes the activation register, not a hardware reset.
        // Repeated tasks intentionally retain FIFO/DMA/allocator state.
        if (!fetch_mode) reset();
        load_instructions(target_args()[0]);
        int state = fsa_tsi_t::STATE_IDLE;
        unsigned polls=0;
        while (state != fsa_tsi_t::STATE_DONE) {
            if (fetch_mode && polls == 0) std::cerr << "FETCH: reading state" << std::endl;
            read_chunk(0x8008, sizeof(int), &state);
            if (fetch_mode && polls == 0) std::cerr << "FETCH: state read=" << state << std::endl;
            if (fetch_mode) {
                uint32_t status = 0;
                read_chunk(0x8044, 4, &status);
                if ((polls++ < 4) || polls % 10000 == 0) {
                    uint32_t emitted=0;
                    read_chunk(0x8048, 4, &emitted);
                    std::cerr << "FETCH: state=" << state << " status=" << status << " emitted=" << emitted << std::endl;
                }
                if (status & 4) throw std::runtime_error("Instruction fetch reported AXI/descriptor error");
            }
        }
        if (fetch_mode) {
            uint32_t emitted = 0;
            read_chunk(0x8048, 4, &emitted);
            if (emitted != fetch_words) throw std::runtime_error("Instruction fetch word count mismatch");
            std::cerr << "FSA FETCH: emitted " << emitted << " words" << std::endl;
        }
        std::cerr << "FSA TASK COMPLETE " << (task+1) << "/" << tasks << std::endl;
    }
    htif_exit(0);
    while (!should_exit()) {
        switch_to_target();
    }
    stop();
    while (true) {
        switch_to_target();
    }
}

void fsa_tsi_t::load_instructions(const std::string& path) {
    int fd = open(path.c_str(), O_RDONLY);
    if (fd == -1) {
        throw std::runtime_error(
            "could not open " + path + " (did you misspell it?");
    }

    // Get the file size
    struct stat sb;
    if (fstat(fd, &sb) == -1) {
        throw std::runtime_error(
            "Error getting the file size " + path);
    }

    size_t filesize = sb.st_size;
    if (filesize % sizeof(uint32_t) != 0) {
        throw std::runtime_error(
            "FSA instruction file size must be a multiple of 4! size: " + filesize
        );
    }
    // Memory-map the file
    void *mapped = mmap(nullptr, filesize, PROT_READ, MAP_PRIVATE, fd, 0);
    if (mapped == MAP_FAILED) {
        throw std::runtime_error(
            "Error reading file " + path);
    }
    close(fd);

    uint32_t *data = static_cast<uint32_t *>(mapped);
    if (fetch_mode) {
        std::cerr << "FETCH: checking capability" << std::endl;
        uint32_t capability = 0;
        read_chunk(0x8050, 4, &capability);
        std::cerr << "FETCH: capability=" << std::hex << capability << std::dec << std::endl;
        if (capability != 0x49463031) throw std::runtime_error("Simulator lacks IF01 capability");
        if (!filesize || filesize > 4*1024*1024) throw std::runtime_error("Invalid fetch image length");
        // Simulation-only reserved region; fixture tensors must stay below it.
        const uint32_t base = 0x8f000000;
        std::vector<uint32_t> image((filesize+31)/32*8, 0);
        std::memcpy(image.data(), data, filesize);
        if (!std::getenv("FSA_SIM_FETCH_PRELOAD")) {
            for (size_t off=0; off<image.size()*4; off+=32)
                write_chunk(base+off, 32, reinterpret_cast<const char*>(image.data())+off);
            uint32_t firstWord=0;
            read_chunk(base, 4, &firstWord);
            if (firstWord != data[0]) throw std::runtime_error("Instruction upload readback mismatch");
        }
        uint32_t zero=0, one=1;
        fetch_words = filesize/4;
        write_chunk(0x8038, 4, &base);
        write_chunk(0x803c, 4, &zero);
        write_chunk(0x8040, 4, &fetch_words);
        write_chunk(0x8034, 4, &one);
        uint32_t observed=0;
        read_chunk(0x8040, 4, &observed);
        std::cerr << "FETCH: descriptor readback=" << observed << std::endl;
        reset();
        std::cerr << "FETCH: activated" << std::endl;
    } else {
        for (size_t i = 0; i < filesize / sizeof(uint32_t); i++) {
            write_chunk(0x8000, sizeof(uint32_t), data);
            data++;
        }
    }
    if (munmap(mapped, filesize) == -1) {
        throw std::runtime_error("Error unmapping file: " + path);
    }
}


void fsa_tsi_t::reset() {
    uint32_t x = 0xffffffff;
    write_chunk(0x8004, 4, &x);
}
