/* Diagnostic: one deterministic dependent-load chain, no Python in timed loop.
 * SPDX-License-Identifier: MIT
 */
#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#endif
#include <stdint.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <time.h>
#endif

static double now(void) {
#ifdef _WIN32
    LARGE_INTEGER t, f;
    if (!QueryPerformanceFrequency(&f) || !QueryPerformanceCounter(&t)) return -1.0;
    return (double)t.QuadPart / (double)f.QuadPart;
#else
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) return -1.0;
    return (double)t.tv_sec + 1e-9*(double)t.tv_nsec;
#endif
}
static uint32_t random_word(uint32_t *state) {
    uint32_t x = *state;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    return *state = x;
}
static uint32_t chase(const volatile uint32_t *next, uint64_t steps) {
    uint32_t p = 0;
    for (uint64_t i = 0; i < steps; ++i) p = next[p];
    return p;
}
static int number(const char *s, uint64_t *n) {
    char *end;
    if (!*s || *s < '0' || *s > '9') return 0;
    errno = 0;
    unsigned long long v = strtoull(s, &end, 10);
    if (errno || *end) return 0;
    *n = (uint64_t)v;
    return 1;
}
int main(int argc, char **argv) {
    uint64_t bytes, steps, warm;
    if (argc != 4 || !number(argv[1], &bytes) || !number(argv[2], &steps)
        || !number(argv[3], &warm) || bytes < 4096 || bytes > UINT64_C(536870912)
        || (bytes & (bytes-1)) || steps < 1 || steps > UINT64_C(100000000)
        || warm < 1 || warm > UINT64_C(100000000)) return 2;
    uint32_t n = (uint32_t)(bytes / sizeof(uint32_t));
    uint32_t *order = malloc((size_t)bytes);
    uint32_t *next = malloc((size_t)bytes);
    if (!order || !next) {
        free(order); free(next);
        puts("{\"status\":\"skipped\",\"reason\":\"allocation_failed\"}");
        return 0;
    }
    for (uint32_t i=0; i<n; ++i) order[i]=i;
    uint32_t seed=UINT32_C(0x13579bdf);
    /* Keep zero at position zero. Fisher-Yates over the other entries. */
    for (uint32_t i=n-1; i>1; --i) {
        uint32_t j=1+random_word(&seed)%i;
        uint32_t tmp=order[i]; order[i]=order[j]; order[j]=tmp;
    }
    for (uint32_t i=0; i<n; ++i) next[order[i]]=order[(i+1)%n];
    uint32_t expected=order[steps%n], warm_expected=order[warm%n];
    free(order);
    uint32_t warm_final=chase(next,warm);
    double times[3];
    uint32_t final[3];
    int valid=(warm_final==warm_expected);
    for (int i=0; i<3; ++i) {
        double start=now();
        final[i]=chase(next,steps);
        double end=now();
        times[i]=end-start;
        if (start<0 || end<=start || final[i]!=expected) valid=0;
    }
    free(next);
    printf("{\"status\":\"%s\",\"bytes\":%" PRIu64 ",\"steps\":%" PRIu64
           ",\"warmup_steps\":%" PRIu64 ",\"expected\":%" PRIu32
           ",\"warmup_expected\":%" PRIu32 ",\"warmup_final\":%" PRIu32
           ",\"final\":[%" PRIu32 ",%" PRIu32 ",%" PRIu32 "],"
           "\"times_s\":[%.17g,%.17g,%.17g]}\n",
           valid?"passed":"invalid",bytes,steps,warm,expected,warm_expected,warm_final,
           final[0],final[1],final[2],times[0],times[1],times[2]);
    return 0;
}
