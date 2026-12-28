/* Flickterm 0.1.16. Record requests made by three preferences callbacks.
 * No GUI, real catalog, plugin engine, network or filesystem operations. */
#include <stdlib.h>
#include <string.h>

typedef int gboolean;
typedef void GParamSpec, GObject;
typedef void *gpointer;
typedef struct { int loaded; } PeasPluginInfo;
typedef struct { char *module; PeasPluginInfo *info; } GtkWidget, AdwAlertDialog;
typedef struct { GtkWidget *row; int active; } GtkSwitch;
typedef struct { int app, window; } Page;
typedef struct { int cancelled; } GError;
typedef struct { int done, cancelled; GError *error; } GAsyncResult;
typedef void GtkUriLauncher;
#define TRUE 1
#define FALSE 0
#define _(x) (x)
#define GTK_WIDGET(x) (x)
#define G_OBJECT(x) (x)
#define G_TASK(x) (x)
#define g_autoptr(T) T *
#define g_str_equal(a,b) (strcmp((a),(b)) == 0)
#define gtk_widget_get_ancestor(toggle,type) ((toggle)->row)
#define gtk_switch_get_active(toggle) ((toggle)->active)
#define info_of(page,dialog) ((dialog)->info)
#define peas_plugin_info_is_loaded(info) ((info)->loaded)
#define gtk_uri_launcher_new(website) NULL
#define gtk_uri_launcher_launch(launcher,...) ((void)(launcher), event("unexpected launch"))
#define g_task_get_cancellable(task) (task)
#define g_cancellable_is_cancelled(task) ((task)->cancelled)
#define g_error_matches(error,domain,code) ((error) && (error)->cancelled)
#define adw_toast_new(text) (text)
#define g_message(...) event("error")
#define g_debug(...) ((void)0)
#define g_free(ptr) ((void)(ptr)) /* The synthetic fixture owns these fields. */

static Page screen = {21, 42};
static int allow_toggle = 1, allow_remove = 1;
static GError problem = {0}, cancelled = {1};
static char trace[256];

static void event(const char *name) {
    if (strlen(trace) + strlen(name) + 2 > sizeof trace) exit(1);
    if (*trace) strcat(trace, " ");
    strcat(trace, name);
}

static int observed(const char *expected) {
    int matches = !strcmp(trace, expected);
    trace[0] = 0;
    return matches;
}

static const char *g_object_get_data(GtkWidget *row, const char *key) {
    if (strcmp(key, "flick-module")) exit(1);
    return row->module;
}

static int flick_plugins_set_enabled(int app, const char *module, int enabled) {
    if (app != screen.app || strcmp(module, "demo")) exit(1);
    event(enabled ? "enable" : "disable");
    return allow_toggle;
}

static void sync_row(Page *page, GtkWidget *row) {
    if (page != &screen || strcmp(row->module, "demo")) exit(1);
    event("sync");
}

static void flick_preferences_add_toast(int window, const char *text) {
    if (window != screen.window) exit(1);
    event(text);
}

static int flick_plugin_catalog_remove(const char *module, GError **error) {
    if (strcmp(module, "demo")) exit(1);
    event("remove");
    if (!allow_remove) *error = &problem;
    return allow_remove;
}

static int flick_plugin_catalog_install_finish(GAsyncResult *result, GError **error) {
    *error = result->error;
    return result->done;
}

static void flick_plugins_rescan(void) { event("rescan"); }
static void fill_installed(Page *page) { event(page == &screen ? "installed" : "wrong"); }
static void fill_more(Page *page) { event(page == &screen ? "more" : "wrong"); }

#include "reviewed.inc"

static int toggles(void) {
    GtkWidget row = {"demo", NULL};
    GtkSwitch toggle = {&row, 0};
    allow_toggle = 0;
    on_switch(&toggle, NULL, &screen);
    if (!observed("disable sync This plugin could not be turned off")) return 0;
    toggle.active = 1;
    on_switch(&toggle, NULL, &screen);
    if (!observed("enable sync")) return 0;
    allow_toggle = 1;
    toggle.active = 0;
    on_switch(&toggle, NULL, &screen);
    return observed("disable");
}

static int disable_first(void) {
    PeasPluginInfo info = {1};
    AdwAlertDialog dialog = {"demo", &info};
    on_details_response(&dialog, "remove", &screen);
    if (!observed("disable remove rescan installed more")) return 0;
    allow_toggle = 0;
    on_details_response(&dialog, "remove", &screen);
    if (!observed("disable remove rescan installed more")) return 0;
    info.loaded = 0;
    on_details_response(&dialog, "remove", &screen);
    return observed("remove rescan installed more");
}

static int refresh_lists(void) {
    PeasPluginInfo info = {0};
    AdwAlertDialog dialog = {"demo", &info};
    allow_remove = 0;
    on_details_response(&dialog, "remove", &screen);
    if (!observed("remove error rescan installed more")) return 0;
    allow_remove = 1;
    on_details_response(&dialog, "remove", &screen);
    if (!observed("remove rescan installed more")) return 0;
    on_details_response(&dialog, "close", &screen);
    return observed("");
}

static int installation(void) {
    Install install = {&screen, "demo", TRUE};
    GAsyncResult result = {1, 0, NULL};
    on_installed(NULL, &result, &install);
    if (!observed("rescan Restart Flickterm to use the new version installed more")) return 0;
    result.cancelled = 1;
    on_installed(NULL, &result, &install);
    if (!observed("")) return 0;
    result = (GAsyncResult){0, 0, &cancelled};
    on_installed(NULL, &result, &install);
    if (!observed("")) return 0;
    result.error = &problem;
    on_installed(NULL, &result, &install);
    return observed("error The plugin could not be installed more");
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    if (!strcmp(argv[1], "plugin-switch-rejected")) return !toggles();
    if (!strcmp(argv[1], "plugin-disable-before-removal")) return !disable_first();
    if (!strcmp(argv[1], "plugin-removal-refresh")) return !refresh_lists();
    if (!strcmp(argv[1], "plugin-install-cancel")) return !installation();
    return 2;
}
