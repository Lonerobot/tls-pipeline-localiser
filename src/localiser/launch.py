"""Start a DCC with the environment that makes it load the pipeline.

The environment is built for the child process only; nothing persistent is written. This is the one place that
decides it, so the `launch` command and the tray app's Launch button start a host the same way. AYON, which
launches hosts itself, supplies the same variables: TLS_PIPELINE, and the host's bootstrap folder (or Harmony's
native bundle scripts directory) in the variable that host reads (`HostInfo.discovery_variable`).
"""
import os
import subprocess
import sys
from typing import Mapping, Sequence

from .api import expose_environment
from .clone import override_source_folder
from .config import LocalConfig
from .errors import LocaliserError
from .hosts import HOSTS, find_executable
from .python_runtime import find_python_home
from .resolve import ROOT_VARIABLE, override_variable
from .sync import MAX_LAUNCH_RELEASE, dev_release, pipeline_root, source_variable, startup_release


def supports_launch_console(host: str) -> bool:
    return sys.platform.startswith("win") and host in {"blender", "maya", "nuke"}


def launch_environment(
    host: str, series: str, config: LocalConfig, environ: Mapping[str, str] | None = None
) -> dict[str, str]:
    """The environment for one launch of `host` `series`: `environ` (a pin, a dev source or shared folders may
    already be in it) plus the pipeline root and the host's startup/script discovery variable. Reads local state only."""
    if host in HOSTS and not HOSTS[host].supports_launch:
        raise LocaliserError(f"{HOSTS[host].display_name} uses profile deployment; start it normally")
    env = dict(os.environ if environ is None else environ)
    if host == "max":
        env.pop(MAX_LAUNCH_RELEASE, None)
    chosen = override_source_folder(config, host, series)  # the tray app's override; an explicit source wins
    if chosen is not None and not env.get(source_variable(host), "").strip():
        env[source_variable(host)] = str(chosen)
    if env.get(source_variable(host), "").strip():
        # The stub in the DCC runs the source where it is; check now that it can.
        release = dev_release(host, series, config, env[source_variable(host)], env)
    else:
        release = startup_release(host, series, config, env)
        expose_environment(release, env)
    root = pipeline_root(env)
    variable = HOSTS[host].discovery_variable
    existing = env.get(variable)
    env[ROOT_VARIABLE] = str(root)
    discovery_path = root / "bootstrap" / host
    if host == "harmony":
        discovery_path = release.release_root / "scripts"
        if not discovery_path.is_dir():
            raise LocaliserError(f"Harmony bundle {release.release_id!r} must contain a scripts directory: {discovery_path}")
        expose_environment(release, env)
    elif host == "max":
        discovery_path /= "startup"
    env[variable] = str(discovery_path)
    # Blender and Harmony accept one directory; Maya, Nuke and Max accept search paths.
    if host not in {"blender", "harmony"} and existing:
        env[variable] += os.pathsep + existing
    if host == "max":
        expose_environment(release, env)
        if release.source == "prepared":
            env[MAX_LAUNCH_RELEASE] = release.release_id
        enabled = (
            not config.hosts or series in config.hosts.get(host, ())
            or env.get(source_variable(host), "").strip() or env.get(override_variable(host), "").strip()
        )
        for folder, name in (
            ("scripts", "ADSK_3DSMAX_SCRIPTS_ADDON_DIR"),
            ("startup", variable),
            ("macros", "ADSK_3DSMAX_MACROS_ADDON_DIR"),
            ("icons", "ADSK_3DSMAX_ICONS_ADDON_DIR"),
        ):
            path = release.release_root / folder
            if enabled and path.is_dir():
                env[name] = env[name] + os.pathsep + str(path) if env.get(name) else str(path)
    if version := HOSTS[host].python_version:
        home = find_python_home(version, config.python_homes.get(host), env)
        env["PYTHON_LIB_PATH"] = str(home)
        env["PATH"] = str(home) + (os.pathsep + env["PATH"] if env.get("PATH") else "")
    return env


def launch_host(
    host: str,
    series: str,
    config: LocalConfig,
    environ: Mapping[str, str] | None = None,
    command: Sequence[str] | None = None,
    *,
    show_console: bool = False,
) -> subprocess.Popen:
    """Start the installed `host` `series` (or `command`) without waiting for it, and return the process.

    Quiet launches use DEVNULL because the tray may have no valid standard handles. On Windows they use
    CREATE_NO_WINDOW, not DETACHED_PROCESS, so Nuke's Frame Server doesn't open empty consoles.
    For a diagnostic launch, Maya uses its own Output Window; Blender and Nuke share a new Windows console
    with their console children. Host logging configuration is unchanged."""
    windows = sys.platform.startswith("win")
    if show_console and not supports_launch_console(host):
        raise LocaliserError("Launch with Console is only available for Blender, Maya and Nuke on Windows")
    env = launch_environment(host, series, config, environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    if command is None:
        program = find_executable(host, series)
        if program is None:
            raise LocaliserError(f"{HOSTS[host].display_name} {series} was not found in the standard install folders")
        command = [str(program)]
        if show_console and host == "maya":
            command += ["-command", "outputWindow -show on;"]
    if show_console:
        env.setdefault("PYTHONUNBUFFERED", "1")
        if host == "maya":
            # Maya is a GUI executable that provides its own stdout/stderr Output Window.
            env.pop("MAYA_NO_CONSOLE_WINDOW", None)
            return subprocess.Popen(list(command), env=env, close_fds=True)
        # Redirecting even one stream makes Popen supply the tray's other handles instead.
        return subprocess.Popen(list(command), env=env, close_fds=True, creationflags=subprocess.CREATE_NEW_CONSOLE)

    flags = (subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if windows else 0
    return subprocess.Popen(
        list(command), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        close_fds=True, creationflags=flags,
    )
