/* Run only under dbus-run-session. Two real GIO connections exchange directed
 * messages. The test supplies the shortcut portal and synthetic request data. */
#include <gio/gio.h>
#include <string.h>
#include <unistd.h>

#define PORTAL_BUS "org.freedesktop.portal.Desktop"
#define PORTAL_PATH "/org/freedesktop/portal/desktop"
#define PORTAL_IFACE "org.freedesktop.portal.GlobalShortcuts"
#define REQUEST "org.freedesktop.portal.Request"
#define BARRIER "org.example.Evidence"
static GDBusConnection *portal_bus;

/* The unmodified release callbacks don't use every argument in the GIO ABI. */
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-parameter"
#include "reviewed.inc"
#pragma GCC diagnostic pop

static const char api[] =
    "<node><interface name='" PORTAL_IFACE "'><method name='CreateSession'>"
    "<arg type='a{sv}' direction='in'/><arg type='o' direction='out'/>"
    "</method></interface></node>";

static struct {
    char token[32];
    guint code, early, unrelated;
    guint calls, callbacks, warnings, barriers, errors;
} sample;

static void accepted(GVariant *results) {
    const char *value = NULL;
    sample.callbacks++;
    if (!g_variant_lookup(results, "marker", "&s", &value) || strcmp(value, sample.token))
        sample.errors++;
}

static void warning(const char *domain, GLogLevelFlags level, const char *message, gpointer data) {
    (void)domain; (void)level; (void)data;
    g_autofree char *prefix = g_strdup_printf("dropdown hotkey: the desktop answered %u ", sample.code);
    if (g_str_has_prefix(message, prefix)) sample.warnings++;
    else sample.errors++;
}

static void respond(GDBusConnection *bus, const char *sender, const char *path,
                    guint code, const char *marker) {
    GVariantBuilder results;
    g_variant_builder_init(&results, G_VARIANT_TYPE_VARDICT);
    g_variant_builder_add(&results, "{sv}", "marker", g_variant_new_string(marker));
    if (!g_dbus_connection_emit_signal(bus, sender, path, REQUEST, "Response",
                                     g_variant_new("(ua{sv})", code, &results), NULL))
        sample.errors++;
}

static void receive(GDBusConnection *bus, const char *sender, const char *object,
                    const char *interface, const char *method, GVariant *args,
                    GDBusMethodInvocation *invocation, gpointer data) {
    (void)data;
    sample.calls++;
    g_autoptr(GVariant) opts = g_variant_get_child_value(args, 0);
    const char *token = NULL;
    if (strcmp(sender, g_dbus_connection_get_unique_name(portal_bus)) ||
        strcmp(object, PORTAL_PATH) || strcmp(interface, PORTAL_IFACE) ||
        strcmp(method, "CreateSession") ||
        !g_variant_lookup(opts, "handle_token", "&s", &token) || strcmp(token, sample.token)) {
        sample.errors++;
        g_dbus_method_invocation_return_dbus_error(invocation, "org.example.Mismatch", "Input");
        return;
    }
    /* Construct the expected path independently from the actual sender. */
    g_autofree char *destination = g_strdup(sender);
    g_autofree char *peer = g_strdup(sender + 1);
    for (char *c = peer; *c; ++c)
        if (*c == '.') *c = '_';
    g_autofree char *path = g_strdup_printf(PORTAL_PATH "/request/%s/%s", peer, token);
    if (sample.unrelated) {
        g_autofree char *other = g_strconcat(path, "_other", NULL);
        respond(bus, destination, other, 0, "wrong_path");
    }
    if (sample.early) respond(bus, destination, path, sample.code, sample.token);
    g_dbus_method_invocation_return_value(invocation, g_variant_new("(o)", path));
    if (!sample.early) respond(bus, destination, path, sample.code, sample.token);

    /* The same sender queues a final directed signal. Wait for delivery of
     * that signal before checking negative cases instead of using a sleep. */
    if (!g_dbus_connection_emit_signal(bus, destination, PORTAL_PATH, BARRIER, "Finished", NULL, NULL))
        sample.errors++;
}

static void finished(GDBusConnection *bus, const char *sender, const char *path, const char *iface,
                     const char *signal, GVariant *params, gpointer data) {
    (void)bus; (void)sender; (void)path; (void)iface; (void)signal; (void)params; (void)data;
    sample.barriers++;
}

static int check(guint response, guint early, guint unrelated) {
    memset(&sample, 0, sizeof sample);
    sample.code = response;
    sample.early = early;
    sample.unrelated = unrelated;
    g_snprintf(sample.token, sizeof sample.token, "demo_%u_%u_%u", response, early, unrelated);
    GVariantBuilder opts;
    g_variant_builder_init(&opts, G_VARIANT_TYPE_VARDICT);
    g_variant_builder_add(&opts, "{sv}", "handle_token", g_variant_new_string(sample.token));
    call_with_request("CreateSession", g_variant_new("(a{sv})", &opts), sample.token, accepted);
    while (!sample.barriers && !sample.errors)
        g_main_context_iteration(NULL, TRUE);
    return !sample.errors && sample.calls == 1 && sample.barriers == 1 &&
           sample.callbacks == (response == 0) && sample.warnings == (response != 0);
}

static GDBusConnection *connect_bus(const char *address) {
    return g_dbus_connection_new_for_address_sync(address,
            G_DBUS_CONNECTION_FLAGS_AUTHENTICATION_CLIENT |
            G_DBUS_CONNECTION_FLAGS_MESSAGE_BUS_CONNECTION, NULL, NULL, NULL);
}

int main(int argc, char **argv) {
    if (argc != 1 && argc != 4) return 2;
    for (int i = 1; i < argc; i++)
        if (strlen(argv[i]) != 1 || argv[i][0] < '0' || argv[i][0] > (i == 1 ? '2' : '1'))
            return 2;
    alarm(10);
    const char *address = g_getenv("DBUS_SESSION_BUS_ADDRESS");
    g_autofree char *link = g_strdup_printf("/proc/%d/exe", (int)getppid());
    g_autofree char *parent = g_file_read_link(link, NULL);
    if (!address || !parent || !g_str_has_suffix(parent, "/dbus-run-session")) return 2;

    g_autoptr(GDBusConnection) service = connect_bus(address);
    g_autoptr(GDBusConnection) client = connect_bus(address);
    g_autoptr(GDBusNodeInfo) node = g_dbus_node_info_new_for_xml(api, NULL);
    if (!service || !client || !node) return 2;
    portal_bus = client;
    const GDBusInterfaceVTable callbacks = {.method_call = receive};
    if (!g_dbus_connection_register_object(service, PORTAL_PATH, node->interfaces[0],
                                           &callbacks, NULL, NULL, NULL)) return 2;
    g_autoptr(GVariant) reply = g_dbus_connection_call_sync(service, "org.freedesktop.DBus",
        "/org/freedesktop/DBus", "org.freedesktop.DBus", "RequestName",
        g_variant_new("(su)", PORTAL_BUS, 4u), G_VARIANT_TYPE("(u)"),
        G_DBUS_CALL_FLAGS_NONE, 3000, NULL, NULL);
    guint result = 0;
    if (!reply) return 2;
    g_variant_get(reply, "(u)", &result);
    if (result != 1) return 2;
    if (!g_dbus_connection_signal_subscribe(client, g_dbus_connection_get_unique_name(service),
            BARRIER, "Finished", PORTAL_PATH, NULL, G_DBUS_SIGNAL_FLAGS_NO_MATCH_RULE,
            finished, NULL, NULL)) return 2;
    g_log_set_handler(NULL, G_LOG_LEVEL_WARNING, warning, NULL);
    if (argc == 4)
        return !check(argv[1][0]-'0', argv[2][0]-'0', argv[3][0]-'0');
    for (guint code = 0; code < 3; code++)
        for (guint early = 0; early < 2; early++)
            for (guint unrelated = 0; unrelated < 2; unrelated++)
                if (!check(code, early, unrelated)) return 1;
    return 0;
}
