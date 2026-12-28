/* Simulate the desktop portal connection, signal subscription and session. */
#include <stddef.h>
#include <string.h>

/* Mirrors the pinned definition at src/flick-hotkey.c line 46. */
#define PORTAL_BUS "org.freedesktop.portal.Desktop"
#define G_DBUS_CALL_FLAGS_NONE 0

typedef struct { int id; } GDBusConnection;
static GDBusConnection bus;
static char path[] = "/fixture/shortcuts/session";
static GDBusConnection *portal_bus;
static char *portal_session;
static unsigned int portal_activated_id;
static int unsubscribed, closed, cleared, released, unexpected;

static void g_dbus_connection_signal_unsubscribe(GDBusConnection *connection, unsigned int id) {
    if (connection != &bus || id != 42 || closed || released)
        unexpected++;
    unsubscribed++;
}

static void g_dbus_connection_call(GDBusConnection *connection, const char *destination,
                                   const char *session, const char *interface, const char *method,
                                   void *parameters, void *reply, int flags, int timeout,
                                   void *cancel, void *callback, void *data) {
    if (connection != &bus || strcmp(destination, "org.freedesktop.portal.Desktop")
        || session != path || strcmp(interface, "org.freedesktop.portal.Session")
        || strcmp(method, "Close") || parameters || reply || flags || timeout != -1
        || cancel || callback || data || portal_activated_id || cleared || released)
        unexpected++;
    closed++;
}

static void g_free(char *value) {
    if (value != path || closed != 1 || released)
        unexpected++;
    cleared++;
}

static void g_clear_pointer(char **pointer, void (*release)(char *)) {
    if (*pointer)
        release(*pointer);
    *pointer = NULL;
}

static void g_clear_object(GDBusConnection **connection) {
    if (*connection != &bus || portal_session || portal_activated_id)
        unexpected++;
    released++;
    *connection = NULL;
}

#include "reviewed.inc"

static int attempt(int active, int session) {
    unsubscribed = closed = cleared = released = unexpected = 0;
    portal_bus = &bus;
    portal_session = session ? path : NULL;
    portal_activated_id = active ? 42 : 0;
    portal_stop();
    if (portal_bus || portal_session || portal_activated_id || unexpected
        || unsubscribed != active || closed != session || cleared != session || released != 1)
        return 0;
    /* With no bus left a second stop must send no additional requests. */
    portal_stop();
    return unsubscribed == active && closed == session && cleared == session
           && released == 1 && !unexpected;
}

int main(void) {
    return attempt(1, 1) && attempt(1, 0) && attempt(0, 1) && attempt(0, 0) ? 0 : 1;
}
