// Host harness for test_seq.c: run a sequence against an ideal plant with the firmware's slew limit.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "test_seq.h"
int main(int argc, char **argv)
{
    test_kind_t kind = !strcmp(argv[1], "STEP") ? TEST_STEP : !strcmp(argv[1], "REV") ? TEST_REV : TEST_HOLD;
    float arg = argc > 2 ? (float)atof(argv[2]) : 0;
    int dwell = argc > 3 ? atoi(argv[3]) : 0, cycles = argc > 4 ? atoi(argv[4]) : 0;
    test_seq_t s; test_seq_start(&s, kind, arg, dwell, cycles);
    float theta = 0; int dones = 0;
    for (int i = 0; i < 40000; i++) {                       // 100 Hz, up to 400 s
        int64_t now = 5000000LL + (int64_t)i * 10000;
        float want; bool slew;
        bool done = test_seq_tick(&s, now, theta, &want, &slew);
        if (slew) { float m = 1.5f; if (want > theta + m) want = theta + m; if (want < theta - m) want = theta - m; }
        theta = want;
        if (done) { dones++; printf("DONE %d\n", i); }
        if (i % 1 == 0) printf("%d %.3f %d\n", i, theta, slew);
    }
    printf("DONES %d\n", dones);
    return 0;
}
