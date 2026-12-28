# Example plugin: code owners

A minimal RepoDoctor plugin. It reports a missing or empty `CODEOWNERS` file
in `.github/`, the repository root, or `docs/`.

```sh
python -m pip install ./examples/plugins/codeowners
repodoctor plugins
```

Enable it in the scanned project's RepoDoctor configuration. The optional
settings table makes its findings errors instead of warnings.

```toml
[tool.repodoctor]
plugins = ["codeowners"]

[tool.repodoctor.plugin_settings.codeowners]
severity = "error"
```

Findings appear under the **Code owners** check with codes such as
`codeowners:missing-codeowners`.
