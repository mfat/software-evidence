/* No desktop, files, sockets or processes are queried. Each test runs alone.
 * Record requests at the boundary, using only fake objects in memory. */
#include <stdlib.h>
#include <string.h>

#define CHECK(ok) do { if (!(ok)) exit(1); } while (0)
#define SAME(a,b) (strcmp(a,b) == 0)
#define TRUE 1
#define FALSE 0
#define g_autoptr(T) T *
#define g_autofree
#define g_warning(...) ((void)0)
typedef int gboolean, GError, GDBusConnection;
typedef unsigned long long guint64;

/* The two selected portal requests use simple options dictionaries. */
#define APP_ID "fixture.app"
#define G_BUS_TYPE_SESSION 1
#define G_DBUS_CONNECTION_FLAGS_AUTHENTICATION_CLIENT 2
#define G_DBUS_CONNECTION_FLAGS_MESSAGE_BUS_CONNECTION 4
#define G_DBUS_CALL_FLAGS_NONE 0
#define G_VARIANT_TYPE_VARDICT 1
#define G_VARIANT_TYPE(x) (x)
#define GINT_TO_POINTER(x) ((void *)(long)(x))
typedef struct { const char *reason; int enabled; const char **args; } Option;
typedef struct { int fields, enabled; } GVariantBuilder;
typedef struct { const char *format, *name; GVariantBuilder *options; } GVariant;
#define g_variant_new_boolean(x) ((Option){.enabled = (x)})
#define g_variant_new_string(x) ((Option){.reason = (x)})
#define g_variant_new_strv(x,n) ((Option){.args = (x)})
#define g_variant_builder_init(b,t) (*(b) = (GVariantBuilder){0})
#define g_variant_builder_end(b) (b)
#define g_variant_new(format,name,options) ((GVariant){format, name, options})
static void g_variant_builder_add(GVariantBuilder *b, const char *format,
                                  const char *key, Option value) {
    CHECK(SAME(format, "{sv}"));
    if (SAME(key, "autostart")) {
        b->enabled = value.enabled;
        b->fields |= 1;
    } else if (SAME(key, "commandline")) {
        CHECK(value.args && SAME(value.args[0], "flickterm") &&
              SAME(value.args[1], "--background") && !value.args[2]);
        b->fields |= 2;
    } else {
        CHECK(SAME(key, "reason") && value.reason && *value.reason);
        b->fields |= 4;
    }
}
static int bus_available = TRUE, reply_available = TRUE, background_calls, requested;
static GDBusConnection session, dedicated;
static GDBusConnection *g_bus_get_sync(int kind, void *cancel, GError **error) {
    CHECK(kind == G_BUS_TYPE_SESSION);
    return bus_available ? &session : NULL;
}
static void check_portal(const char *name, const char *path) {
    CHECK(SAME(name, "org.freedesktop.portal.Desktop"));
    CHECK(SAME(path, "/org/freedesktop/portal/desktop"));
}
static GVariant *g_dbus_connection_call_sync(GDBusConnection *bus, const char *name,
    const char *path, const char *iface, const char *method, GVariant params,
    const char *type, int flags, int timeout, void *cancel, GError **error) {
    static GVariant reply;
    check_portal(name, path);
    CHECK(bus == &session && SAME(iface, "org.freedesktop.portal.Background"));
    CHECK(SAME(method, "RequestBackground") && SAME(params.format, "(sa{sv})"));
    CHECK(!*params.name && params.options->fields == 7 && SAME(type, "(o)"));
    requested = params.options->enabled;
    background_calls++;
    return reply_available ? &reply : NULL;
}

static int sandboxed, registrations, sessions, connections;
static char address[] = "synthetic";
#define flick_host_is_sandboxed() sandboxed
#define create_session() (++sessions)
static char *g_dbus_address_get_for_bus_sync(int kind, void *cancel, GError **error) {
    CHECK(kind == G_BUS_TYPE_SESSION);
    return bus_available ? address : NULL;
}
static GDBusConnection *g_dbus_connection_new_for_address_sync(char *addr, int flags,
    void *observer, void *cancel, GError **error) {
    CHECK(addr == address && flags == 6);
    connections++;
    return &dedicated;
}
static void on_registered(void) { exit(1); }  /* Observe dispatch only. */
static void g_dbus_connection_call(GDBusConnection *bus, const char *name, const char *path,
    const char *iface, const char *method, GVariant params, void *type,
    int flags, int timeout, void *cancel, void (*callback)(void), void *retry) {
    check_portal(name, path);
    CHECK(bus == &dedicated && SAME(iface, "org.freedesktop.host.portal.Registry"));
    CHECK(SAME(method, "Register") && SAME(params.format, "(s@a{sv})"));
    CHECK(SAME(params.name, APP_ID) && params.options->fields == 0);
    CHECK(callback == on_registered && retry == GINT_TO_POINTER(TRUE));
    registrations++;
}

/* Script the result of each hypothetical bind. Record a removal request as
 * an event only. No socket library or filesystem functions are involved. */
typedef int GSocketAddress, GSocketService, GSocketConnection, GSocketClient, GApplication;
typedef void (*FlickInstanceCommandLineFunc)(void);
static GSocketAddress endpoint;
static GSocketService service_slot;
static GSocketConnection connection;
static GSocketClient client_slot;
static char socket_name[] = "synthetic.instance";
enum { G_IO_ERROR_ADDRESS_IN_USE = 1, OTHER_ERROR = 2 };
static struct {
    GError errors[2];
    int live, binds, probes, removals, handlers, starts;
} attempt;
#define socket_path(id) socket_name
#define g_unix_socket_address_new(path) (&endpoint)
#define g_socket_service_new() (&service_slot)
#define g_mkdir_with_parents(dir,mode) ((void)0)
#define G_SOCKET_LISTENER(service) (service)
#define G_SOCKET_CONNECTABLE(address) (address)
#define g_socket_client_new() (&client_slot)
#define g_error_matches(err,domain,code) (*(err) == (code))
#define g_clear_error(ptr) (*(ptr) = NULL)
#define g_new0(T,n) (&(T){0})
#define g_steal_pointer(ptr) (*(ptr))
#define g_socket_listener_add_address(s,a,t,p,x,y,err) bind_result(s,a,err)
static gboolean bind_result(GSocketService *service, GSocketAddress *addr, GError **error) {
    CHECK(service == &service_slot && addr == &endpoint && !*error && attempt.binds < 2);
    if (attempt.binds) CHECK(attempt.removals == 1);
    GError *result = &attempt.errors[attempt.binds++];
    if (*result) *error = result;
    return !*result;
}
static GSocketConnection *g_socket_client_connect(GSocketClient *client, GSocketAddress *addr,
                                                  void *cancel, GError **error) {
    CHECK(client == &client_slot && addr == &endpoint && attempt.binds == 1);
    attempt.probes++;
    return attempt.live ? &connection : NULL;
}
static void g_unlink(char *path) {
    CHECK(path == socket_name && attempt.probes == 1 && !attempt.live);
    attempt.removals++;
}
#define g_signal_connect_data(s,event,cb,data,fn,flags) do { \
    CHECK((s) == &service_slot && SAME(event, "incoming") && (data)->app); \
    attempt.handlers++; \
} while (0)
static void g_socket_service_start(GSocketService *s) {
    CHECK(s == &service_slot && attempt.handlers == 1);
    attempt.starts++;
}

/* Only the supplied pane can produce a nonzero synthetic process ID. */
typedef int GtkWidget;
typedef struct { int pid; GtkWidget terminal; } FlickPane;
typedef struct { int mapped; FlickPane *pane; } FlickWindow;
static int pane_reads, terminal_reads, samples;
static int *last_pty;
#define GTK_WIDGET(x) (x)
#define gtk_widget_get_mapped(w) ((w)->mapped)
#define flick_window_get_active_pane(w) (pane_reads++, (w)->pane)
#define flick_pane_get_pty(p) (&(p)->pid)
#define flick_pane_get_terminal(p) (terminal_reads++, &(p)->terminal)
static int flick_process_foreground(int *pty, char **name, guint64 *started) {
    samples++;
    last_pty = pty;
    *name = pty && *pty ? "fixture" : NULL;
    *started = pty && *pty ? 42 : 0;
    return pty ? *pty : 0;
}

#include "reviewed.inc"

static void autostart(void) {
    CHECK(portal_set(TRUE, NULL) && background_calls == 1 && requested == TRUE);
    CHECK(portal_set(FALSE, NULL) && background_calls == 2 && requested == FALSE);
    reply_available = FALSE;
    CHECK(!portal_set(TRUE, NULL) && background_calls == 3 && requested == TRUE);
    bus_available = FALSE;
    CHECK(!portal_set(TRUE, NULL) && background_calls == 3);
}

static void hotkey(void) {
    bus_available = FALSE;
    CHECK(!portal_start() && !connections && !registrations && !sessions);
    bus_available = TRUE;
    CHECK(portal_start() && connections == 1 && registrations == 1 && !sessions);
    portal_bus = NULL;
    sandboxed = TRUE;
    CHECK(portal_start() && connections == 2 && registrations == 1 && sessions == 1);
}

static void instance(void) {
    GApplication app = 0;
    attempt.errors[0] = G_IO_ERROR_ADDRESS_IN_USE;
    attempt.live = TRUE;
    CHECK(!flick_instance_listen(APP_ID, &app, NULL));
    CHECK(attempt.binds == 1 && attempt.probes == 1 && !attempt.removals && !attempt.starts);

    memset(&attempt, 0, sizeof attempt);
    attempt.errors[0] = G_IO_ERROR_ADDRESS_IN_USE;
    CHECK(flick_instance_listen(APP_ID, &app, NULL) == &service_slot);
    CHECK(attempt.binds == 2 && attempt.probes == 1 && attempt.removals == 1 && attempt.starts == 1);

    memset(&attempt, 0, sizeof attempt);
    attempt.errors[0] = G_IO_ERROR_ADDRESS_IN_USE;
    attempt.errors[1] = OTHER_ERROR;
    CHECK(!flick_instance_listen(APP_ID, &app, NULL));
    CHECK(attempt.binds == 2 && attempt.removals == 1 && !attempt.handlers && !attempt.starts);

    memset(&attempt, 0, sizeof attempt);
    attempt.errors[0] = OTHER_ERROR;
    CHECK(!flick_instance_listen(APP_ID, &app, NULL));
    CHECK(attempt.binds == 1 && !attempt.probes && !attempt.removals && !attempt.starts);
}

static void foreground_program(void) {
    FlickPane pane = {.pid = 17};
    FlickWindow window = {TRUE, &pane};
    char *name;
    guint64 started;
    int pid;
    CHECK(foreground(&window, &pid, &name, &started) == &pane.terminal);
    CHECK(pid == 17 && SAME(name, "fixture") && started == 42 && last_pty == &pane.pid);
    CHECK(samples == 1 && pane_reads == 1 && terminal_reads == 1);
    window.mapped = FALSE;
    CHECK(!foreground(&window, &pid, &name, &started) && !pid && !last_pty);
    CHECK(samples == 2 && pane_reads == 1 && terminal_reads == 1);
    window.mapped = TRUE;
    pane.pid = 0;
    CHECK(!foreground(&window, &pid, &name, &started) && !pid && last_pty == &pane.pid);
    CHECK(samples == 3 && pane_reads == 2 && terminal_reads == 1);
    window.pane = NULL;
    CHECK(!foreground(&window, &pid, &name, &started) && !pid && !last_pty);
    CHECK(samples == 4 && pane_reads == 3 && terminal_reads == 1);
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    if (SAME(argv[1], "desktop-autostart")) autostart();
    else if (SAME(argv[1], "desktop-hotkey")) hotkey();
    else if (SAME(argv[1], "desktop-instance")) instance();
    else if (SAME(argv[1], "desktop-foreground")) foreground_program();
    else return 2;
    return 0;
}
