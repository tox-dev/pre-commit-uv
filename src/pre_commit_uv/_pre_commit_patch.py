"""Package root."""

from __future__ import annotations

__lazy_modules__ = [
    "pathlib",
]

# only import built-ins at top level to avoid interpreter startup overhead
import os
import pathlib
import sys
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from typing import Protocol

    from pre_commit.prefix import Prefix

    class _PatchablePython(Protocol):
        get_default_version: Callable[[], str]
        install_environment: Callable[[Prefix, str, Sequence[str]], None]
        health_check: Callable[[Prefix, str], str | None]


_ORIGINAL_MAIN = None
_ORIGINAL_GET_DEFAULT_VERSION = None


def patch() -> None:
    global _ORIGINAL_MAIN
    if _ORIGINAL_MAIN is not None:  # already patched, nothing more to do
        return

    if _is_calling_pre_commit() and os.environ.get("DISABLE_PRE_COMMIT_UV_PATCH") is None:
        from pre_commit import main  # ruff:ignore[import-outside-top-level] loaded only when pre-commit runs, keeping startup cheap

        _ORIGINAL_MAIN, main.main = main.main, _new_main  # ty: ignore[invalid-assignment] pre-commit exposes main as a plain function we patch on purpose
        if "--version" in sys.argv:
            from importlib.metadata import version  # ruff:ignore[import-outside-top-level] loaded only when pre-commit runs, keeping startup cheap

            from pre_commit import constants  # ruff:ignore[import-outside-top-level] loaded only when pre-commit runs, keeping startup cheap

            constants.VERSION = f"{constants.VERSION} (pre-commit-uv={version('pre-commit-uv')}, uv={version('uv')})"


def _is_calling_pre_commit() -> bool:
    if "FORCE_PRE_COMMIT_UV_PATCH" in os.environ:
        return True
    if not sys.argv or not sys.argv[0]:
        return False
    if sys.argv[0] == "-m":
        # At startup Python replaces the module name with "-m" and keeps its arguments intact.
        target = sys.orig_argv[-len(sys.argv)]
        return (target.partition("m")[2] if target.startswith("-") else target) in {"pre_commit", "pre_commit.__main__"}
    calling = sys.argv[0]
    if len(sys.argv) > 1 and os.path.normcase(calling) == os.path.normcase(sys.executable):
        calling = sys.argv[1]
    name = os.path.split(calling)[1]
    if sys.platform == "win32":
        return name.lower() in {"pre-commit", "pre-commit.exe", "pre-commit-script.py"}
    return name == "pre-commit"


def _new_main(argv: Sequence[str] | None = None) -> int:
    # imports applied locally to avoid patching import overhead cost
    from functools import cache  # ruff:ignore[import-outside-top-level] loaded only when pre-commit runs, keeping startup cheap

    from pre_commit.languages import python  # ruff:ignore[import-outside-top-level] loaded only when pre-commit runs, keeping startup cheap

    def _install_environment(
        prefix: Prefix,
        version: str,
        additional_dependencies: Sequence[str],
    ) -> None:
        import logging  # ruff:ignore[import-outside-top-level] loaded only when pre-commit runs, keeping startup cheap

        from pre_commit.git import get_root  # ruff:ignore[import-outside-top-level] loaded only when pre-commit runs, keeping startup cheap
        from pre_commit.lang_base import environment_dir, setup_cmd  # ruff:ignore[import-outside-top-level] loaded only when pre-commit runs, keeping startup cheap
        from pre_commit.util import cmd_output_b, win_exe  # ruff:ignore[import-outside-top-level] loaded only when pre-commit runs, keeping startup cheap

        project_root_dir = get_root()

        logger = logging.getLogger("pre_commit")
        logger.info("Using pre-commit with uv %s via pre-commit-uv %s", uv_version(), self_version())
        uv = _uv()
        # norm_version returns None both for the default version and for an explicit version matching this
        # interpreter; only the default may follow UV_PYTHON, an explicit pin must keep this interpreter
        normalized = python.norm_version(version)
        if normalized is not None:
            py = normalized
        elif version == "default":
            py = os.environ.get("UV_PYTHON") or sys.executable
        else:
            py = sys.executable
        env_dir = environment_dir(prefix, python.ENVIRONMENT_DIR, version)
        venv_cmd = [
            uv,
            "--project",
            project_root_dir,
            "venv",
            "--seed",
            env_dir,
            "-p",
            py,
        ]
        cmd_output_b(*venv_cmd, cwd="/")

        with python.in_env(prefix, version):
            setup_cmd(
                prefix,
                (
                    uv,
                    "--project",
                    project_root_dir,
                    "pip",
                    "install",
                    # name the hook environment explicitly, so UV_PYTHON or UV_SYSTEM_PYTHON cannot redirect the install
                    "--python",
                    prefix.path(python.bin_dir(env_dir), win_exe("python")),
                    ".",
                    *additional_dependencies,
                ),
            )

    @cache
    def _uv() -> str:
        from uv import find_uv_bin  # ruff:ignore[import-outside-top-level] loaded only when pre-commit runs, keeping startup cheap

        return find_uv_bin()

    @cache
    def self_version() -> str:
        from importlib.metadata import version  # ruff:ignore[import-outside-top-level] loaded only when pre-commit runs, keeping startup cheap

        return version("pre-commit-uv")

    @cache
    def uv_version() -> str:
        from importlib.metadata import version  # ruff:ignore[import-outside-top-level] loaded only when pre-commit runs, keeping startup cheap

        return version("uv")

    global _ORIGINAL_GET_DEFAULT_VERSION  # ruff:ignore[global-statement] captured once, before the patch is installed
    if _ORIGINAL_GET_DEFAULT_VERSION is None:
        _ORIGINAL_GET_DEFAULT_VERSION = python.get_default_version
    patched = cast("_PatchablePython", python)
    patched.get_default_version = _get_default_version
    patched.install_environment = _install_environment
    patched.health_check = _health_check
    assert _ORIGINAL_MAIN is not None  # ruff:ignore[assert] patch sets _ORIGINAL_MAIN before installing _new_main
    return _ORIGINAL_MAIN(argv)


def _get_default_version() -> str:
    # pre-commit resolves the default version before install_environment runs, which would make it
    # indistinguishable from an explicit pin of the same version; keep the "default" marker when UV_PYTHON
    # is set so that only the default version follows it
    if os.environ.get("UV_PYTHON"):
        return "default"
    assert _ORIGINAL_GET_DEFAULT_VERSION is not None  # ruff:ignore[assert] set before _get_default_version is installed
    return _ORIGINAL_GET_DEFAULT_VERSION()


def _health_check(prefix: Prefix, version: str) -> str | None:
    # uv may record fewer version components in pyvenv.cfg than pre-commit expects (e.g. "3.14" vs "3.14.6"),
    # so compare only the components uv actually wrote rather than requiring an exact string match
    from pre_commit.lang_base import environment_dir  # ruff:ignore[import-outside-top-level] loaded only when pre-commit runs, keeping startup cheap
    from pre_commit.languages import python  # ruff:ignore[import-outside-top-level] loaded only when pre-commit runs, keeping startup cheap
    from pre_commit.util import win_exe  # ruff:ignore[import-outside-top-level] loaded only when pre-commit runs, keeping startup cheap

    pyvenv_cfg = pathlib.Path(environment_dir(prefix, python.ENVIRONMENT_DIR, version)) / "pyvenv.cfg"
    if not pyvenv_cfg.exists():
        return "pyvenv.cfg does not exist (old virtualenv?)"

    cfg = python._read_pyvenv_cfg(str(pyvenv_cfg))  # ruff:ignore[private-member-access] no public parser in pre-commit
    if "version_info" not in cfg:
        return "created virtualenv's pyvenv.cfg is missing `version_info`"
    expected = cfg["version_info"].split(".")

    targets = [("virtualenv python", prefix.path(python.bin_dir(str(pyvenv_cfg.parent)), win_exe("python")))]
    if "base-executable" in cfg:
        targets.append(("base executable", cfg["base-executable"]))
    for label, exe in targets:
        if (actual := _version_info(exe)).split(".")[: len(expected)] != expected:
            return (
                f"{label} version did not match created version:\n"
                f"- actual version: {actual}\n"
                f"- expected version: {cfg['version_info']}\n"
            )
    return None


def _version_info(exe: str) -> str:
    from pre_commit.util import CalledProcessError, cmd_output  # ruff:ignore[import-outside-top-level] loaded only when pre-commit runs, keeping startup cheap

    try:
        # uv writes this string as version_info: a pre-release keeps its tag (3.15.0rc1), a local build loses its "+"
        return cmd_output(exe, "-S", "-c", 'import platform;print(platform.python_version().rstrip("+"))')[1].strip()
    except CalledProcessError:
        return f"<<error retrieving version from {exe}>>"


__all__ = [
    "patch",
]
