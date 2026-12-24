# Contributing to QuantForge

For a bug, use the [issue forms](https://github.com/Ashwani219/QuantForge/issues/new/choose) and include the smallest synthetic example that demonstrates it. Discuss changes to execution rules in an issue before starting a large patch.

## Run locally

Fork the repository, clone your fork and open its root directory. Python 3.10 or later is sufficient. No broker login or third-party packages are required.

```sh
git switch -c fix/example
python -m unittest discover -s tests -v
python -m quantforge examples/synthetic.csv --audit
```

On Windows you can use `py` instead of `python`. Inspect the output in `report/index.html` and `report/trades.csv`. Keep generated files out of the commit.

## Open a pull request

1. Keep each change focused. For a bug, add a test that fails before the fix.
2. For indicators or execution changes, show the relevant candles, signal times, expected fills and costs. Check that future bars cannot change earlier signals.
3. Update the README for user-facing changes. Run the tests again.
4. Push your branch and open a pull request against `main`. Explain the change, link the issue and list the checks you ran.

Use synthetic data and code you have permission to share. Never post API keys, account identifiers, client strategies or private trading records. Contributions are distributed under the project's [MIT license](LICENSE).
