# Public synthetic demo

The Pages demo is a static, offline rendering of the dashboard navigation. The build uses seed `20241129`, reference date `2025-12-31`, UTC timestamps, four fictional contributors, and four fictional repositories across two projects. It creates real temporary Git repositories, records Git observations, and emits a normalized JSON snapshot. No repository, settings file, cache, credential, private export, or live GitHub request is used.

## Local commands

```bash
make demo-build
make demo-serve
make demo-test
```

`make demo-build` writes only to ignored `build/pages/`. Open the loopback server at `http://127.0.0.1:8000/`. The same artifact works under the project Pages base path because all asset links are relative.

The browser provides navigation, project/repository/contributor filters, reset, theme switching, pagination, Plotly hover/zoom/legend behavior, and CSV/JSON downloads. These are finite interactions over precomputed data. GitHub refresh, credentials, changing local configuration, and production exports remain intentionally unavailable on Pages and require the local Streamlit application. The feature-parity contract is in `feature-parity.json`.

The Pages workflow builds in a clean runner, validates the allowlisted artifact, and deploys only successful `main` builds through the `github-pages` environment. Repository settings must use **Settings → Pages → Build and deployment → Source → GitHub Actions**. The expected URL is [the project Pages site](https://brenofariasdasilva.github.io/GitHub-Contribution-Analytics/) once the workflow has completed successfully.
