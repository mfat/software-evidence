/* Exercise application startup with simulated GTK, settings and plugin services. */
#include <stddef.h>
#include <string.h>

typedef struct { void *instance; int flags; } GApplication;
typedef GApplication FlickApplication;
typedef struct { int background; } GSettings;
typedef struct { const char *key; } GAction;
typedef struct { void (*startup)(GApplication *); } Parent;
enum { MISSING, OFF, ON, CONFIGS };
enum { SINGLE, SOCKET, SEPARATE, MODES };

static GApplication app;
static GSettings config;
static GAction scheme_action = {"color-scheme"}, controls_action = {"program-controls"};
static struct {
    int configured, events, parent, installed, started, hotkey, held, scheme, controls, bad;
    const char *mode;
} seen;

/* Unrelated visual setup and registration have no external effects. */
#define TRUE 1
#define FALSE 0
#define FLICK_APPLICATION(p) (p)
#define G_APPLICATION_CLASS(p) (&base)
#define G_APPLICATION_NON_UNIQUE 1
#define G_ACTION_MAP(p) (p)
#define g_autoptr(T) T *
#define flick_startup_step(...) ((void)0)
#define flick_diagnostics_start(...) ((void)0)
#define flick_hotkey_tidy_desktop_file() ((void)0)
static int app_css;
#define gtk_css_provider_new() 1
#define gtk_css_provider_load_from_string(...) ((void)0)
#define gtk_style_context_add_provider_for_display(...) ((void)0)
#define flick_resources_add_icons(...) ((void)0)
#define g_signal_connect_after(...) ((void)0)
#define g_action_map_add_action_entries(...) ((void)0)
#define g_signal_connect(...) ((void)0)
#define g_signal_connect_swapped(...) ((void)0)

static void parent_startup(GApplication *target) {
    if (target != &app) seen.bad = 1;
    seen.parent = ++seen.events;
}
static Parent base = {parent_startup};

static const char *g_getenv(const char *key) {
    if (strcmp(key, "FLICKTERM_STARTUP_TIME")) seen.bad = 1;
    return "1";
}
static int g_application_get_flags(GApplication *target) {
    if (target != &app) seen.bad = 1;
    return app.flags;
}
static void g_printerr(const char *format, const char *label) {
    (void)format;
    if (seen.mode) seen.bad = 1;
    seen.mode = label;
}

static GSettings *flick_application_get_settings(GApplication *target) {
    if (target != &app) seen.bad = 1;
    return seen.configured ? &config : NULL;
}
static GAction *g_settings_create_action(GSettings *settings, const char *key) {
    if (settings != &config) seen.bad = 1;
    if (!strcmp(key, controls_action.key)) return &controls_action;
    if (strcmp(key, scheme_action.key)) seen.bad = 1;
    return &scheme_action;
}
static void g_action_map_add_action(GApplication *target, GAction *action) {
    if (target != &app || seen.installed) seen.bad = 1;
    if (action == &controls_action) ++seen.controls;
    else if (action == &scheme_action) ++seen.scheme;
    else seen.bad = 1;
}

static void flick_plugin_host_install(void) { seen.installed = ++seen.events; }
static void flick_plugins_start(GApplication *target, int force) {
    if (target != &app || force) seen.bad = 1;
    seen.started = ++seen.events;
}
static void update_hotkey(GApplication *target) {
    if (target != &app) seen.bad = 1;
    seen.hotkey = ++seen.events;
}
static int run_in_background(GApplication *target) {
    if (target != &app || !seen.configured) seen.bad = 1;
    return config.background;
}
static void set_held(GApplication *target, int held) {
    if (target != &app || !held) seen.bad = 1;
    seen.held = ++seen.events;
}

#include "reviewed.inc"

static int check(int settings, int mode) {
    static const char *const labels[MODES] = {
        "single instance", "single instance, socket", "separate process"
    };
    memset(&seen, 0, sizeof seen);
    app.instance = mode == SOCKET ? &app : NULL;
    app.flags = mode == SEPARATE ? G_APPLICATION_NON_UNIQUE : 0;
    seen.configured = settings != MISSING;
    config.background = settings == ON;
    flick_application_startup(&app);

    return seen.bad || !seen.mode || strcmp(seen.mode, labels[mode]) ||
           seen.parent != 1 || seen.installed != 2 || seen.started != 3 ||
           seen.scheme != seen.configured || seen.controls != seen.configured ||
           seen.hotkey != (seen.configured ? 4 : 0) ||
           seen.held != (settings == ON ? 5 : 0) ||
           seen.events != 3 + seen.configured + (settings == ON);
}

static int valid(const char *arg, int count) {
    return arg[0] >= '0' && arg[0] < '0' + count && arg[1] == '\0';
}

int main(int argc, char **argv) {
    if (argc == 3 && valid(argv[1], CONFIGS) && valid(argv[2], MODES))
        return check(argv[1][0] - '0', argv[2][0] - '0');
    if (argc != 1) return 2;
    for (int settings = 0; settings < CONFIGS; ++settings)
        for (int mode = 0; mode < MODES; ++mode)
            if (check(settings, mode)) return 1;
    return 0;
}
