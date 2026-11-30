# Tech stack

Scope: the code in this repository. For how the parts fit together, see
[how Quarterdeck works](../explanation/how-quarterdeck-works.md).

| Area | What it is | Where to look |
|---|---|---|
| Language | Python 3, standard library only. No third-party packages. | Imports at the top of `quarterdeck.py` |
| Program | One file, `quarterdeck.py`, that is both the command line and the web server. | `main`, `serve` |
| Web server | `http.server.ThreadingHTTPServer`, one thread per request. | `make_server`, `make_handler` |
| Transport | Plain HTTP on loopback by default, port 8765. HTTPS only when you pass `--tls-cert` and `--tls-key` (TLS 1.2 or newer), or when a proxy sets `X-Forwarded-Proto: https`. | `DEFAULT_PORT`, `tls_context` |
| Pages | HTML built by the server on each request, with inline CSS and a little inline JavaScript. No build step, no bundler, no framework. | `page_shell`, `list_page`, `item_page` |
| Storage | One JSON file, `items.json`, in `$XDG_STATE_HOME/quarterdeck` (default `~/.local/state/quarterdeck`). Images and attachments sit beside it. | `store_path`, [item store](item-store.md) |
| Concurrency | `fcntl.flock` on `items.json.lock`: exclusive to write, shared to read. Writes replace the file atomically. | `locked_store`, `changing_store`, `write_store` |
| Config | Optional JSON at `$XDG_CONFIG_HOME/quarterdeck.json`. Keys: `page_title`, `output_dir`, `base_path`, `firstmate_home`, `catch_up_days`. | `ALLOWED_CONFIG_KEYS`, [JSON configuration](cli-and-config.md#json-configuration) |
| Firstmate link | Runs `bin/fm-inbox.sh note` in the configured home. Replies come back through `quarterdeck reply`, `post` and `converse`. | `deliver_note` |
| Updates in the browser | Polling about every ten seconds while the page is visible. No push, no WebSocket, no service worker. | [How the page learns of a reply](../explanation/how-quarterdeck-works.md#how-the-page-learns-of-a-reply) |
| Install | `install.sh` clones the repository to `~/.local/share/quarterdeck`, links `quarterdeck` into `~/.local/bin` and creates a private config. `quarterdeck update` reruns it with `git pull --ff-only`. | `install.sh`, `run_installer` |
| Service | A systemd user unit, written by `quarterdeck service --write` (not by `install.sh`). `Restart=on-failure`. After `update`, restart it yourself. | `service_unit`, [update](../how-to/update.md) |
| Tests | `unittest`. Some tests drive headless Chrome and skip when `google-chrome` is missing. | `tests/`, [testing runbook](../testing-runbook.md) |
| Privacy guard | `scripts/privacy_guard.py --staged` rejects staged item stores, generated pages, host paths, private IPs, pull request links and ticket keys. It is run by hand; the repository installs no Git hook. | [Contributing](../../CONTRIBUTING.md) |
| CI | None. Validation is the local pipeline. | [Contributing](../../CONTRIBUTING.md) |

## Commands

```sh
python3 -m unittest discover -s tests -v
python3 scripts/privacy_guard.py --staged
```
