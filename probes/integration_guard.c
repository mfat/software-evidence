/* Exercise the Linux release guard with GLib, files, flock and real processes.
 * The runner owns the working directory. Every row has a new state directory
 * and a new process because GLib caches the state path on first use. */
#define _DEFAULT_SOURCE 1
#include <errno.h>
#include <fcntl.h>
#include <glib.h>
#include <glib/gstdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/wait.h>
#include <unistd.h>

#if EVIDENCE_TARGET != 1 && EVIDENCE_TARGET != 2
#error Expected guard begin (1) or end (2)
#endif

static char *marker;
static const char loading[] = "loading\n";

/* Use a separate open file description so this checks the kernel lock
 * even if the release guard and the observer run in the same process. */
static int verify_marker(const char *expected, int locked) {
    char buf[64];
    int fd = open(marker, O_RDWR | O_CLOEXEC);
    if (fd < 0) return 1;
    ssize_t size = pread(fd, buf, sizeof buf, 0);
    int result = flock(fd, LOCK_EX | LOCK_NB);
    int lock_ok = locked ? result < 0 && errno == EWOULDBLOCK : result == 0;
    int same = size == (ssize_t)strlen(expected) && !memcmp(buf, expected, strlen(expected));
    if (close(fd) != 0) return 2;
    return same && lock_ok ? 0 : 1;
}

#if EVIDENCE_TARGET == 1
/* Observe the intermediate marker before reset ends the guard. The actual
 * write completes and its return value and errno reach the release intact. */
static int writes, bad;
static ssize_t observe_write(int fd, const void *buf, size_t size) {
    ssize_t n = write(fd, buf, size);
    int saved = errno;
    ++writes;
    if (n != 8 || size != 8 || memcmp(buf, loading, 8) || verify_marker(loading, 1))
        bad = 1;
    errno = saved;
    return n;
}
#define write observe_write
#endif
#include "reviewed.inc"
#undef write

static int completed(pid_t child) {
    int status;
    if (child < 0) return 2;
    while (waitpid(child, &status, 0) < 0)
        if (errno != EINTR) return 2;
    return WIFEXITED(status) ? WEXITSTATUS(status) : 2;
}

#if EVIDENCE_TARGET == 1
static int exercise(int state, int busy) {
    const char *initial[] = {"", "x", loading, "longer previous marker"};
    int fd = open(marker, O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    if (fd < 0 || write(fd, initial[state], strlen(initial[state])) != (ssize_t)strlen(initial[state]))
        return 2;
    if (busy && flock(fd, LOCK_EX | LOCK_NB) != 0) return 2;
    pid_t child = fork();
    if (!child) {
        /* Only the parent retains the competing lock until this child exits. */
        if (close(fd) != 0) _exit(2);
        flick_plugins_guard_reset();
        if (bad || writes != (state != 0 && !busy)) _exit(1);
        _exit(verify_marker(busy ? initial[state] : "", busy));
    }
    int result = completed(child);
    if (close(fd) != 0) return 2;
    return result ? result : verify_marker(busy ? initial[state] : "", 0);
}
#else
static int exercise(int state, int repeat) {
    if (state == 1 || state == 2) {
        pid_t child = fork();
        if (!child) {
            flick_plugins_guard_begin();
            if (verify_marker(loading, 1)) _exit(1);
            if (state == 1) flick_plugins_guard_end();
            /* State 2 leaves cleanup to the OS on process exit. */
            _exit(0);
        }
        int result = completed(child);
        if (result) return result;
        if (verify_marker(state == 2 ? loading : "", 0)) return 1;
    } else if (state == 3) {
        flick_plugins_guard_begin();
        if (verify_marker(loading, 1)) return 1;
    } else if (g_file_test(marker, G_FILE_TEST_EXISTS)) {
        return 2;
    }
    if (state && !!flick_plugins_guard_tripped() != (state == 2)) return 1;
    for (int n = 0; n <= repeat; ++n) {
        flick_plugins_guard_reset();
        if (verify_marker(state == 3 ? loading : "", state == 3)) return 1;
    }
    if (state == 3) flick_plugins_guard_end();
    if (verify_marker("", 0)) return 1;
    /* A later process must be able to start and finish another load. */
    pid_t next = fork();
    if (!next) {
        if (flick_plugins_guard_tripped()) _exit(1);
        flick_plugins_guard_begin();
        if (verify_marker(loading, 1)) _exit(1);
        flick_plugins_guard_end();
        _exit(verify_marker("", 0));
    }
    return completed(next);
}
#endif

static int run_case(int first, int second) {
    pid_t child = fork();
    if (child) return completed(child);
    char state[] = "guard-state-XXXXXX";
    if (!mkdtemp(state)) _exit(2);
    char *root = realpath(state, NULL);
    if (!root || setenv("XDG_STATE_HOME", root, 1) ||
        strcmp(g_get_user_state_dir(), root)) _exit(2);
    char *dir = g_build_filename(root, "flickterm", NULL);
    if (g_mkdir(dir, 0700)) _exit(2);
    marker = g_build_filename(dir, "loading-plugins", NULL);
    int result = exercise(first, second);
    if (result == 0 && (unlink(marker) || rmdir(dir) || rmdir(root))) result = 2;
    _exit(result);
}

static int index_ok(const char *arg, int count) {
    return arg[0] >= '0' && arg[0] < '0' + count && arg[1] == '\0';
}

int main(int argc, char **argv) {
    if (argc == 3 && index_ok(argv[1], 4) && index_ok(argv[2], 2))
        return run_case(argv[1][0] - '0', argv[2][0] - '0');
    if (argc != 1) return 2;
    for (int first = 0; first < 4; ++first)
        for (int second = 0; second < 2; ++second) {
            int result = run_case(first, second);
            if (result) return result;
        }
    return 0;
}
