/* Simulate the marker descriptor and competing locks without touching any files. */
#include <stddef.h>
#include <string.h>

typedef int gboolean;
enum { AVAILABLE, BUSY, LOST, HELD, LOCK_COUNT };
enum { MARKER = 41, SEEK_END = 2 };
static int held;
static struct {
    int lock, active, filled, bad, attempts, reads, closes, clears, writes;
} seen;

static int take(void) {
    if (seen.active) seen.bad = 1;
    ++seen.attempts;
    if (seen.lock == BUSY || (seen.lock == LOST && seen.attempts > 1)) return -1;
    seen.active = 1;
    return MARKER;
}

static void validate(int file) {
    if (!seen.active || file != MARKER) seen.bad = 1;
}

static int seek_marker(int file, int offset, int whence) {
    validate(file);
    if (offset || whence != SEEK_END) seen.bad = 1;
    ++seen.reads;
    return seen.filled ? 8 : 0;
}

static void empty(int file) {
    validate(file);
    ++seen.clears;
    seen.filled = 0;
}

static int write_marker(int file, const char *bytes, size_t count) {
    validate(file);
    if (count != 8 || memcmp(bytes, "loading\n", 8) || seen.filled) seen.bad = 1;
    ++seen.writes;
    seen.filled = 1;
    return 8;
}

static void close_marker(int file) {
    validate(file);
    ++seen.closes;
    seen.active = 0;
}

#define lseek seek_marker
#define write write_marker
#define close close_marker
#define g_message(...) (seen.bad = 1)
#include "reviewed.inc"

static int check(int filled, int lock, int repeat) {
    memset(&seen, 0, sizeof seen);
    seen.lock = lock;
    seen.filled = filled;
    held = lock == HELD ? MARKER : -1;
    seen.active = lock == HELD;

    for (int n = 1; n <= 1 + repeat; ++n) {
        flick_plugins_guard_reset();
        /* LOST means another instance takes the lock after the first close. */
        int rewrote = filled && lock == AVAILABLE;
        int attempts = lock == HELD ? 0 : n + (filled && (lock == AVAILABLE || lock == LOST));
        int reads = lock == AVAILABLE ? n : (lock == LOST ? 1 : 0);
        if (seen.bad || seen.attempts != attempts || seen.reads != reads ||
            seen.closes != reads + rewrote || seen.clears != 2 * rewrote ||
            seen.writes != rewrote || seen.filled != (filled && !rewrote) ||
            seen.active != (lock == HELD) || held != (lock == HELD ? MARKER : -1))
            return 1;
    }
    return 0;
}

static int valid(const char *arg, int count) {
    return arg[0] >= '0' && arg[0] < '0' + count && arg[1] == '\0';
}

int main(int argc, char **argv) {
    if (argc == 4 && valid(argv[1], 2) && valid(argv[2], LOCK_COUNT) && valid(argv[3], 2))
        return check(argv[1][0] - '0', argv[2][0] - '0', argv[3][0] - '0');
    if (argc != 1) return 2;
    for (int filled = 0; filled < 2; ++filled)
        for (int lock = 0; lock < LOCK_COUNT; ++lock)
            for (int repeat = 0; repeat < 2; ++repeat)
                if (check(filled, lock, repeat)) return 1;
    return 0;
}
