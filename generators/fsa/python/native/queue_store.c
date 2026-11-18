/* Linux x86-64 UC MMIO: one volatile 32-bit store per FIFO word.
 * Never memcpy to MMIO, vectorize stores, or advance the destination address.
 * Does not change the XDMA mapping attributes or FIFO backpressure protocol.
 */
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#if !defined(__x86_64__) || __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error "Validated target is little-endian x86-64 only"
#endif
int fsa_queue_abi(void) { return 1; }
void fsa_queue_store(volatile uint32_t *dst, const unsigned char *src, size_t count) {
    for (size_t i = 0; i < count; ++i) {
        uint32_t word;
        memcpy(&word, src + 4*i, sizeof(word));
        *dst = word;
    }
}
