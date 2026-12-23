# Contributing

This project welcomes reproducible reports and focused pull requests.

1. Describe the endpoint and issue; include a small public or synthetic fixture.
2. Avoid private datasets, API credentials or personal information.
3. Run `python -m unittest discover -s tests -v` before opening a PR.
4. If changing an output format, document compatibility and add an offline test.
5. Use a stable sort and known keys for live collection examples. Do not make
   live API calls in unit tests.

Useful first contributions: sample workflows for a second documented endpoint,
improved source metadata validation, or reproductions of schema changes.
Do not add dependencies without a demonstrated need.

Security-sensitive issues should be reported through the repository's private
vulnerability reporting feature if enabled; do not post credentials or private
data in public issues. Other problems can be reported in GitHub Issues.
