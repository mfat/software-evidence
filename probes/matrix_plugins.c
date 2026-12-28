/* One event recorder for Flickterm's application addins, shutdown and engine
 * startup. Only the bound release excerpt enters this translation unit. */
#include <stddef.h>
#include <string.h>

#if !defined(EVIDENCE_TARGET) || EVIDENCE_TARGET < 1 || EVIDENCE_TARGET > 6
#error "Unknown plugin test target"
#endif

typedef void *gpointer;
typedef int PeasExtensionSet, GApplication;
#define TRUE 1
#define FALSE 0
#define g_debug(...) ((void)0)
#define g_autoptr(T) T *

/* Compare every call, recipient and order, including repeated requests. */
enum action { LOAD, CANCEL, END, DISCONNECT, ENUMERATE, START, WRITE, RESET,
              INSPECT, WAIT, FOLLOW, ATTACH };
typedef struct { enum action action; void *recipient; } Event;
static Event trace[24];
static size_t count, cursor;
static int bad;
static void record(enum action action, void *recipient) {
    if (count == sizeof trace / sizeof *trace) bad = 1;
    else trace[count++] = (Event){action, recipient};
}
static void expect(enum action action, void *recipient) {
    if (cursor >= count || trace[cursor].action != action ||
        trace[cursor].recipient != recipient) bad = 1;
    else ++cursor;
}

#if EVIDENCE_TARGET == 1
enum { FIRST = 2, SECOND = 2, THIRD = 2 };
typedef int GObject, PeasPluginInfo;
static GApplication apps[2], *caller;
static GObject extensions[2];
#define FLICKTERM_APP_ADDIN(x) (x)
static void flickterm_app_addin_load(GObject *addin, GApplication *app) {
    if (app != caller) bad = 1;
    record(LOAD, addin);
}

#elif EVIDENCE_TARGET == 2
enum { FIRST = 2, SECOND = 2, THIRD = 2 };
static GApplication app;
static PeasExtensionSet set, *app_addins;
static unsigned settling;
static PeasExtensionSet *take(PeasExtensionSet **p) {
    PeasExtensionSet *s = *p;
    *p = NULL;
    return s;
}
static void clear(unsigned *id) {
    if (*id) record(CANCEL, id);
    *id = 0;
}
#define g_steal_pointer(p) take(p)
#define g_clear_handle_id(p, fn) clear(p)
#define flick_plugins_guard_end() record(END, NULL)
#define g_signal_handlers_disconnect_by_data(s, p) notify(DISCONNECT, s, p)
#define peas_extension_set_foreach(s, fn, p) notify(ENUMERATE, s, p)
static void notify(enum action action, PeasExtensionSet *s, GApplication *a) {
    if (a != &app || app_addins != NULL) bad = 1;
    record(action, s);
}

#else
/* Targets 3–6 run the very same startup routine with different input domains.
 * The list case includes its actual caller. No files or settings are read. */
#if EVIDENCE_TARGET == 5
enum { FIRST = 4, SECOND = 3, THIRD = 1 };
#elif EVIDENCE_TARGET == 6
enum { FIRST = 3, SECOND = 2, THIRD = 2 };
#else
enum { FIRST = 4, SECOND = 2, THIRD = 2 };
#endif
typedef int FlickApplication, PeasEngine, GListModel, gboolean, GSettings, GVariant;
typedef unsigned guint;
typedef const char **GStrv;
typedef struct GList { void *data; struct GList *next; } GList;
typedef struct { const char *dir; } PeasPluginInfo;
enum preference { MISSING, EMPTY, ENABLED, DEFAULTS, SHADOWED, READ_ONLY };
static struct { enum preference preference; int tripped; GList *windows; } fixture;
static FlickApplication app;
static GSettings settings_stub;
static GVariant saved;
static PeasEngine fake, *engine;
static PeasExtensionSet extensions, *app_addins;
static int paused, paused_changed;
static int first_window, second_window;
#if EVIDENCE_TARGET == 5
static int other;
static GList second = { &second_window, NULL }, foreign = { &other, &second },
             first = { &first_window, NULL }, both = { &first_window, &second };
#endif
static const char *none[] = {NULL}, *enabled_names[] = {"custom", NULL};
static PeasPluginInfo bundled_plugin = {"bundle/snippets"}, user_plugin = {"user/snippets"};

#define g_auto(T) T
#define g_autofree
#define g_message(...) ((void)0)
#define G_N_ELEMENTS(a) (sizeof(a) / sizeof((a)[0]))
#define g_getenv(key) NULL
#define g_strdup(s) ((char *)(s))
#define G_LIST_MODEL(e) (e)
#define GTK_APPLICATION(a) (a)
#define FLICK_IS_WINDOW(p) ((p) == &first_window || (p) == &second_window)
#define flick_application_get_settings(a) (fixture.preference == MISSING ? NULL : &settings_stub)
#define g_settings_get_strv(s, key) (fixture.preference == ENABLED ? enabled_names : none)
#define g_settings_get_user_value(s, key) (fixture.preference == EMPTY ? &saved : NULL)
#define g_settings_is_writable(s, key) (fixture.preference != READ_ONLY)
#define g_file_test(path, kind) ((path) != NULL)
#define PRIVATE_TYPELIB_DIR "types"
#define PLUGINS_DIR "bundle"
#define PRIVATE_PYTHON_DIR "python"
#define flick_bundle_installed_path(s) (s)
#define flick_bundle_setup_plugins(dir) ((void)(dir))
#define flick_bundle_setup_python(dir) ((void)(dir))
#define g_get_user_data_dir() "user"
#define g_build_filename(base, module, ...) join(base, module)
static char *join(const char *base, const char *module) {
    if (!strcmp(base, "bundle") && !strcmp(module, "snippets")) return "bundle/snippets";
    return "other";
}
#define g_str_equal(a, b) (strcmp(a, b) == 0)
#define peas_engine_get_default() (record(START, &fake), &fake)
#define peas_engine_enable_loader(...) ((void)0)
#define peas_engine_add_search_path(e, p, d) ((void)(p))
#define peas_extension_set_new(...) (&extensions)
#define g_signal_connect(...) ((void)0)
#define g_signal_connect_after(...) ((void)0)
#define g_signal_connect_swapped(s, name, fn, a) (record(WAIT, a), 1)
static PeasPluginInfo *peas_engine_get_plugin_info(PeasEngine *e, const char *name) {
    if (e != &fake) bad = 1;
    if (strcmp(name, "snippets")) return NULL;
    return fixture.preference == SHADOWED ? &user_plugin : &bundled_plugin;
}
#define peas_plugin_info_get_module_dir(info) ((info)->dir)
static void g_settings_set_strv(GSettings *s, const char *key, const char **value) {
    if (strcmp(key, "enabled-plugins")) bad = 1;
    if (fixture.preference == SHADOWED) {
        if (value[0]) bad = 1;
    } else if (!value[0] || strcmp(value[0], "snippets") || value[1]) bad = 1;
    record(WRITE, s);
}
#define flick_plugins_guard_reset() record(RESET, NULL)
#define flick_plugins_guard_tripped() (record(INSPECT, NULL), fixture.tripped)
#define follow_setting(s) record(FOLLOW, s)
#define gtk_application_get_windows(a) windows(a)
static GList *windows(FlickApplication *a) {
    if (a != &app) bad = 1;
    return fixture.windows;
}
#define flick_plugins_attach(w) record(ATTACH, w)
#endif

/* Framework callbacks in the extracted code deliberately ignore some arguments. */
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-parameter"
#include "reviewed.inc"
#pragma GCC diagnostic pop

static int check(int x, int y, int z) {
    bad = 0;
    count = cursor = 0;
#if EVIDENCE_TARGET == 1
    caller = &apps[x];
    PeasExtensionSet set = 0;
    PeasPluginInfo info = 0;
    for (int i = 0; i <= z; ++i) {
        app_addin_load(&set, &info, &extensions[y], caller);
        expect(LOAD, &extensions[y]);
    }
#elif EVIDENCE_TARGET == 2
    app_addins = x ? &set : NULL;
    settling = y ? 9 : 0;
    for (int i = 0; i <= z; ++i) {
        on_shutdown(&app, NULL);
        if (!i && y) expect(CANCEL, &settling);
        expect(END, NULL);
        if (!i && x) {
            expect(DISCONNECT, &set);
            expect(ENUMERATE, &set);
        }
        if (app_addins || settling) bad = 1;
    }
#else
    int start, reset = 0, inspect = 0, write_defaults = 0;
    fixture.windows = NULL;
    fixture.tripped = z;
    paused = paused_changed = 0;
    engine = NULL;
    app_addins = NULL;
#if EVIDENCE_TARGET == 3
    static const enum preference prefs[] = {MISSING, EMPTY, ENABLED, DEFAULTS};
    fixture.preference = prefs[x];
    start = x >= 2 || y;
    reset = x == 1 && y;
    inspect = x >= 2;
    write_defaults = x == 3;
    flick_plugins_start(&app, y);
#elif EVIDENCE_TARGET == 4
    static const enum preference prefs[] = {DEFAULTS, SHADOWED, EMPTY, READ_ONLY};
    fixture.preference = prefs[x];
    start = x < 2 || y;
    reset = x >= 2 && y;
    inspect = write_defaults = x < 2;
    flick_plugins_start(&app, y);
#elif EVIDENCE_TARGET == 5
    (void)z;
    GList *lists[] = {NULL, &first, &foreign, &both};
    fixture.preference = ENABLED;
    fixture.windows = lists[x];
    fixture.tripped = y == 2;
    if (!y) engine = &fake;
    start = inspect = y != 0;
    flick_plugins_start(&app, FALSE);
#elif EVIDENCE_TARGET == 6
    static const enum preference prefs[] = {MISSING, EMPTY, ENABLED};
    fixture.preference = prefs[x];
    fixture.tripped = 0;
    if (y) engine = &fake;
    start = !y;
    reset = start && x == 1;
    inspect = start && x == 2;
    for (int i = 0; i <= z; ++i)
        if (flick_plugins_get_list(&app) != &fake) bad = 1;
#endif
    if (start) {
        expect(START, &fake);
        if (write_defaults) expect(WRITE, &settings_stub);
        if (reset) expect(RESET, NULL);
        if (inspect) expect(INSPECT, NULL);
        if (inspect && fixture.tripped) expect(WAIT, &app);
        else if (fixture.preference != MISSING) expect(FOLLOW, &settings_stub);
#if EVIDENCE_TARGET == 5
        if (x == 1 || x == 3) expect(ATTACH, &first_window);
        if (x >= 2) expect(ATTACH, &second_window);
#endif
    }
    if ((inspect && fixture.tripped) != paused || paused_changed != paused ||
        app_addins != (start ? &extensions : NULL)) bad = 1;
#endif
    return bad || count != cursor;
}

static int valid(const char *p, int n) {
    return p[0] >= '0' && p[0] < '0' + n && p[1] == '\0';
}

int main(int argc, char **argv) {
    if (argc == (THIRD == 1 ? 3 : 4) &&
        valid(argv[1], FIRST) && valid(argv[2], SECOND) &&
        (THIRD == 1 || valid(argv[3], THIRD)))
        return check(argv[1][0] - '0', argv[2][0] - '0', THIRD == 1 ? 0 : argv[3][0] - '0');
    if (argc != 1) return 2;
    for (int x = 0; x < FIRST; ++x)
        for (int y = 0; y < SECOND; ++y)
            for (int z = 0; z < THIRD; ++z)
                if (check(x, y, z)) return 1;
    return 0;
}
