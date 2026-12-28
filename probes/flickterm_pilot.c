/* Test doubles for the pinned excerpts. No GUI or plugin library is linked.
 * Every test gets its own process. Borrowed fixture data lasts until exit. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(ok) do { if (!(ok)) exit(1); } while (0)
#define COUNT(a) (sizeof(a) / sizeof((a)[0]))
#define TRUE 1
#define FALSE 0
#define _(x) (x)
#define g_debug(...) ((void)0)
#define g_message(...) ((void)0)
#define g_autofree
#define g_autoptr(T) __attribute__((unused)) T *
#define g_object_ref(x) (x)
#define g_free(x) ((void)0)
#define g_strdup(x) ((char *)(x))
#define g_steal_pointer(p) (*(p))
#define GTK_WIDGET(x) (x)
typedef void *gpointer;
typedef unsigned guint;
typedef int gboolean;

static int same(const char *a, const char *b) {
    return a == b || (a && b && strcmp(a, b) == 0);
}
#define g_strcmp0(a, b) (!same(a, b))

/* Simple lowercase, unescaped test paths and literal English messages. */
#define g_ascii_strncasecmp strncmp
#define g_ascii_strcasecmp strcmp
#define g_get_host_name() "fixture"
#define g_filename_from_uri(uri, a, b) ((uri) + strlen("file://"))
static char *g_strndup(const char *p, size_t n) {
    static char host[32];
    CHECK(n < sizeof(host));
    memcpy(host, p, n);
    host[n] = 0;
    return host;
}
static char *g_strconcat(const char *a, const char *b, void *end) {
    static char result[12][512];
    static size_t used;
    CHECK(used < COUNT(result) && !end && strlen(a) + strlen(b) < sizeof(result[0]));
    return strcat(strcpy(result[used++], a), b);
}

typedef struct { char *uri; } GtkWidget, GtkGhosttyTerminal, GtkButton;
typedef struct { int running, host; char *cwd; } Session;
typedef struct { GtkWidget *terminal; Session *pty; char *spawn_cwd; } FlickPane;
typedef struct GList { void *data; struct GList *next; } GList;
typedef struct { GList *panes; FlickPane *active; char *cwd; } FlickWindow, GtkWindow, GtkRoot;
typedef void GSimpleAction, GVariant;
static GtkWindow window;
static GtkWidget first, second;
static FlickPane a = {.terminal = &first}, b = {.terminal = &second};
static GList last = {&b, NULL}, both = {&a, &last};
static Session session = {1, 1, "/process"};
static int queries;
static Session *host_stop, *local_stop;
static char *tab_directory;
#define active_pane(w) ((w)->active)
#define flick_window_get_active_pane(w) ((w)->active)
#define flick_window_get_panes(w) ((w)->panes)
#define flick_window_new_tab(w, command, cwd) (tab_directory = (cwd))
#define gtk_ghostty_terminal_get_current_directory_uri(t) ((t)->uri)
#define gtk_ghostty_pty_is_running(p) ((p)->running)
#define flick_host_owns(p) ((p)->host)
#define flick_host_terminate(p) (host_stop = (p))
#define gtk_ghostty_pty_terminate(p) (local_stop = (p))
static char *flick_process_get_cwd(Session *p) {
    CHECK(p == &session);
    queries++;
    return p->cwd;
}

/* One synthetic window extension, a bounded pane list and a callback recorder. */
typedef struct { guint len; void *pdata[8]; } GPtrArray;
static GPtrArray *new_array(void) {
    static GPtrArray storage[16];
    static size_t used;
    CHECK(used < COUNT(storage));
    return &storage[used++];
}
#define g_ptr_array_new_with_free_func(fn) new_array()
#define g_ptr_array_ref(p) (p)
static void g_ptr_array_add(GPtrArray *array, void *obj) {
    CHECK(array->len < COUNT(array->pdata));
    array->pdata[array->len++] = obj;
}
static int g_ptr_array_find(GPtrArray *array, void *obj, void *unused) {
    for (guint i = 0; i < array->len; i++)
        if (array->pdata[i] == obj) return TRUE;
    return FALSE;
}
typedef struct { GtkWindow *window; void *fresh; } FlicktermWindowAddin, GObject;
typedef struct { GObject *plugin; } PeasExtensionSet;
typedef void PeasPluginInfo;
typedef struct {
    FlickWindow *window;
    PeasExtensionSet *set;
    GPtrArray *terminals, *seen;
    GtkWidget *terminal;
    int had_terminal;
    char *directory;
    guint terminal_id, directory_id;
} Addins;
static GObject plugin = {&window, NULL}, previous;
static GObject *current = &previous;
static PeasExtensionSet extensions = {&plugin};
static Addins addins;
static void setup_window(void) {
    window.active = &b;
    window.panes = &both;
    addins.window = &window;
    addins.set = &extensions;
    addins.terminals = new_array();
    addins.seen = new_array();
}
static void set_terminal(Addins *x, GtkWidget *t) {
    x->terminal = t;
    x->had_terminal = t != NULL;
}
#define g_clear_handle_id(p, f) (*(p) = 0)
#define flick_program_refresh(w) ((void)0)
#define FLICKTERM_WINDOW_ADDIN(x) (x)
#define flickterm_window_addin_get_window(x) ((x)->window)
#define g_object_get_data(x, key) (same(key, "flick-new") ? (x)->fresh : NULL)
static void *g_object_steal_data(GObject *x, const char *key) {
    void *value = g_object_get_data(x, key);
    if (value) x->fresh = NULL;
    return value;
}
static GObject *flick_plugin_host_enter(GObject *x) {
    GObject *before = current;
    current = x;
    return before;
}
static void peas_extension_set_foreach(PeasExtensionSet *set,
        void (*fn)(PeasExtensionSet *, PeasPluginInfo *, GObject *, void *), void *arg) {
    CHECK(set == &extensions);
    fn(set, NULL, set->plugin, arg);
}
enum Kind { ADD, REMOVE, FOCUS, DIRECTORY, CLOSE };
static struct { enum Kind kind; void *value; } events[16];
static size_t count;
static void record(enum Kind kind, GObject *recipient, GtkWindow *parent, void *value) {
    CHECK(count < COUNT(events) && recipient == &plugin && current == recipient && parent == &window);
    events[count].kind = kind;
    events[count++].value = value;
}
#define flickterm_window_addin_terminal_added(...) record(ADD, __VA_ARGS__)
#define flickterm_window_addin_terminal_removed(...) record(REMOVE, __VA_ARGS__)
#define flickterm_window_addin_active_terminal_changed(...) record(FOCUS, __VA_ARGS__)
#define flickterm_window_addin_active_directory_changed(...) record(DIRECTORY, __VA_ARGS__)
#define flickterm_window_addin_tab_closed(...) record(CLOSE, __VA_ARGS__)

typedef struct { GtkWidget *tab, *widget; } FlickGuest;
static GtkWidget *detached;
static GObject *owner;
#define gtk_widget_get_ancestor(g, kind) ((g)->tab)
#define flick_guest_get_widget(g) ((g)->widget)
#define flick_tab_remove_guest(t, g) (detached = (g)->widget)
static GObject *flick_plugin_host_forget(GtkWidget *widget) {
    CHECK(detached == widget);
    GObject *found = owner;
    owner = NULL;
    return found;
}

/* The install completion, cancellation flag and preference actions are fake. */
typedef struct { void *app; GtkWindow *window; } Page;
typedef struct { int done, cancelled; } GAsyncResult;
typedef void GError;
static int rescans, enables, app;
static const char *notice;
#define flick_plugin_catalog_install_finish(r, e) ((r)->done)
#define g_error_matches(e, domain, code) ((e) != NULL)
#define G_TASK(r) (r)
#define g_task_get_cancellable(t) (t)
#define g_cancellable_is_cancelled(t) ((t)->cancelled)
#define flick_plugins_rescan() (++rescans)
#define adw_toast_new(s) (s)
#define flick_preferences_add_toast(w, s) (notice = (s))
#define fill_installed(p) ((void)0)
#define fill_more(p) ((void)0)
static void flick_plugins_set_enabled(void *target, const char *name, int enabled) {
    CHECK(target == &app && same(name, "example") && enabled && rescans == 1);
    enables++;
}

/* Capture the pre-encoding URL and clipboard text in process memory only. */
typedef struct { GtkWidget *pane, *terminal; } Menu;
typedef struct { int state, claimed; } GtkGestureClick;
typedef int GdkModifierType;
typedef char GtkUriLauncher;
typedef struct { char *text; } Shown;
static char *hit, *clipboard, *opened;
static int launches;
#define FLICK_PRIMARY_MASK 1
#define gtk_event_controller_get_current_event_state(c) ((c)->state)
#define GTK_EVENT_CONTROLLER(c) (c)
#define gtk_gesture_set_state(c, state) ((c)->claimed = 1)
#define GTK_GESTURE(c) (c)
/* Keep the real click handler, URI dispatch, confirmation and launch functions.
 * Supply a known hit, an explicit decision, and a fake dialog. */
typedef struct { unsigned first; } Place;
typedef enum { FLICK_LINK_OPEN, FLICK_LINK_ASK, FLICK_LINK_REFUSE } FlickLinkVerdict;
typedef int AdwDialog, GtkEventController;
static FlickLinkVerdict mock_verdict;
static int file_hit, file_requests, prompts, focused;
static void *pending;
static void (*respond)(GObject *, GAsyncResult *, gpointer);
static const char *mock_response, *default_response, *close_response;
#define link_at(t, x, y, place, file) ((void)(place), *(file) = file_hit, hit)
#define open_file(menu, uri) (++file_requests)
#define flick_link_judge(uri, path) ((void)(path), mock_verdict)
#define g_str_equal(a, b) same(a, b)
#define g_clear_weak_pointer(ptr) (*(ptr) = NULL)
#define g_set_weak_pointer(ptr, value) (*(ptr) = (value))
#define g_new0(T, n) ((T *)calloc((n), sizeof(T)))
#define flick_text_shown(uri, size) ((char *)(uri))
#define adw_alert_dialog_new(title, detail) (&prompts)
#define adw_alert_dialog_choose_finish(source, result) (mock_response)
#define gtk_label_new(text) ((void)(text), &first)
#define gtk_label_set_wrap(...) ((void)0)
#define gtk_label_set_wrap_mode(...) ((void)0)
#define gtk_label_set_max_width_chars(...) ((void)0)
#define adw_alert_dialog_set_extra_child(d, label) ((void)(label))
#define adw_alert_dialog_add_responses(...) ((void)0)
#define adw_alert_dialog_set_default_response(d, value) (default_response = (value))
#define adw_alert_dialog_set_close_response(d, value) (close_response = (value))
#define gtk_event_controller_focus_new() (&focused)
#define g_signal_connect(controller, name, cb, arg) ((void)(controller))
#define gtk_widget_add_controller(dialog, controller) ((void)(dialog))
#define adw_alert_dialog_choose(d, pane, c, cb, q) do { \
    CHECK((pane) == &first && !pending); \
    pending = (q); respond = (cb); prompts++; \
} while (0)
#define gtk_widget_get_root(w) (&window)
#define GTK_IS_WINDOW(w) ((w) == &window)
#define GTK_WINDOW(w) (w)
#define gtk_uri_launcher_new(s) ((char *)(s))
#define g_uri_escape_string(s, allowed, utf8) (s)
#define gdk_clipboard_set_text(c, s) (clipboard = (s))
#define say(shown, message) ((void)0)
static void gtk_uri_launcher_launch(char *uri, GtkWindow *parent, void *cancel, void *fn, void *data) {
    CHECK(parent == &window && !cancel && !fn && !data);
    opened = uri;
    launches++;
}

#include "reviewed.inc"

static void added(void) {
    setup_window();
    g_ptr_array_add(addins.terminals, &second); /* active, already known */
    g_ptr_array_add(addins.seen, &first);
    g_ptr_array_add(addins.seen, &second);
    check_terminals(&addins);
    CHECK(count == 1 && events[0].kind == ADD && events[0].value == &first);
    g_ptr_array_add(addins.seen, &first);
    check_terminals(&addins);
    CHECK(count == 1 && current == &previous);
}

static void removed(void) {
    setup_window();
    window.panes = &last; /* first disappeared between the two pane checks */
    g_ptr_array_add(addins.terminals, &second);
    g_ptr_array_add(addins.seen, &first);
    check_terminals(&addins);
    CHECK(count == 2 && events[0].kind == ADD && events[0].value == &first);
    CHECK(events[1].kind == REMOVE && events[1].value == &first);
    check_terminals(&addins);
    CHECK(count == 2 && current == &previous);
}

static void directory_change(void) {
    setup_window();
    addins.directory = "/before";
    second.uri = "file:///after";
    check_directory(&addins);
    CHECK(count == 1 && events[0].kind == DIRECTORY && same(events[0].value, "/after"));
    check_directory(&addins);
    CHECK(count == 1);
    addins.set = NULL;
    second.uri = "file:///later";
    check_directory(&addins);
    CHECK(count == 1 && same(addins.directory, "/later"));
}

static void initial_view(void) {
    setup_window();
    plugin.fresh = &plugin;
    second.uri = "file:///active";
    g_ptr_array_add(addins.seen, &first);
    g_ptr_array_add(addins.seen, &second);
    check_terminal(&addins);
    CHECK(count == 4 && !plugin.fresh);
    CHECK(events[0].kind == ADD && events[0].value == &first);
    CHECK(events[1].kind == ADD && events[1].value == &second);
    CHECK(events[2].kind == FOCUS && events[2].value == &second);
    CHECK(events[3].kind == DIRECTORY && same(events[3].value, "/active"));
    check_terminal(&addins);
    CHECK(count == 4 && current == &previous);
}

static void tab_closed(void) {
    FlickGuest guest = {&first, &second};
    owner = &plugin;
    close_guest_confirmed(&window, FALSE, &guest);
    CHECK(count == 0 && !detached && owner == &plugin);
    close_guest_confirmed(&window, TRUE, &guest);
    CHECK(count == 1 && events[0].kind == CLOSE && events[0].value == &second);
    CHECK(!owner && current == &previous);
    plugin.window = NULL;
    owner = &plugin;
    close_guest_confirmed(&window, TRUE, &guest);
    CHECK(count == 1 && !owner);
}

static void install_enable(void) {
    Page page = {&app, &window};
    Install install = {&page, "example", FALSE};
    GAsyncResult result = {TRUE, FALSE};
    on_installed(NULL, &result, &install);
    CHECK(enables == 1 && rescans == 1 && !notice);
    install.ran = TRUE;
    on_installed(NULL, &result, &install);
    CHECK(enables == 1 && rescans == 2 && same(notice, "Restart Flickterm to use the new version"));
    notice = NULL;
    install.ran = FALSE;
    result.cancelled = TRUE;
    on_installed(NULL, &result, &install);
    CHECK(enables == 1 && rescans == 2 && !notice);
}

static void new_tab(void) {
    window.active = &a;
    window.cwd = "/window";
    a.pty = &session;
    a.spawn_cwd = "/initial";
    first.uri = "file://fixture/reported";
    new_tab_activated(NULL, NULL, &window);
    CHECK(same(tab_directory, "/reported") && queries == 0);
    first.uri = "file://elsewhere/remote";
    new_tab_activated(NULL, NULL, &window);
    CHECK(same(tab_directory, "/process") && queries == 1);
    session.cwd = NULL;
    new_tab_activated(NULL, NULL, &window);
    CHECK(same(tab_directory, "/initial") && queries == 2);
    session.running = FALSE;
    a.spawn_cwd = NULL;
    new_tab_activated(NULL, NULL, &window);
    CHECK(same(tab_directory, "/window") && queries == 2);
}

static void terminate(void) {
    a.pty = &session;
    flick_pane_terminate(&a);
    CHECK(host_stop == &session && !local_stop);
    host_stop = NULL;
    session.host = FALSE;
    flick_pane_terminate(&a);
    CHECK(!host_stop && local_stop == &session);
    local_stop = NULL;
    session.running = FALSE;
    flick_pane_terminate(&a);
    a.pty = NULL;
    flick_pane_terminate(&a);
    CHECK(!host_stop && !local_stop);
}

static void answer_link(const char *value, int pane_gone) {
    Question *q = pending;
    CHECK(q && q->pane == &first && same(q->uri, hit));
    CHECK(same(default_response, "cancel") && same(close_response, "cancel"));
    if (pane_gone) q->pane = NULL;
    pending = NULL;
    mock_response = value;
    respond(NULL, NULL, q);
    free(q);  /* g_free is a no-op in this fixture. */
}

static void link_click(void) {
    Menu menu = {&first, &second};
    GtkGestureClick click = {0};
    hit = "https://example.invalid/fixture";
    on_click(&click, 1, 0, 0, &menu);
    click.state = FLICK_PRIMARY_MASK;
    on_click(&click, 2, 0, 0, &menu);
    CHECK(!launches && !click.claimed);
    on_click(&click, 1, 0, 0, &menu);
    CHECK(launches == 1 && same(opened, hit) && click.claimed);
    click.claimed = 0;
    hit = NULL;
    on_click(&click, 1, 0, 0, &menu);
    CHECK(launches == 1 && !click.claimed);

    hit = "sample:destination";
    mock_verdict = FLICK_LINK_REFUSE;
    on_click(&click, 1, 0, 0, &menu);
    CHECK(click.claimed && launches == 1 && !prompts);
    mock_verdict = FLICK_LINK_ASK;
    on_click(&click, 1, 0, 0, &menu);
    CHECK(launches == 1 && prompts == 1);
    answer_link("cancel", FALSE);
    CHECK(launches == 1);
    on_click(&click, 1, 0, 0, &menu);
    CHECK(launches == 1 && prompts == 2);
    answer_link("open", TRUE);
    CHECK(launches == 1);
    on_click(&click, 1, 0, 0, &menu);
    CHECK(launches == 1 && prompts == 3);
    answer_link("open", FALSE);
    CHECK(launches == 2 && same(opened, hit));
    file_hit = 1;
    on_click(&click, 1, 0, 0, &menu);
    CHECK(file_requests == 1 && prompts == 3 && launches == 2);
}

static void report_link(void) {
    Shown shown = {"sample-one"};
    on_copy(&first, &shown);
    CHECK(same(clipboard, shown.text) && !launches);
    clipboard = NULL;
    on_report(&first, &shown);
    CHECK(same(clipboard, shown.text) && launches == 1);
    CHECK(same(opened, "https://github.com/mfat/flickterm/issues/new?body=What happened?\n\n\n"
        "What did you do just before?\n\n\nDiagnostic info (it has been copied: paste it here)\n\n"));
    char *original = opened;
    shown.text = "sample-two";
    on_report(&first, &shown);
    CHECK(launches == 2 && same(clipboard, shown.text) && same(opened, original));
}

int main(int argc, char **argv) {
    static const struct { const char *id; void (*test)(void); } cases[] = {
        {"plugin-terminal-added", added}, {"plugin-terminal-removed", removed},
        {"plugin-directory-change", directory_change}, {"plugin-initial-view", initial_view},
        {"plugin-tab-closed", tab_closed}, {"plugin-install-enable", install_enable},
        {"new-tab-directory", new_tab}, {"pane-termination", terminate},
        {"terminal-link-click", link_click}, {"diagnostic-report-link", report_link},
    };
    if (argc == 2)
        for (size_t i = 0; i < COUNT(cases); i++)
            if (same(argv[1], cases[i].id)) {
                cases[i].test();
                return 0;
            }
    return 2;
}
