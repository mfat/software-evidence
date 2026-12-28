/* Exercise the release guard in a disposable state directory. No plugin is loaded. */
#include <flick-plugins-guard.h>
#include <string.h>

static gboolean
marker_written (void)
{
  g_autofree char *path = g_build_filename (g_get_user_state_dir (), "flickterm", "loading-plugins", NULL);
  g_autofree char *contents = NULL;
  gsize size = 0;
  return g_file_get_contents (path, &contents, &size, NULL) &&
         size == 8 && memcmp (contents, "loading\n", 8) == 0;
}

int
main (int argc, char **argv)
{
  if (argc != 2 || !g_getenv ("XDG_STATE_HOME"))
    return 2;
  if (strcmp (argv[1], "clean") == 0)
    return flick_plugins_guard_tripped () ? 1 : 0;
  if (strcmp (argv[1], "tripped") == 0)
    return flick_plugins_guard_tripped () ? 0 : 1;
  if (strcmp (argv[1], "reset") == 0)
    {
      flick_plugins_guard_reset ();
      return 0;
    }
  if (strcmp (argv[1], "finish") != 0 && strcmp (argv[1], "interrupt") != 0)
    return 2;

  flick_plugins_guard_begin ();
  if (!marker_written ())
    return 1;
  /* In interrupt mode the process exits without ending the guard. */
  if (strcmp (argv[1], "finish") == 0)
    flick_plugins_guard_end ();
  return 0;
}
