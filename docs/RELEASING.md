# Release process

The distribution name in pyproject.toml is **treasury-fiscaldata-toolkit**.
It is a proposed PyPI name; verify availability and ownership before the first
publish. A package name is not reserved by this repository.

## Local verification

```bash
python -m unittest discover -s tests -v
python -m pip install build twine
python -m build
python -m twine check dist/*
```

Install the built wheel in a fresh virtual environment and run
`treasury-data --help`. Verify source and version metadata before release.

## First PyPI publication

Use PyPI's official
[Trusted Publishing setup for a new project](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/).
The maintainer must sign in to PyPI and configure a pending publisher:

- Distribution: treasury-fiscaldata-toolkit
- Owner: ichbinhyeok
- Repository: treasury-finance-dataset-pipeline
- Workflow: publish.yml
- Environment: pypi

Configure the corresponding GitHub environment, optionally with approval
protection, and inspect the workflow and source on main. Run the Publish
package to PyPI workflow manually on main only after the name and trusted
publisher have been verified. No API token belongs in this repository.
The publish workflow does not run on pushes or pull requests.

PyPI release is not reversible in the sense that an uploaded distribution file
cannot be overwritten; increment the version if a new upload is necessary.

## Subsequent releases

Review the changelog, version, tests, and wheel, manually dispatch the
publication workflow, and confirm the project version is visible on PyPI.
Update installation instructions only after the release is actually available.
