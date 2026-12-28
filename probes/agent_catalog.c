/* Only the release fetch function runs. All process and environment calls are fakes. */
#include <stdio.h>
#include <string.h>

/* Mirrors the pinned definition at src/flick-plugin-catalog.c line 8. */
#define CATALOG_URL "https://raw.githubusercontent.com/mfat/flickterm/main/catalog"
#define G_SUBPROCESS_FLAGS_STDOUT_PIPE 1
#define G_SUBPROCESS_FLAGS_STDERR_PIPE 2
#define G_IO_ERROR 3
#define G_IO_ERROR_FAILED 4
#define g_autofree
#define g_autoptr(T) T *
#define g_steal_pointer(pointer) (*(pointer))

typedef size_t gsize;
typedef struct { int status; } GSubprocess;
typedef struct { int id; } GCancellable;
typedef struct { const char *text; } GBytes;
typedef struct { int code; } GError;

static const char *catalog;
static const char *expected_url;
static const char *expected_protocols;
static int reads, requests, communications, unexpected;
static GCancellable cancel;
static GSubprocess process;
static GBytes result = {"synthetic response"}, message = {"synthetic error"};
static GError failure;

static const char *g_getenv(const char *name) {
    reads++;
    if (strcmp(name, "FLICKTERM_PLUGIN_CATALOG"))
        unexpected++;
    return catalog;
}

static char *g_strconcat(const char *base, const char *separator, const char *path,
                         const void *end) {
    static char address[256];
    int size = snprintf(address, sizeof address, "%s%s%s", base, separator, path);
    if (end || size < 0 || (size_t)size >= sizeof address)
        unexpected++;
    return address;
}

static GSubprocess *request(int flags, GError **error, const char *args[], size_t count) {
    const char *expected[] = {"curl", "--fail", "--silent", "--show-error", "--location",
                              "--proto", expected_protocols, "--max-time", "60",
                              "--max-filesize", "10485760", expected_url, NULL};
    requests++;
    if (!error || *error || flags != (G_SUBPROCESS_FLAGS_STDOUT_PIPE | G_SUBPROCESS_FLAGS_STDERR_PIPE)
        || count != sizeof expected / sizeof *expected || args[count - 1] != NULL) {
        unexpected++;
        return NULL;
    }
    for (size_t i = 0; i + 1 < count; i++)
        if (!args[i] || strcmp(args[i], expected[i]))
            unexpected++;
    return &process;
}

/* Capture the complete argument list, including the terminator. */
#define g_subprocess_new(flags,error,...) \
    request((flags), (error), (const char *[]){__VA_ARGS__}, \
            sizeof((const char *[]){__VA_ARGS__}) / sizeof(const char *))

static int g_subprocess_communicate(GSubprocess *child, GBytes *input, GCancellable *token,
                                    GBytes **body, GBytes **diagnostic, GError **error) {
    communications++;
    if (child != &process || input || token != &cancel || !error || *error)
        unexpected++;
    *body = &result;
    *diagnostic = &message;
    return 1;
}

static int g_subprocess_get_successful(GSubprocess *child) {
    return child == &process && child->status == 0;
}

static const char *g_bytes_get_data(GBytes *bytes, gsize *length) {
    *length = strlen(bytes->text);
    return bytes->text;
}

static void g_set_error(GError **error, int domain, int code, const char *format,
                        const char *url, int length, const char *text) {
    if (domain != G_IO_ERROR || code != G_IO_ERROR_FAILED || !format ||
        strcmp(url, expected_url) || length != (int)strlen(message.text) || strcmp(text, message.text))
        unexpected++;
    *error = &failure;
}

#include "reviewed.inc"

static int attempt(const char *override, const char *address, const char *protocols, int status) {
    GError *error = NULL;
    catalog = override;
    expected_url = address;
    expected_protocols = protocols;
    process.status = status;
    reads = requests = communications = unexpected = 0;
    GBytes *bytes = fetch("index.ini", &cancel, &error);
    return reads == 1 && requests == 1 && communications == 1 && !unexpected
           && (status ? bytes == NULL && error == &failure : bytes == &result && !error);
}

int main(void) {
    const char *address = "https://raw.githubusercontent.com/mfat/flickterm/main/catalog/index.ini";
    return attempt(NULL, address, "=https", 0)
           && attempt("file:///fixture/catalog", "file:///fixture/catalog/index.ini", "=https,file", 0)
           && attempt(NULL, address, "=https", 1) ? 0 : 1;
}
