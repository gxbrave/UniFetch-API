# FxEmbed X parser reference

Source: https://github.com/FxEmbed/FxEmbed
Commit: `2e9097877863050749f7ab555ce0c77a8caa70b4`
License: MIT, retained in `LICENSE.md`.

This directory contains the unmodified reference files used to adapt X parsing
to Python. It is not a runnable FxEmbed deployment and contains no Node
dependencies or account credentials.

`yunx_downloader/core.py` reads public post metadata from
`https://api.fxtwitter.com/status/{id}` and uses VxTwitter as a fallback.
Both requests use only the post ID, without account credentials. The Python
code normalizes original photo URLs and selects MP4 variants.
The TypeScript files here are upstream references only.
