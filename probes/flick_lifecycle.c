/* Each test starts in a fresh process. No GTK, GLib or libpeas is linked.
 * The fixture records requests at their boundaries. Objects live until exit. */
#include <stdlib.h>
#include <string.h>

#define CHECK(ok) do { if (!(ok)) exit(1); } while (0)
#define COUNT(a) (sizeof(a) / sizeof((a)[0]))
#define TRUE 1
#define FALSE 0
#define G_SOURCE_REMOVE FALSE
#define G_SETTINGS_BIND_DEFAULT 0
#define g_debug(...) ((void)0)
#define g_message(...) ((void)0)
#define g_auto(T) T
#define g_autoptr(T) T *
#define g_new0(T, n) calloc(n, sizeof(T))
#define G_OBJECT(x) (x)
#define GTK_APPLICATION(x) (x)
#define GTK_WINDOW(x) (x)
#define FLICK_APPLICATION(x) (x)
#define FLICKTERM_APP_ADDIN(x) (x)
#define FLICKTERM_WINDOW_ADDIN(x) (x)
#define GINT_TO_POINTER(x) ((void *)(long)(x))

typedef void *gpointer;
typedef int gboolean, GtkGhosttyTerminal, GtkWidget, GPtrArray, GError;
typedef unsigned guint;
typedef unsigned long gulong;
typedef const char **GStrv;
typedef struct GList { void *data; struct GList *next; } GList;
typedef struct { const char *enabled[3]; } GSettings;
typedef struct { GList *windows; GSettings settings; } FlickApplication, GtkApplication, GApplication;
typedef struct { void *addins; int banner, auxiliary; } FlickWindow, GtkWindow;
typedef struct { const char *module; } PeasPluginInfo;
typedef struct { PeasPluginInfo *info; FlickWindow *window; int fresh; } GObject,
    FlicktermAppAddin, FlicktermWindowAddin;
typedef struct { GObject *items[2]; } PeasExtensionSet;
typedef struct { const char *loaded[3]; PeasExtensionSet *available; } PeasEngine;

static FlickApplication app;
static FlickWindow first, second, other = {.auxiliary = TRUE};
static GList tail = {&second, NULL}, middle = {&other, &tail}, windows = {&first, &middle};
static PeasPluginInfo alpha = {"alpha"}, beta = {"beta"};
static GObject a = {.info = &alpha}, b = {.info = &beta}, previous;
static GObject *active = &previous;
static PeasExtensionSet extensions = {{&a, &b}};
static PeasEngine fake = {{"alpha", "beta", NULL}, &extensions};

/* Keep object identity as well as call order, including nested callbacks. */
enum Kind { BEGIN, LOAD, PANES, UNLOAD, END, STOP, DISCONNECT, APP_UNLOAD,
            GUARD_BEGIN, GUARD_END, GUARD_RESET, CANCEL, SCHEDULE, HIDE,
            BIND, START, CLEAR, ENABLE, DISABLE, PREFERENCES };
static struct { enum Kind kind; void *target; } events[48];
static unsigned count;
static void record(enum Kind kind, void *target) {
    CHECK(count < COUNT(events));
    events[count].kind = kind;
    events[count++].target = target;
}
static void expect(unsigned i, enum Kind kind, void *target) {
    CHECK(i < count && events[i].kind == kind && events[i].target == target);
}

/* Fake timer. Only the test can fire the callback. */
static guint next_id, outstanding;
static gboolean (*timer)(gpointer);
static guint g_timeout_add_seconds(guint seconds, gboolean (*callback)(gpointer), gpointer data) {
    CHECK(seconds == 5 && data == NULL && outstanding == 0);
    timer = callback;
    record(SCHEDULE, NULL);
    return outstanding = ++next_id;
}
static void cancel(guint *id) {
    if (*id) {
        CHECK(*id == outstanding);
        record(CANCEL, NULL);
        outstanding = *id = 0;
        timer = NULL;
    }
}
#define g_clear_handle_id(id, fn) cancel(id)
#define flick_plugins_guard_begin() record(GUARD_BEGIN, NULL)
#define flick_plugins_guard_end() record(GUARD_END, NULL)
#define flick_plugins_guard_reset() record(GUARD_RESET, NULL)

/* Simulate extension lookup and enumeration without loading any modules. */
static PeasPluginInfo *peas_engine_get_plugin_info(PeasEngine *e, const char *module) {
    CHECK(e == &fake);
    if (!strcmp(module, alpha.module)) return &alpha;
    if (!strcmp(module, beta.module)) return &beta;
    return NULL;
}
static GObject *peas_extension_set_get_extension(PeasExtensionSet *set, PeasPluginInfo *info) {
    for (unsigned i = 0; i < COUNT(set->items); i++)
        if (set->items[i] && set->items[i]->info == info) return set->items[i];
    return NULL;
}
typedef void (*Visit)(PeasExtensionSet *, PeasPluginInfo *, GObject *, gpointer);
static void peas_extension_set_foreach(PeasExtensionSet *set, Visit visit, gpointer data) {
    for (unsigned i = 0; i < COUNT(set->items); i++) {
        GObject *obj = set->items[i];
        if (obj) visit(set, obj->info, obj, data);
    }
}
static PeasExtensionSet *take_set(PeasExtensionSet **ptr) {
    PeasExtensionSet *set = *ptr;
    *ptr = NULL;
    return set;
}
#define g_steal_pointer(ptr) take_set(ptr)
#define peas_engine_dup_loaded_plugins(e) ((e)->loaded)
#define peas_extension_set_new(e, type, arg) ((e)->available)
#define peas_plugin_info_get_module_name(info) ((info)->module)
#define peas_plugin_info_get_name(info) ((info)->module)

static void flick_plugin_host_begin(GObject *obj, FlickWindow *w, const char *module, const char *name) {
    CHECK(obj->info->module == module && name == module);
    obj->window = w;
    record(BEGIN, obj);
}
static GObject *flick_plugin_host_enter(GObject *obj) {
    GObject *old = active;
    active = obj;
    return old;
}
static void window_callback(enum Kind kind, GObject *obj, FlickWindow *w) {
    CHECK(active == obj && obj->window == w);
    record(kind, obj);
}
static void flick_plugin_host_end(GObject *obj) {
    CHECK(active == &previous);
    obj->window = NULL;
    record(END, obj);
}
#define flickterm_window_addin_load(x,w) window_callback(LOAD,x,w)
#define flickterm_window_addin_unload(x,w) window_callback(UNLOAD,x,w)
#define flickterm_window_addin_get_window(x) ((x)->window)
static void flickterm_app_addin_unload(GObject *obj, FlickApplication *owner) {
    CHECK(owner == &app);
    record(APP_UNLOAD, obj);
}
static GtkWidget panel;
static GtkWidget *flickterm_app_addin_create_preferences(GObject *obj) {
    record(PREFERENCES, obj);
    return &panel;
}

static void *g_object_get_data(FlickWindow *w, const char *key) {
    CHECK(!strcmp(key, "flick-addins"));
    return w->addins;
}
static void g_object_set_data(GObject *obj, const char *key, void *value) {
    CHECK(!strcmp(key, "flick-new"));
    obj->fresh = value != NULL;
}
#define g_object_set_data_full(w,key,value,fn) ((w)->addins = (value))
#define g_object_ref(w) ((void)0)
#define g_object_unref(w) ((void)0)
#define g_ptr_array_new_with_free_func(fn) NULL
#define on_panes_changed(x) record(PANES, x)
#define addins_stop(x) record(STOP, x)
#define g_signal_connect(...) ((void)0)
#define g_signal_connect_swapped(...) ((void)0)
#define g_signal_connect_object(...) ((void)0)
#define g_signal_handlers_disconnect_by_data(obj,data) record(DISCONNECT, obj)
#define gtk_application_get_windows(owner) (((GtkApplication *)(owner))->windows)
#define FLICK_IS_WINDOW(w) (!((FlickWindow *)(w))->auxiliary)
#define flick_window_get_banner(w) (&((FlickWindow *)(w))->banner)
#define pause_notice(owner,w) ((w)->banner = TRUE)
static void adw_banner_set_revealed(int *banner, gboolean state) {
    CHECK(!state);
    *banner = state;
    record(HIDE, banner);
}

/* Observe settings requests. No signal delivery or persistent storage. */
#define flick_application_get_settings(owner) (&(owner)->settings)
#define g_clear_signal_handler(ptr,settings) (*(ptr) = 0)
static GStrv g_settings_get_strv(GSettings *settings, const char *key) {
    CHECK(!strcmp(key, "enabled-plugins"));
    return settings->enabled;
}
static void g_settings_set_strv(GSettings *settings, const char *key, const char **list) {
    CHECK(!strcmp(key, "enabled-plugins") && !list[0]);
    settings->enabled[0] = NULL;
    record(CLEAR, settings);
}
static void g_settings_bind(GSettings *settings, const char *key, PeasEngine *e,
                            const char *property, int flags) {
    CHECK(!strcmp(key, "enabled-plugins") && !strcmp(property, "loaded-plugins") && e == &fake);
    record(BIND, settings);
}
static void flick_plugins_start(FlickApplication *owner, gboolean force) {
    CHECK(owner == &app && force);
    record(START, owner);
}
#define peas_engine_load_plugin(e,info) (record(ENABLE, info), TRUE)
#define peas_engine_unload_plugin(e,info) (record(DISABLE, info), TRUE)
#define peas_plugin_info_is_available(info,err) ((void)(err))

#include "reviewed.inc"

static void attach_window(void) {
    engine = NULL;
    flick_plugins_attach(&first);
    CHECK(!first.addins && count == 0);
    engine = &fake;
    flick_plugins_attach(&first);
    Addins *x = first.addins;
    CHECK(x && x->window == &first && x->set == &extensions);
    CHECK(a.window == &first && b.window == &first && count == 9);
    expect(3, LOAD, &a);
    expect(6, LOAD, &b);
    flick_plugins_attach(&first);
    CHECK(first.addins == x && count == 9);
}

static void load_context(void) {
    Addins x = {.window = &first, .set = &extensions};
    first.addins = &x;
    addin_load(&extensions, &alpha, &a, &first);
    CHECK(a.window == &first && a.fresh && active == &previous && count == 3);
    expect(0, BEGIN, &a);
    expect(1, LOAD, &a);
    expect(2, PANES, &x);
    addin_load(&extensions, &beta, &b, &second);
    CHECK(b.window == &second && b.fresh && active == &previous && count == 5);
    expect(3, BEGIN, &b);
    expect(4, LOAD, &b);
}

static void close_window(void) {
    Addins x = {.window = &first, .set = &extensions};
    first.addins = &x;
    a.window = b.window = &first;
    on_window_removed(&app, &second, &first);
    CHECK(x.set == &extensions && count == 0);
    on_window_removed(&app, &first, &first);
    CHECK(!x.set && !a.window && !b.window && count == 7);
    expect(0, STOP, &x);
    expect(1, DISCONNECT, &first);
    expect(2, DISCONNECT, &extensions);
    expect(3, UNLOAD, &a);
    expect(5, UNLOAD, &b);
    on_window_removed(&app, &first, &first);
    CHECK(count == 7);
}

static void detached(void) {
    a.window = &first;
    addin_unload(&extensions, &alpha, &a, &first);
    CHECK(count == 2 && active == &previous && !a.window);
    expect(0, UNLOAD, &a);
    expect(1, END, &a);
    addin_unload(&extensions, &alpha, &a, &first);
    CHECK(count == 2 && active == &previous);
}

static void disable_order(void) {
    GObject a2 = {&alpha, &second}, global = {.info = &alpha};
    PeasExtensionSet extra = {{&a2}};
    Addins x = {.window = &first, .set = &extensions}, y = {.window = &second, .set = &extra};
    first.addins = &x;
    second.addins = &y;
    a.window = b.window = &first;
    app.windows = &windows;
    app_addin_unload(NULL, &alpha, &global, &app);
    CHECK(count == 5 && b.window == &first && !a.window && !a2.window);
    expect(0, UNLOAD, &a);
    expect(2, UNLOAD, &a2);
    expect(4, APP_UNLOAD, &global);
}

static void shutdown_app(void) {
    app_addins = &extensions;
    loading();
    on_shutdown(&app, NULL);
    CHECK(!app_addins && !settling && !outstanding && count == 7);
    expect(2, CANCEL, NULL);
    expect(3, GUARD_END, NULL);
    expect(4, DISCONNECT, &extensions);
    expect(5, APP_UNLOAD, &a);
    expect(6, APP_UNLOAD, &b);
    on_shutdown(&app, NULL);
    CHECK(count == 8);
    expect(7, GUARD_END, NULL);
}

static void settle_timer(void) {
    loading();
    guint old = settling;
    CHECK(old && old == outstanding && count == 2);
    expect(0, GUARD_BEGIN, NULL);
    expect(1, SCHEDULE, NULL);
    loading();
    CHECK(timer && outstanding == settling && settling != old && count == 5);
    expect(2, GUARD_BEGIN, NULL);
    expect(3, CANCEL, NULL);
    expect(4, SCHEDULE, NULL);
    outstanding = 0;
    CHECK(timer(NULL) == G_SOURCE_REMOVE && !settling && count == 6);
    expect(5, GUARD_END, NULL);
}

static void resume_plugins(void) {
    app.windows = &windows;
    app.settings.enabled[0] = alpha.module;
    first.banner = second.banner = other.banner = TRUE;
    paused = TRUE;
    paused_changed = 7;
    resume(&app);
    CHECK(!paused && !paused_changed && !first.banner && !second.banner && other.banner);
    CHECK(count == 6 && app.settings.enabled[0] == alpha.module);
    expect(0, HIDE, &first.banner);
    expect(1, HIDE, &second.banner);
    expect(2, GUARD_RESET, NULL);
    expect(3, GUARD_BEGIN, NULL);
    expect(4, SCHEDULE, NULL);
    expect(5, BIND, &app.settings);
    resume(&app);
    CHECK(count == 6);
}

static void preferences(void) {
    PeasExtensionSet one = {{&a}};
    app_addins = &one;
    CHECK(flick_plugins_create_preferences(beta.module) == NULL && count == 0);
    CHECK(flick_plugins_create_preferences(alpha.module) == &panel && count == 1);
    expect(0, PREFERENCES, &a);
    app_addins = NULL;
    CHECK(flick_plugins_create_preferences(alpha.module) == NULL && count == 1);
}

static void paused_choice(void) {
    paused = TRUE;
    app.settings.enabled[0] = beta.module;
    CHECK(!flick_plugins_set_enabled(&app, "unknown", TRUE));
    CHECK(paused && app.settings.enabled[0] == beta.module && count == 1);
    expect(0, START, &app);
    CHECK(flick_plugins_set_enabled(&app, alpha.module, TRUE));
    CHECK(!paused && !app.settings.enabled[0] && count == 8);
    expect(1, START, &app);
    expect(2, CLEAR, &app.settings);
    expect(3, GUARD_RESET, NULL);
    expect(4, BIND, &app.settings);
    expect(5, GUARD_BEGIN, NULL);
    expect(6, SCHEDULE, NULL);
    expect(7, ENABLE, &alpha);
}

int main(int argc, char **argv) {
    static const struct { const char *id; void (*test)(void); } cases[] = {
        {"plugin-attach-window", attach_window}, {"plugin-load-context", load_context},
        {"plugin-close-window", close_window}, {"plugin-detached", detached},
        {"plugin-disable-order", disable_order}, {"plugin-app-shutdown", shutdown_app},
        {"plugin-settle-timer", settle_timer}, {"plugin-resume", resume_plugins},
        {"plugin-preferences", preferences}, {"plugin-paused-choice", paused_choice},
    };
    if (argc != 2) return 2;
    engine = &fake;
    for (unsigned i = 0; i < COUNT(cases); i++) {
        if (!strcmp(argv[1], cases[i].id)) {
            cases[i].test();
            return 0;
        }
    }
    return 2;
}
