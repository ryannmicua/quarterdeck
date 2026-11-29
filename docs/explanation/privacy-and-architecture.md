# Privacy and architecture

Quarterdeck keeps a local copy of deliberately saved items. See
[serving security](../how-to/serve-the-page.md#security-loopback-by-default)
for who can start conversations and use the other browser controls.

## What Quarterdeck reads and writes

- Item commands use the [item store and its lock](../reference/item-store.md).
  `add` copies body text from the named file or standard input into the store.
  A questions body can also name [local image attachments](../reference/item-store.md#question-images).
  With `--image`, `reply`, `post` and `converse` read the explicitly named image
  files and copy them into the [private reply image folder](../reference/item-store.md#store-layout).
  Catch-up commands use the same store. See which commands read the
  [optional config](../reference/cli-and-config.md#json-configuration).
- `render` reads the item store and the images attached to questions and
  options. Render inspects existing output files before replacing or retiring
  them. See the [render reference](../reference/cli-and-config.md#pages) for
  which items are exported.
- `serve` reads the item store to build pages and writes to it when users
  submit answers, send asks, start conversations, create and start tasks, send messages, acknowledge
  Firstmate messages, [pin, resolve or archive conversations](../reference/cli-and-config.md#pin-endpoint),
  or [acknowledge Catch-up notices](../reference/cli-and-config.md#catch-up-endpoint).
  It also writes the [local visit log](../reference/cli-and-config.md#visit-log).
  It serves only files listed for the requested item from
  the corresponding [private image folder](../reference/item-store.md#store-layout).
  It reads the TLS certificate and key if you supply them.
- A fleet check runs the configured home's read-only
  `bin/fm-fleet-snapshot.sh --local` without a model. See
  [when checks run](../reference/cli-and-config.md#workers-endpoint) and
  [who can run them](../how-to/serve-the-page.md#security-loopback-by-default).
- `service --write` writes the systemd unit. `url` reads it if it exists.
- `install` and `update` invoke the [user-local installer](../how-to/install.md).

Apart from the explicit file inputs above, the workers snapshot and the
read-only [task map](../how-to/see-work-under-way.md#link-to-a-conversation)
for the Under way tab, Quarterdeck reads no backlog, board, topic, report,
ledger or saved session from a Firstmate home, and it does not read terminal
text. It keeps only the work rows the snapshot reports, and never reads the
backlog itself. The
[saved workers reading](../reference/cli-and-config.md#workers-endpoint)
is kept in `workers-saved.json` next to the item store. Quarterdeck saves card asks, conversation
messages, replies and standalone updates in the [item store](../reference/item-store.md#conversations).
Quarterdeck writes nothing to the home except through the configured home's
`bin/fm-inbox.sh note` command when a user sends or retries an answer,
[card ask](../reference/cli-and-config.md#ask-endpoint), or
[conversation message](../reference/cli-and-config.md#conversation-endpoint).
It passes an answer as the part ID followed by the text.
Firstmate runs `quarterdeck reply`, `post` and `converse` on the same machine.
These commands save messages directly to the store and send no inbox note.
Quarterdeck never calls a model.

Firstmate handles any periodic checks for decisions made in chat or on review
pages. Quarterdeck records the [source supplied with `mark`](../how-to/read-answers.md)
and builds its [report](../how-to/read-the-report.md) from the local item store.

## Why items are stored by value

An item holds its own copy of what was saved: the link, the list, the
questions with their context. A file that changes or disappears
later does not change the item, so Q7.3 means the same thing tomorrow as
today. To correct a resource or question item's title, description or resource
links, use [`edit`](../how-to/save-items.md#edit-a-saved-item), which keeps the ID. To change a
list's entries or a question, remove the item and save a new one with `add`; removing
deletes its answers and messages. A conversation cannot be recreated with `add`, so
removing one deletes its messages, images and attached files for good.
To change its classification, use [`classify`](../how-to/classify-items.md#change-it-later).

## Network

See [serving security](../how-to/serve-the-page.md#security-loopback-by-default)
for the browser interface and who can reach it. Saving, rendering
and serving pages make no outbound requests or model calls. The installer
uses Git to clone or update the checkout.

The served Desk includes archived question and answer text in its HTML so the
Answered tab in Hold can search it in the browser. Each row in the Desk's
**Conversations** tab includes up to 200 characters of the latest message
after whitespace is collapsed. Watch uses the [saved workers reading](../reference/cli-and-config.md#watch-page).

Opening a link takes the browser to the saved destination. Pages do not embed
the server's config or store paths. See [inline web addresses](../reference/item-store.md#inline-web-addresses)
for how pages escape saved text and display links.
