from __future__ import annotations

import platform
import sys
from importlib import reload
from importlib.metadata import version
from pathlib import Path
from shutil import which
from subprocess import check_call, check_output
from textwrap import dedent
from typing import Final

import pytest
from pre_commit import main
from pre_commit.languages import python
from pre_commit.prefix import Prefix
from uv import find_uv_bin

from pre_commit_uv._pre_commit_patch import _is_calling_pre_commit, patch

_PRECOMMIT_FILE: Final[str] = ".pre-commit-config.yaml"
_UV_VERSION: Final[str] = version("uv")
_PRE_COMMIT_UV_VERSION: Final[str] = version("pre-commit-uv")
_VERSION: Final[str] = "default"
_MAJOR_MINOR: Final[str] = f"{sys.version_info[0]}.{sys.version_info[1]}"
_FULL_VERSION: Final[str] = platform.python_version().rstrip("+")
_WRONG_VERSION: Final[str] = f"{sys.version_info[0]}.{sys.version_info[1] + 1}"


@pytest.fixture
def git_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    conf_file = tmp_path / _PRECOMMIT_FILE
    conf = """
    repos:
      - repo: https://github.com/tox-dev/pyproject-fmt
        rev: "2.2.0"
        hooks:
          - id: pyproject-fmt
    """
    conf_file.write_text(dedent(conf))
    monkeypatch.setenv("PRE_COMMIT_HOME", str(tmp_path / "store"))
    monkeypatch.chdir(tmp_path)
    git = which("git")
    assert git is not None
    check_call([git, "init"])
    return tmp_path


@pytest.fixture
def install_hook(git_repo: Path) -> None:
    pre_commit = which("pre-commit")
    assert pre_commit is not None
    check_call([pre_commit, "install", "--install-hooks", "-c", str(git_repo / _PRECOMMIT_FILE)])
    check_call([pre_commit, "clean"])  # ensures that 'install_environment' gets called


@pytest.mark.usefixtures("install_hook")
def test_run_precommit_hook(git_repo: Path) -> None:
    hook_result = check_output([str(git_repo / ".git" / "hooks" / "pre-commit")], encoding="utf-8")
    assert (
        f"[INFO] Using pre-commit with uv {_UV_VERSION} via pre-commit-uv {_PRE_COMMIT_UV_VERSION}"
        in hook_result.splitlines()
    )


@pytest.mark.usefixtures("install_hook")
def test_call_as_module() -> None:
    run_result = check_output([sys.executable, "-m", "pre_commit", "run", "-a", "--color", "never"], encoding="utf-8")
    assert (
        f"[INFO] Using pre-commit with uv {_UV_VERSION} via pre-commit-uv {_PRE_COMMIT_UV_VERSION}"
        in run_result.splitlines()
    )


def test_install(git_repo: Path, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FORCE_PRE_COMMIT_UV_PATCH", "1")

    reload(main)
    reload(sys.modules[patch.__module__])
    patch()
    main.main(["install-hooks", "-c", str(git_repo / _PRECOMMIT_FILE)])

    assert caplog.messages == [
        "Initializing environment for https://github.com/tox-dev/pyproject-fmt.",
        "Installing environment for https://github.com/tox-dev/pyproject-fmt.",
        "Once installed this environment will be reused.",
        "This may take a few minutes...",
        f"Using pre-commit with uv {_UV_VERSION} via pre-commit-uv {_PRE_COMMIT_UV_VERSION}",
    ]


def test_install_seeds_pip(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FORCE_PRE_COMMIT_UV_PATCH", "1")

    patch()
    main.main(["install-hooks", "-c", str(git_repo / _PRECOMMIT_FILE)])

    env_dirs = list((git_repo / "store").rglob("py_env-*"))
    assert env_dirs, "expected at least one hook environment"
    result = check_output([str(next((env_dirs[0] / "bin").glob("python*"))), "-c", "import pip"], encoding="utf-8")
    assert not result


def test_install_into_hook_env_when_uv_python_is_a_path(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    other = git_repo / "other"
    check_call([find_uv_bin(), "venv", "--python", sys.executable, str(other)])
    monkeypatch.setenv("UV_PYTHON", str(Path(python.bin_dir(str(other))) / python.win_exe("python")))
    monkeypatch.setenv("FORCE_PRE_COMMIT_UV_PATCH", "1")

    patch()
    main.main(["install-hooks", "-c", str(git_repo / _PRECOMMIT_FILE)])

    env_dirs = list((git_repo / "store").rglob("py_env-*"))
    assert len(env_dirs) == 1
    assert (Path(python.bin_dir(str(env_dirs[0]))) / python.win_exe("pyproject-fmt")).exists()
    assert not (Path(python.bin_dir(str(other))) / python.win_exe("pyproject-fmt")).exists()


_TEST_INSTALL_WITH_UV_CONFIG_CASES: Final[list[tuple[str, str]]] = [
    (
        "pyproject.toml",
        """
[[tool.uv.index]]
name = "internal"
url = "https://pypi.org/simple/"
default = true
""",
    ),
    (
        "uv.toml",
        """
[[index]]
name = "internal"
url = "https://pypi.org/simple/"
default = true
""",
    ),
]


@pytest.mark.parametrize(
    ("file_name", "content"),
    _TEST_INSTALL_WITH_UV_CONFIG_CASES,
)
def test_install_with_uv_config(
    git_repo: Path,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    file_name: str,
    content: str,
) -> None:
    (git_repo / file_name).write_text(dedent(content))

    monkeypatch.setenv("FORCE_PRE_COMMIT_UV_PATCH", "1")

    patch()
    main.main(["install-hooks", "-c", str(git_repo / _PRECOMMIT_FILE)])

    assert caplog.messages == [
        "Initializing environment for https://github.com/tox-dev/pyproject-fmt.",
        "Installing environment for https://github.com/tox-dev/pyproject-fmt.",
        "Once installed this environment will be reused.",
        "This may take a few minutes...",
        f"Using pre-commit with uv {_UV_VERSION} via pre-commit-uv {_PRE_COMMIT_UV_VERSION}",
    ]


_TEST_INSTALL_WITH_UV_CONFIG_RAISES_ERROR_CASES: Final[list[tuple[str, str]]] = [
    (
        "pyproject.toml",
        """
[[tool.uv.index]]
name = "internal"
url = "https://pypi.example/simple/"
default = true
""",
    ),
    (
        "uv.toml",
        """
[[index]]
name = "internal"
url = "https://pypi.example/simple/"
default = true
""",
    ),
]


@pytest.mark.parametrize(("file_name", "content"), _TEST_INSTALL_WITH_UV_CONFIG_RAISES_ERROR_CASES)
def test_install_with_uv_config_raises_error(
    git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    file_name: str,
    content: str,
) -> None:
    # Test to make sure that uv config is used for non default pypi repos.
    (git_repo / file_name).write_text(dedent(content))

    monkeypatch.setenv("FORCE_PRE_COMMIT_UV_PATCH", "1")

    patch()

    # would raise SystemExit due to bad config
    with pytest.raises(SystemExit):
        main.main(["install-hooks", "-c", str(git_repo / _PRECOMMIT_FILE)])


@pytest.fixture
def patched_pre_commit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FORCE_PRE_COMMIT_UV_PATCH", "1")
    patch()
    with pytest.raises(SystemExit) as result:
        main.main(["--version"])
    assert result.value.code == 0


@pytest.mark.usefixtures("patched_pre_commit")
def test_health_check_truncated_version_passes(tmp_path: Path) -> None:
    # uv >=0.11.22 writes only the major.minor into pyvenv.cfg (see issue #152).
    prefix = _make_env(tmp_path, f"version_info = {_MAJOR_MINOR}\nbase-executable = {sys.executable}\n")

    assert python.health_check(prefix, _VERSION) is None


def _make_env(tmp_path: Path, pyvenv_cfg: str | None) -> Prefix:
    envdir = tmp_path / f"py_env-{_VERSION}"
    bin_dir = python.bin_dir(str(envdir))
    (tmp_path / bin_dir).mkdir(parents=True)
    (tmp_path / bin_dir / python.win_exe("python")).symlink_to(sys.executable)
    if pyvenv_cfg is not None:
        (envdir / "pyvenv.cfg").write_text(pyvenv_cfg)
    return Prefix(str(tmp_path))


@pytest.mark.usefixtures("patched_pre_commit")
def test_health_check_full_version_passes(tmp_path: Path) -> None:
    prefix = _make_env(tmp_path, f"version_info = {_FULL_VERSION}\nbase-executable = {sys.executable}\n")

    assert python.health_check(prefix, _VERSION) is None


@pytest.mark.skipif(sys.platform == "win32", reason="the stand-in interpreter is a shebang script")
@pytest.mark.usefixtures("patched_pre_commit")
@pytest.mark.parametrize(
    ("written", "reported"),
    [
        # uv writes platform.python_version() for an interpreter it does not manage, so a pre-release keeps its tag
        pytest.param("3.16.0a2", "3.16.0a2", id="pre-release"),
        # and a local build loses the "+" that marks it
        pytest.param("3.16.0", "3.16.0+", id="local-build"),
    ],
)
def test_health_check_interpreter_version_passes(tmp_path: Path, written: str, reported: str) -> None:
    assert python.health_check(_make_env_reporting(tmp_path, written, reported), _VERSION) is None


def _make_env_reporting(tmp_path: Path, written: str, reported: str) -> Prefix:
    prefix = _make_env(tmp_path, f"version_info = {written}\n")
    python_exe = tmp_path / python.bin_dir(str(tmp_path / f"py_env-{_VERSION}")) / "python"
    python_exe.unlink()
    python_exe.write_text(
        dedent(f"""\
        #!{sys.executable}
        import sys
        sys.version = {sys.version.replace(sys.version.split()[0], reported, 1)!r}
        exec(sys.argv[-1])
        """)
    )
    python_exe.chmod(0o755)
    return prefix


@pytest.mark.skipif(sys.platform == "win32", reason="the stand-in interpreter is a shebang script")
@pytest.mark.usefixtures("patched_pre_commit")
def test_health_check_other_pre_release_fails(tmp_path: Path) -> None:
    result = python.health_check(_make_env_reporting(tmp_path, "3.16.0a1", "3.16.0a2"), _VERSION)

    assert result == (
        "virtualenv python version did not match created version:\n"
        "- actual version: 3.16.0a2\n"
        "- expected version: 3.16.0a1\n"
    )


@pytest.mark.usefixtures("patched_pre_commit")
def test_health_check_no_base_executable_passes(tmp_path: Path) -> None:
    prefix = _make_env(tmp_path, f"version_info = {_MAJOR_MINOR}\n")

    assert python.health_check(prefix, _VERSION) is None


@pytest.mark.usefixtures("patched_pre_commit")
def test_health_check_version_mismatch_fails(tmp_path: Path) -> None:
    result = python.health_check(_make_env(tmp_path, f"version_info = {_WRONG_VERSION}\n"), _VERSION)

    assert result is not None
    assert "virtualenv python version did not match created version" in result
    assert f"- expected version: {_WRONG_VERSION}" in result


@pytest.mark.usefixtures("patched_pre_commit")
def test_health_check_base_executable_mismatch_fails(tmp_path: Path) -> None:
    prefix = _make_env(tmp_path, f"version_info = {_MAJOR_MINOR}\nbase-executable = /does/not/exist/python\n")

    result = python.health_check(prefix, _VERSION)

    assert result is not None
    assert "base executable version did not match created version" in result


@pytest.mark.usefixtures("patched_pre_commit")
def test_health_check_missing_pyvenv_cfg(tmp_path: Path) -> None:
    prefix = _make_env(tmp_path, None)

    assert python.health_check(prefix, _VERSION) == "pyvenv.cfg does not exist (old virtualenv?)"


@pytest.mark.parametrize(
    "contents",
    [
        pytest.param("# comment\nhome = /usr\n", id="no-version"),
        pytest.param("version_info = 3=15\n", id="extra-equals"),
    ],
)
@pytest.mark.usefixtures("patched_pre_commit")
def test_health_check_missing_version_info(tmp_path: Path, contents: str) -> None:
    prefix = _make_env(tmp_path, contents)

    assert python.health_check(prefix, _VERSION) == "created virtualenv's pyvenv.cfg is missing `version_info`"


@pytest.mark.parametrize(
    ("argv", "orig_argv", "platform_name", "expected"),
    [
        pytest.param([], [], "linux", False, id="empty-argv"),
        pytest.param([""], ["python"], "linux", False, id="empty-argv0"),
        pytest.param([sys.executable], [sys.executable], "linux", False, id="executable-only"),
        pytest.param(
            [sys.executable, "/usr/bin/pre-commit", "run"],
            [sys.executable, "/usr/bin/pre-commit", "run"],
            "linux",
            True,
            id="executable-then-pre-commit",
        ),
        pytest.param(
            [sys.executable.upper()],
            [sys.executable.upper()],
            "win32",
            False,
            id="win-executable-upper-only",
        ),
        pytest.param(
            [sys.executable.upper(), "C:/venv/Scripts/pre-commit.EXE", "run"],
            [sys.executable.upper(), "C:/venv/Scripts/pre-commit.EXE", "run"],
            "win32",
            True,
            id="win-executable-upper-then-pre-commit",
        ),
        pytest.param(
            [sys.executable.replace("\\", "/").upper(), "C:/venv/Scripts/pre-commit.exe", "run"],
            [sys.executable.replace("\\", "/").upper(), "C:/venv/Scripts/pre-commit.exe", "run"],
            "win32",
            True,
            id="win-executable-mixed-slash-then-pre-commit",
        ),
        pytest.param(["/usr/bin/pre-commit", "run"], ["python", "/usr/bin/pre-commit"], "linux", True, id="posix-bin"),
        pytest.param(["/usr/bin/PRE-COMMIT"], ["python", "/usr/bin/PRE-COMMIT"], "linux", False, id="posix-upper"),
        pytest.param(
            ["C:/venv/Scripts/pre-commit.exe"],
            ["python", "C:/venv/Scripts/pre-commit.exe"],
            "win32",
            True,
            id="win-exe-lower",
        ),
        pytest.param(
            ["C:/venv/Scripts/pre-commit.EXE"],
            ["python", "C:/venv/Scripts/pre-commit.EXE"],
            "win32",
            True,
            id="win-exe-upper",
        ),
        pytest.param(
            ["C:/venv/Scripts/PRE-COMMIT.EXE"],
            ["python", "C:/venv/Scripts/PRE-COMMIT.EXE"],
            "win32",
            True,
            id="win-all-upper",
        ),
        pytest.param(
            ["C:/venv/Scripts/pre-commit"],
            ["python", "C:/venv/Scripts/pre-commit"],
            "win32",
            True,
            id="win-no-ext",
        ),
        pytest.param(
            ["C:/venv/Scripts/pre-commit-script.py"],
            ["python", "C:/venv/Scripts/pre-commit-script.py"],
            "win32",
            True,
            id="win-script-py",
        ),
        pytest.param(
            ["C:/venv/Scripts/PRE-COMMIT-SCRIPT.PY"],
            ["python", "C:/venv/Scripts/PRE-COMMIT-SCRIPT.PY"],
            "win32",
            True,
            id="win-script-py-upper",
        ),
        pytest.param(["-m", "run"], ["python", "-m", "pre_commit", "run"], "linux", True, id="module-space"),
        pytest.param(["-m", "run"], ["python", "-mpre_commit", "run"], "linux", True, id="module-attached"),
        pytest.param(
            ["-m", "hook-impl", "--hook-dir", ".git/hooks"],
            ["python", "-mpre_commit", "hook-impl", "--hook-dir", ".git/hooks"],
            "linux",
            True,
            id="hook-impl-attached",
        ),
        pytest.param(
            ["-m", "run"],
            ["python", "-u", "-m", "pre_commit", "run"],
            "linux",
            True,
            id="module-after-flag",
        ),
        pytest.param(
            ["-m", "run"],
            ["python", "-um", "pre_commit", "run"],
            "linux",
            True,
            id="module-clustered-space",
        ),
        pytest.param(
            ["-m", "run"],
            ["python", "-umpre_commit", "run"],
            "linux",
            True,
            id="module-clustered-attached",
        ),
        pytest.param(
            ["-m", "run"],
            ["python", "-W", "ignore", "-X", "utf8", "-m", "pre_commit", "run"],
            "linux",
            True,
            id="module-after-arg-flags",
        ),
        pytest.param(
            ["-m", "run"],
            ["python", "-Wignore", "-Xutf8", "-m", "pre_commit", "run"],
            "linux",
            True,
            id="module-after-attached-arg-flags",
        ),
        pytest.param(
            ["-m", "run"],
            ["python", "-uW", "ignore", "-uX", "utf8", "-m", "pre_commit", "run"],
            "linux",
            True,
            id="module-after-clustered-arg-flags",
        ),
        pytest.param(
            ["-m", "run"],
            ["python", "-uWignore", "-uXutf8", "-m", "pre_commit", "run"],
            "linux",
            True,
            id="module-after-clustered-attached-arg-flags",
        ),
        pytest.param(
            ["-m", "tests"],
            ["python", "-Wmpre_commit", "-m", "pytest", "tests"],
            "linux",
            False,
            id="attached-W-containing-m",
        ),
        pytest.param(
            ["-m", "tests"],
            ["python", "-Xmpre_commit", "-m", "pytest", "tests"],
            "linux",
            False,
            id="attached-X-containing-m",
        ),
        pytest.param(
            ["-m", "run"],
            ["python", "-W", "-m", "-m", "pre_commit", "run"],
            "linux",
            True,
            id="module-after-W-taking-dash-m",
        ),
        pytest.param(
            ["-m", "run"],
            ["python", "--check-hash-based-pycs", "always", "-m", "pre_commit", "run"],
            "linux",
            True,
            id="module-after-long-opt-space",
        ),
        pytest.param(
            ["-m", "run"],
            ["python", "--unknown", "-m", "pre_commit", "run"],
            "linux",
            True,
            id="module-after-other-long-opt",
        ),
        pytest.param(
            ["-m", "--version"],
            ["python", "-m", "pre_commit.__main__", "--version"],
            "linux",
            True,
            id="module-dunder-main",
        ),
        pytest.param(
            ["-m", "--version"],
            ["python", "-m", "pre_commit.main", "--version"],
            "linux",
            False,
            id="module-main",
        ),
        pytest.param(
            ["-m"],
            ["python", "-m", "pre_commit.util"],
            "linux",
            False,
            id="module-other-submodule",
        ),
        pytest.param(
            ["-m", "pre_commit"],
            ["python", "-m", "pytest", "pre_commit"],
            "linux",
            False,
            id="other-module-with-pre-commit-arg",
        ),
        pytest.param(
            ["-m", "tests"],
            ["python", "-W", "pre_commit", "-m", "pytest", "tests"],
            "linux",
            False,
            id="other-module-with-W-pre-commit",
        ),
        pytest.param(
            ["-m", "pre_commit"],
            ["python", "--", "-m", "pre_commit"],
            "linux",
            False,
            id="double-dash-script-named-dash-m",
        ),
        pytest.param(
            ["-m"],
            ["python", "-c", "pass", "-m", "pre_commit"],
            "linux",
            False,
            id="dash-c-stops-parsing",
        ),
        pytest.param(
            ["-m"],
            ["python", "-uc", "pass", "-m", "pre_commit"],
            "linux",
            False,
            id="clustered-c-stops-parsing",
        ),
        pytest.param(
            ["-m"],
            ["python", "-ucm", "pre_commit"],
            "linux",
            False,
            id="clustered-cm-stops-parsing",
        ),
        pytest.param(
            ["-m"],
            ["python", "script.py", "-m", "pre_commit"],
            "linux",
            False,
            id="positional-script-stops-parsing",
        ),
        pytest.param(
            ["-m"],
            ["python", "", "-m", "pre_commit"],
            "linux",
            False,
            id="empty-arg-stops-parsing",
        ),
        pytest.param(
            ["-m"],
            [],
            "linux",
            False,
            id="empty-orig-argv",
        ),
        pytest.param(
            ["-m"],
            ["python", "-"],
            "linux",
            False,
            id="stdin-stops-parsing",
        ),
        pytest.param(
            ["-m"],
            ["python", "-m"],
            "linux",
            False,
            id="dangling-dash-m",
        ),
        pytest.param(
            ["-m"],
            ["python", "-u"],
            "linux",
            False,
            id="no-dash-m-in-orig-argv",
        ),
        pytest.param(
            ["/usr/bin/pytest", "-m", "hook-impl"],
            ["python", "/usr/bin/pytest", "-m", "hook-impl"],
            "linux",
            False,
            id="pytest-marker-hook-impl",
        ),
    ],
)
def test_is_calling_pre_commit(
    monkeypatch: pytest.MonkeyPatch,
    argv: list[str],
    orig_argv: list[str],
    platform_name: str,
    *,
    expected: bool,
) -> None:
    monkeypatch.delenv("FORCE_PRE_COMMIT_UV_PATCH", raising=False)
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(sys, "orig_argv", orig_argv)
    monkeypatch.setattr(sys, "platform", platform_name)

    assert _is_calling_pre_commit() is expected


def test_module_main_not_patched(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FORCE_PRE_COMMIT_UV_PATCH", raising=False)
    out = check_output(
        [sys.executable, "-W", "error::RuntimeWarning", "-m", "pre_commit.main", "--version"], encoding="utf-8"
    )
    assert "pre-commit-uv=" not in out
