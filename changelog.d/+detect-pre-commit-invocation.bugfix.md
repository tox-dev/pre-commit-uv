Fix `pre-commit` invocation detection in `_is_calling_pre_commit`: avoid `IndexError` when `sys.argv` contains only
`sys.executable`, match Windows executable names case-insensitively (including `pre-commit.EXE` and
`pre-commit-script.py`), and parse `-m` invocations accurately from `sys.orig_argv` (supporting attached/clustered forms
like `-mpre_commit` while avoiding false positives when another module receives `pre_commit` or `-m hook-impl`
arguments).
