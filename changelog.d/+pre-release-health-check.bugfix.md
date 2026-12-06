Accept hook environments built on a pre-release Python (such as `3.15.0rc1`): the health check compared uv's
`version_info` with a version that dropped the pre-release tag, so pre-commit stopped with "expected environment for
python to be healthy immediately after install".
