# Shenton College newsletter archive

## Run it locally

Requires Python 3.9 or newer. From the project folder, run:

```sh
python3 server.py
```

Open the local address printed in the terminal (usually
[http://127.0.0.1:8000](http://127.0.0.1:8000)). The server also prints a
network address to open on other computers connected to the same Wi-Fi/LAN. If
port 8000 is already in use, it selects another available port; use the port
shown in the printed addresses. It has no package-install step. Press `Ctrl+C`
in the terminal to stop it.

Use the printed network address on the other computer, not `127.0.0.1` (that
address always refers to the computer you're using). If macOS asks whether
Python may accept incoming connections, allow it. If the page still will not
load, check that both computers are on the same non-guest network and that
network/firewall settings allow connections between them.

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
key are not accidentally committed. Anyone who can reach the server on your
local network can view and download newsletters; uploading still requires the
private key. Do not expose this server directly to the internet.

The site must be opened through the server, not directly as a `file://` page.
