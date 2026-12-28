/* Flickterm's libpeas path. No plugins or filesystem access are involved. */
#include <stddef.h>

typedef struct { int id; } PeasEngine;
static PeasEngine fixture;
static PeasEngine *engine;
static int calls, invalid;

static void peas_engine_rescan_plugins(PeasEngine *recipient) {
    if (recipient != &fixture) invalid = 1;
    ++calls;
}

#include "reviewed.inc"

static int check(int present, int repeat) {
    calls = invalid = 0;
    engine = present ? &fixture : NULL;
    for (int request = 1; request <= repeat + 1; ++request) {
        flick_plugins_rescan();
        if (invalid || calls != present * request) return 1;
    }
    return 0;
}

static int valid(const char *arg) {
    return (arg[0] == '0' || arg[0] == '1') && arg[1] == '\0';
}

int main(int argc, char **argv) {
    if (argc == 3 && valid(argv[1]) && valid(argv[2]))
        return check(argv[1][0] - '0', argv[2][0] - '0');
    if (argc != 1) return 2;
    for (int present = 0; present <= 1; ++present)
        for (int repeat = 0; repeat <= 1; ++repeat)
            if (check(present, repeat)) return 1;
    return 0;
}
