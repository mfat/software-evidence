/* Flickterm plugin dialog. Only the reviewed response callback runs.
 * In-memory recorders stand in for GTK, the plugin engine and the catalog. */
#include <stddef.h>
#include <string.h>

typedef struct { const char *website; int loaded; } PeasPluginInfo;
typedef struct { PeasPluginInfo *info; const char *module; } AdwAlertDialog;
typedef struct { void *window; void *app; } Page;
typedef struct { const char *address; } GtkUriLauncher;
typedef struct { const char *message; } GError;

#define G_OBJECT(x) (x)
#define GTK_WINDOW(x) (x)
#define g_autoptr(T) T *
#define g_str_equal(a,b) (strcmp((a), (b)) == 0)
#define FALSE 0

enum { WEBSITE, CLOSE, REMOVE, ACTIONS };
enum { MISSING, UNLOADED, LOADED, STATES };

static PeasPluginInfo info = {"https://plugin.invalid/details", 0};
static AdwAlertDialog dialog = {NULL, "fixture"};
static Page page = {&dialog, &info};
static GtkUriLauncher launcher;
static struct {
    unsigned events, created, launched, disabled, removed, scanned, installed, more;
    int invalid;
} seen;

static PeasPluginInfo *info_of(Page *owner, AdwAlertDialog *source) {
    if (owner != &page || source != &dialog) seen.invalid = 1;
    return dialog.info;
}

static const char *g_object_get_data(AdwAlertDialog *source, const char *key) {
    if (source != &dialog || strcmp(key, "flick-module")) seen.invalid = 1;
    return dialog.module;
}

static const char *peas_plugin_info_get_website(PeasPluginInfo *plugin) {
    if (!plugin || plugin != dialog.info) seen.invalid = 1;
    return info.website;
}

static GtkUriLauncher *gtk_uri_launcher_new(const char *address) {
    seen.created = ++seen.events;
    launcher.address = address;
    return &launcher;
}

static void gtk_uri_launcher_launch(GtkUriLauncher *handle, void *window, void *cancel,
                                    void *callback, void *data) {
    if (handle != &launcher || !handle->address || strcmp(handle->address, info.website)
        || window != page.window || cancel || callback || data) seen.invalid = 1;
    seen.launched = ++seen.events;
}

static int peas_plugin_info_is_loaded(PeasPluginInfo *plugin) {
    if (!plugin || plugin != dialog.info) seen.invalid = 1;
    return info.loaded;
}

static void flick_plugins_set_enabled(void *app, const char *module, int enabled) {
    if (app != page.app || module != dialog.module || enabled) seen.invalid = 1;
    seen.disabled = ++seen.events;
}

static int flick_plugin_catalog_remove(const char *module, GError **error) {
    if (module != dialog.module || !error || *error) seen.invalid = 1;
    seen.removed = ++seen.events;
    return 1;
}

#define g_message(...) (seen.invalid = 1)
static void flick_plugins_rescan(void) { seen.scanned = ++seen.events; }
static void fill_installed(Page *owner) {
    if (owner != &page) seen.invalid = 1;
    seen.installed = ++seen.events;
}
static void fill_more(Page *owner) {
    if (owner != &page) seen.invalid = 1;
    seen.more = ++seen.events;
}

#include "reviewed.inc"

static int check(int action, int state) {
    static const char *const responses[ACTIONS] = {"website", "close", "remove"};
    memset(&seen, 0, sizeof seen);
    launcher.address = NULL;
    dialog.info = state == MISSING ? NULL : &info;
    info.loaded = state == LOADED;
    on_details_response(&dialog, responses[action], &page);
    if (seen.invalid) return 1;

    /* Event positions plus the total distinguish skipped, reordered and repeated calls. */
    if (action == WEBSITE && state != MISSING)
        return !(seen.created == 1 && seen.launched == 2 && seen.events == 2);
    if (action == REMOVE) {
        unsigned offset = state == LOADED ? 1 : 0;
        return !(seen.disabled == offset && seen.removed == offset + 1
                 && seen.scanned == offset + 2 && seen.installed == offset + 3
                 && seen.more == offset + 4 && seen.events == offset + 4);
    }
    return seen.events != 0;
}

static int valid(const char *arg, int count) {
    return arg[0] >= '0' && arg[0] < '0' + count && arg[1] == '\0';
}

int main(int argc, char **argv) {
    if (argc == 3 && valid(argv[1], ACTIONS) && valid(argv[2], STATES))
        return check(argv[1][0] - '0', argv[2][0] - '0');
    if (argc != 1) return 2;
    for (int action = 0; action < ACTIONS; ++action)
        for (int state = 0; state < STATES; ++state)
            if (check(action, state)) return 1;
    return 0;
}
