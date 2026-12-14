/*
 * test_host.c - run the C detector over vectors exported by evaluate.py
 * and check it reaches the same verdict as the Python reference.
 *
 *   python3 ../evaluate.py --export ../data/vectors_50hz.csv
 *   make test
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "fall_detector.h"

int main(int argc, char **argv)
{
    const char *path = argc > 1 ? argv[1] : "../data/vectors_50hz.csv";
    FILE *f = fopen(path, "r");
    char line[512], kind[32] = "", cur_kind[32] = "";
    int trace, expected, cur = -1, cur_expected = 0, best = FD_NONE, done = 0;
    int total = 0, agree = 0;
    float a[3], g[3];
    fd_config_t cfg;
    fd_t det;

    if (!f) {
        fprintf(stderr, "cannot open %s (run evaluate.py --export first)\n", path);
        return 2;
    }
    fd_default_config(&cfg, 50.0f);
    if (!fgets(line, sizeof line, f)) /* header */
        return 2;

    for (;;) {
        int got = fgets(line, sizeof line, f) != NULL;
        if (got && sscanf(line, "%d,%31[^,],%d,%f,%f,%f,%f,%f,%f", &trace, kind,
                          &expected, &a[0], &a[1], &a[2], &g[0], &g[1], &g[2]) != 9)
            continue;
        if (!got || trace != cur) {
            if (cur >= 0) {
                total++;
                if (best == cur_expected)
                    agree++;
                else
                    printf("MISMATCH trace %d (%s): C=%d python=%d\n", cur,
                           cur_kind, best, cur_expected);
            }
            if (!got)
                break;
            cur = trace;
            cur_expected = expected;
            strcpy(cur_kind, kind);
            fd_init(&det, &cfg);
            best = FD_NONE;
            done = 0;
        }
        if (!done) {
            fd_event_t e = fd_step(&det, a, g);
            if (e == FD_FALL) {
                best = FD_FALL;
                done = 1;
            } else if (e == FD_POSSIBLE_FALL) {
                best = FD_POSSIBLE_FALL;
            }
        }
    }
    fclose(f);
    printf("C vs Python verdicts: %d/%d agree\n", agree, total);
    printf("detector state size: %zu bytes\n", sizeof(fd_t));
    return agree == total ? 0 : 1;
}
