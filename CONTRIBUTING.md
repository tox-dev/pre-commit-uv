# Contributing

## Check a change

Use tox for the Python test matrix and package checks:

```bash
tox run -e 3.15,type,pkg_meta
tox run -e fix
```

The `pkg_meta` environment builds an sdist and wheel, then runs Twine and check-wheel-contents on them. The pull request
workflow also tests Python 3.11 through 3.15 and free-threaded 3.15.

## Add release news

For a change that affects users, add a Markdown fragment such as `changelog.d/+seed-pip.bugfix.md`:

```markdown
Seed pip into hook environments that need it.
```

Use one fragment per distinct change; a pull request may include several fragments in different categories. Choose
`feature` for new behavior or Python support additions and removals, `change` for changed behavior, `bugfix` for fixes,
and `doc` for user documentation. Use `security`, `performance`, `deprecation`, `removal`, `breaking`, or `packaging`
only when the change affects users in that way. Leave the pull request number and credits out of the fragment: the
release adds the squash-merged pull request number and credits the commit's authors and co-authors.

For maintenance with no user-facing change, apply the `skip news` label. You can add it after opening the pull request;
the news check reruns when labels change. Maintenance bot pull requests without fragments receive the label
automatically. A bot pull request that supplies a fragment must pass the same fragment validation as a human one.

## Make a release

Run **Prepare release** on `main`. The default `auto` option selects a major version for a `breaking` fragment, a minor
version for a `feature` fragment, and a patch version for other categories. The workflow builds and formats
`CHANGELOG.md`, runs `release-creator contributors` to add new contributors from the commit authors and co-authors, runs
`prek` on the result, and uses the repository-scoped App to push the release commit and tag. The tag workflow builds the
distribution, publishes it to PyPI through trusted publishing, then creates the GitHub Release from the tagged
changelog. The workflow does not ask for a version string.

## Build a wheel without an SBOM

Wheels include a software bill of materials (SBOM) by default. If your distribution lacks
[python-sbom](https://pypi.org/project/python-sbom/), set `PYTHON_SBOM_DISABLE=1` to skip generation.

For `--no-isolation`, install [build](https://build.pypa.io/) and the packages listed under `build-system.requires` in
`pyproject.toml`. You still need [python-sbom-backend](https://pypi.org/project/python-sbom-backend/) because it reads
`PYTHON_SBOM_DISABLE`. From the unpacked source distribution, run

```bash
PYTHON_SBOM_DISABLE=1 python3 -m build --wheel --no-isolation
```

## Tests

Add a test for every new feature and bug fix. A change without a test needs a reason in the pull request description.
