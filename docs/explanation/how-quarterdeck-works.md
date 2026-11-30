# How Quarterdeck works

Quarterdeck saves your message first, then hands a note to Firstmate's inbox.
Firstmate answers by running a Quarterdeck command, which saves the reply
into the same file, and the Desk shows it as unread. Quarterdeck never talks
to Firstmate over a network connection and never calls a model.

This page is for engineers. It explains the parts, then follows one message
through them. For the stack and how it runs, see the
[tech stack reference](../reference/tech-stack.md). For each endpoint and
command, see the [CLI and configuration reference](../reference/cli-and-config.md).

Names below are functions and sections of `quarterdeck.py`, so they survive
edits better than line numbers. Search for them.

## The model

```mermaid
sequenceDiagram
    participant Browser as Browser: the Desk and item pages
    participant Server as Server: quarterdeck serve
    participant Store as Item store: items.json
    participant Inbox as Firstmate inbox
    participant Firstmate
    participant CLI as Command line: same quarterdeck.py
    participant systemd as systemd user service

    systemd->>Server: Start and restart on failure
    Browser->>Server: POST JSON
    Server->>Store: Save pending message under lock
    Server->>Inbox: Run bin/fm-inbox.sh note
    Inbox->>Firstmate: Publish note and wake Firstmate
    Firstmate->>CLI: Run quarterdeck reply
    CLI->>Store: Append reply under lock
    loop About every 10 s while visible
        Browser->>Server: GET updated lists
        Server->>Store: Read under lock
        Store-->>Server: Current items
        Server-->>Browser: Lists and version marker
    end
```

Two rules hold the design together:

1. **Save, then send.** The server writes your message to the store as
   `pending` before it calls the inbox. If the call fails, the message stays
   saved and you can retry it.
2. **One file, one lock.** The server and the command line are the same
   program. Both change `items.json` only while holding an exclusive lock on
   `items.json.lock`.

## The parts

| Part | What it does | Where in `quarterdeck.py` |
|---|---|---|
| Page scripts | Build the JSON request, reuse the message ID when a draft is retried, and read the Desk's lists again after a saved change. | Inline script in the page builders, such as `conversation_page` and `desk_tabs` |
| Server | Checks the `Origin` header, the content type and the configured Firstmate home, then routes each POST to a handler. Builds HTML on every page request. | `make_handler` (`do_GET`, `do_POST`), `make_server`, `serve` |
| Item store | One JSON file holding every item. A conversation's messages sit in `conversation.item`. | `store_path`, `read_store`, `check_store`, `append_conversation` |
| File lock | Takes an exclusive `flock` for writers, a shared one for readers, and replaces the file atomically. | `locked_store`, `changing_store`, `write_store` |
| Inbox adapter | Runs the home's `bin/fm-inbox.sh note` with a request ID that stays the same across retries. | `deliver_note`, `ask_note`, `ask_message` |
| Firstmate inbox | Outside this repository. Publishes the note and wakes Firstmate. Quarterdeck only checks the exit code. | The configured home's `bin/fm-inbox.sh` |
| Command line | `reply`, `post` and `converse` save Firstmate's side straight to the store. They send no inbox note. | `reply_item`, `post_update`, `converse` |
| Desk lists | Sort conversations into **Unread**, **For review** and the rest. | `unread_conversation`, `desk_conversation`, `conversation_groups` |
| Service unit | Runs `quarterdeck serve` in the background and restarts it on failure. | `service_unit`, `service` |

## One message, from the Desk and back

The data below is invented. IDs are shortened.

1. **You send.** The page generates a 32-character message ID and posts it.
   The home field is a hash that names the configured Firstmate home, not
   its path.

   ```http
   POST /conversations
   Content-Type: application/json

   {"id": "81a2…0017", "title": "Demo schedule",
    "text": "When does the demo start?", "home": "98e5…77c7"}
   ```

2. **The server checks.** `do_POST` requires an `Origin` that matches the
   `Host`, a JSON content type and a body under 256,000 bytes. It also needs
   an available `firstmate_home`.

3. **Save before delivery.** `start_conversation` takes the lock, allocates
   the next ID and writes the message as `pending` with a separate
   `request_id`. A repeated POST with the same message ID finds the saved
   message instead of creating a second item.

   ```json
   {"id": "81a2…0017", "author": "you", "text": "When does the demo start?",
    "at": "2026-11-03T13:00:00Z", "delivery": "pending",
    "request_id": "quarterdeck-22b9…0017", "home": "98e5…77c7"}
   ```

4. **Hand off the note.** `ask_message` calls `deliver_note`, which runs
   the inbox command with a 10-second timeout and no `FM_*` variables
   inherited. `ask_note` builds the text from the conversation ID, the
   message ID, the title and your message as typed. Attachments add a list
   of absolute paths at the end.

   ```text
   <home>/bin/fm-inbox.sh note --request-id quarterdeck-22b9…0017 --json -- \
     'CONVERSATION Q17 81a2…0017 Topic: Demo schedule
   When does the demo start?'
   ```

5. **Firstmate's side.** The inbox publishes the note and wakes Firstmate.
   That code lives in the Firstmate home. A retry with the same request ID
   reuses the first note, which is why `request_id` differs from the message
   ID.

6. **Record acceptance.** Exit code 0 sets `delivery` to `sent`. Any other
   result, including a timeout, leaves it `pending`, and the Desk offers a
   retry that sends the same request ID.

7. **Firstmate decides.** How Firstmate chooses its answer is outside this
   repository.

8. **Firstmate replies.** It runs the command line with the item and the
   message it answers.

   ```sh
   quarterdeck reply Q17 --ask 81a2…0017 --text "The demo starts at 14:00 UTC."
   ```

9. **Append an unread reply.** `reply_item` takes the lock, checks that the
   `--ask` ID is one of your messages on that item, and appends a message
   built by `firstmate_message`.

   ```json
   {"id": "cb39…0017", "author": "firstmate",
    "text": "The demo starts at 14:00 UTC.", "ask": "81a2…0017",
    "at": "2026-11-03T13:02:00Z", "read": false}
   ```

10. **The Desk shows it.** `unread_conversation` is true when a reply has
    `read: false` and the conversation does not wait in **For review**, so
    the row appears under **Unread**. Opening the reply posts to
    `/replies/read`, which sets `read` to true.

## How the page learns of a reply

Nothing is pushed. The browser asks.

- **The Desk.** While visible, it fetches `index.html?version=1` about every
  ten seconds, and once when the tab becomes visible. It reads the lists again
  only when the returned marker (`desk_version`) changed. A conversation
  open beside the lists reloads when it has a new message, unless you have
  typed in it.
- **A question set's page.** While visible, it fetches
  `<id>.discussion.json` about every ten seconds and updates its thread.
- **A conversation's own page, opened alone.** It does not check. Reload it.
  The Desk itself does.

## Limits

- **No push notifications.** The code has no Web Push, service worker or
  notification call. Whether a separate deployment adds phone alerts cannot be
  seen from this repository.
- **No live connection to Firstmate.** Delivery is an exit code. Whether
  Firstmate acts is not known to Quarterdeck.
- **Reads are polled.** A reply can take about ten seconds to show on an
  open, visible Desk, and longer on a hidden tab.
- **Single machine.** The lock is a local file lock. Two machines must not
  share one store.
- **Scope of what Quarterdeck reads.** See
  [privacy and architecture](privacy-and-architecture.md).

## Work record

Written from `quarterdeck.py` and `install.sh` as they stand at the commit that
adds this page. The Firstmate side (steps 5 and 7) is outside this repository
and was not read. Earlier drafts of this material predate formatting and
attachments in the note text, the Desk's version marker, and projects; the
text above reflects the current code.
