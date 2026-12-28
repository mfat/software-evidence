/* Record only the GTK requests made by the release's file-link handler. */
#include <stddef.h>
#include <string.h>

typedef int gboolean;
typedef struct { int window; } GtkRoot;
typedef GtkRoot GtkWindow;
typedef struct { GtkRoot *root; } GtkWidget;
typedef struct { GtkWidget *pane; } Menu;
typedef struct { const char *path; } GFile;
typedef struct { GFile *file; } GtkFileLauncher;
#define g_autoptr(T) T *
#define GTK_IS_WINDOW(p) ((p) && (p)->window)
#define GTK_WINDOW(p) (p)
#define g_debug(...) ((void)0)

enum { WINDOW, OTHER_ROOT, NO_ROOT, ROOT_COUNT };
static GtkRoot parent;
static GtkWidget pane;
static Menu menu = {&pane};
static GFile sample;
static GtkFileLauncher handle;
static struct {
    const char *path;
    GtkWindow *window;
    int runnable, created, prepared, checked, shown, opened, bad;
} seen;

static GFile *g_file_new_for_path(const char *path) {
    if (!path || strcmp(path, seen.path)) seen.bad = 1;
    sample.path = path;
    ++seen.created;
    return &sample;
}

static GtkFileLauncher *gtk_file_launcher_new(GFile *file) {
    if (file != &sample || !seen.created) seen.bad = 1;
    handle.file = file;
    ++seen.prepared;
    return &handle;
}

static GtkRoot *gtk_widget_get_root(GtkWidget *widget) {
    if (widget != &pane) seen.bad = 1;
    return pane.root;
}

static int flick_link_can_run(const char *path) {
    if (!path || strcmp(path, seen.path)) seen.bad = 1;
    ++seen.checked;
    return seen.runnable;
}

static void record(GtkFileLauncher *launcher, GtkWindow *window,
                   void *cancel, void *done, void *data) {
    if (launcher != &handle || window != seen.window || cancel || done || data ||
        !seen.checked || !seen.prepared || handle.file != &sample ||
        !sample.path || strcmp(sample.path, seen.path)) seen.bad = 1;
}

static void gtk_file_launcher_open_containing_folder(GtkFileLauncher *launcher,
        GtkWindow *window, void *cancel, void *done, void *data) {
    record(launcher, window, cancel, done, data);
    ++seen.shown;
}

static void gtk_file_launcher_launch(GtkFileLauncher *launcher,
        GtkWindow *window, void *cancel, void *done, void *data) {
    record(launcher, window, cancel, done, data);
    ++seen.opened;
}

#include "reviewed.inc"

static int check(int runnable, int root, int spaced) {
    memset(&seen, 0, sizeof seen);
    seen.runnable = runnable;
    seen.path = spaced ? "/sample/two words" : "/sample/one";
    pane.root = root == NO_ROOT ? NULL : &parent;
    parent.window = root == WINDOW;
    seen.window = root == WINDOW ? &parent : NULL;
    open_file(&menu, seen.path);
    return seen.bad || seen.created != 1 || seen.prepared != 1 || seen.checked != 1 ||
           seen.shown != runnable || seen.opened != 1 - runnable;
}

static int valid(const char *arg, int count) {
    return arg[0] >= '0' && arg[0] < '0' + count && arg[1] == '\0';
}

int main(int argc, char **argv) {
    if (argc == 4 && valid(argv[1], 2) && valid(argv[2], ROOT_COUNT) && valid(argv[3], 2))
        return check(argv[1][0] - '0', argv[2][0] - '0', argv[3][0] - '0');
    if (argc != 1) return 2;
    for (int runs = 0; runs < 2; ++runs)
        for (int root = 0; root < ROOT_COUNT; ++root)
            for (int spaced = 0; spaced < 2; ++spaced)
                if (check(runs, root, spaced)) return 1;
    return 0;
}
