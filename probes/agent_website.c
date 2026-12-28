/* Run only the reviewed details response handler, with local substitutes for GTK. */
#include <stddef.h>
#include <string.h>

typedef struct { const char *website; } PeasPluginInfo;
typedef struct { PeasPluginInfo *info; } AdwAlertDialog;
typedef struct { void *window; void *app; } Page;
typedef struct { const char *address; } GtkUriLauncher;
typedef struct { const char *message; } GError;

#define G_OBJECT(x) (x)
#define GTK_WINDOW(x) (x)
#define g_autoptr(T) T *
#define g_str_equal(a,b) (strcmp((a), (b)) == 0)
#define FALSE 0

static int launches, creations, unexpected;
static GtkUriLauncher fake;
static const char *received;
static void *parent;

static PeasPluginInfo *info_of(Page *page, AdwAlertDialog *dialog) {
    (void)page;
    return dialog->info;
}

static const char *g_object_get_data(AdwAlertDialog *dialog, const char *key) {
    (void)dialog;
    (void)key;
    return "fixture";
}

static const char *peas_plugin_info_get_website(PeasPluginInfo *info) {
    return info->website;
}

static GtkUriLauncher *gtk_uri_launcher_new(const char *address) {
    creations++;
    fake.address = address;
    return &fake;
}

static void gtk_uri_launcher_launch(GtkUriLauncher *launcher, void *window,
                                    void *cancel, void *callback, void *data) {
    if (cancel || callback || data)
        unexpected++;
    launches++;
    received = launcher->address;
    parent = window;
}

/* No removal routines exist here. Any attempt to use one fails the check. */
#define peas_plugin_info_is_loaded(info) (++unexpected)
#define flick_plugins_set_enabled(app,module,state) (++unexpected)
#define flick_plugin_catalog_remove(module,error) (++unexpected)
#define g_message(format,module,message) ((void)(module), (void)(message), ++unexpected)
#define flick_plugins_rescan() (++unexpected)
#define fill_installed(page) (++unexpected)
#define fill_more(page) (++unexpected)

#include "reviewed.inc"

int main(void) {
    PeasPluginInfo info = {"https://plugin.invalid/information"};
    AdwAlertDialog dialog = { &info };
    Page page = { &dialog, NULL };

    on_details_response(&dialog, "website", &page);
    if (creations != 1 || launches != 1 || !received || strcmp(received, info.website)
        || parent != page.window || unexpected)
        return 1;

    dialog.info = NULL;
    on_details_response(&dialog, "website", &page);
    dialog.info = &info;
    on_details_response(&dialog, "close", &page);
    return creations == 1 && launches == 1 && !unexpected ? 0 : 1;
}
