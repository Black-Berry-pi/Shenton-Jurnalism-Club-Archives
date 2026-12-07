# Shenton College newsletter archive

## Run it locally

Requires Python 3.9 or newer. From the project folder, run:

```sh
python3 server.py
```

Open the local address printed in the terminal (usually
[http://127.0.0.1:8000](http://127.0.0.1:8000)). If that port is already in use,
the server selects another available port. It binds to this computer only and
has no package-install step. Press `Ctrl+C` in the terminal to stop it.

On first run, the server creates a random upload key, saves it locally, and
prints it in the terminal. Enter that key under **Manage newsletters** to
unlock uploads in that browser. The key stays in memory only until the page is
closed. The server prints the same key on later starts; keep it private. To
rotate it, stop the server, remove `data/.upload-token`, and start the server
again.

To upload a newsletter, choose its year and term, optionally add a short
description, then select the PDF. The title is generated automatically from
the term and year; no category is needed. PDFs can be up to 500 MB. The server
streams uploads to disk, but they still need enough free disk space.

Uploaded PDFs and the archive index are saved in `data/`. Back up that folder
to preserve the archive. It is excluded from Git so newsletters and the upload
key are not accidentally committed. All newsletters served by this local site
can be downloaded by anyone using this computer.

The site must be opened through the server, not directly as a `file://` page.
