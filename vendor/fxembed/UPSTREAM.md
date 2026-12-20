# FxEmbed X parser reference

Source: https://github.com/FxEmbed/FxEmbed
Commit: `2e9097877863050749f7ab555ce0c77a8caa70b4`
License: MIT, retained in `LICENSE.md`.

This directory contains the unmodified reference files used to adapt X parsing
to Python. It is not a runnable FxEmbed deployment and contains no Node
dependencies or account credentials.

`yunx_downloader/core.py` reads public post metadata from
`https://api.fxtwitter.com/status/{id}` without account credentials. It
normalizes original photo URLs and selects MP4 variants from that response.
The TypeScript files here are upstream references only.
