Use uv for `python -mpre_commit` and Windows launchers such as `pre-commit.EXE`. Skip unrelated commands such as
`pytest -m hook-impl` and avoid an `IndexError` when Python receives only its executable path.
