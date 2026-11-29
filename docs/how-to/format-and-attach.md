# Format a message and attach files

Every message box on the served page takes Markdown, and the boxes you send to
Firstmate also take files. The box stays a plain text area: the Markdown you
type is what Quarterdeck stores and sends, so plain text still works.

The boxes are **New conversation**, a conversation's **Your message**, **Message
about this set** on a question set, each question's **Your answer or question**
field when asking Firstmate, the task **Description** and the review note. The
first five take files; task files are sent when you start a task, not when you
save a draft.

## Format text

Above each box is a toolbar named **Formatting for** the box's label. It is one
tab stop; use the arrow keys, Home and End to move along it.

| Button | Shortcut | Writes |
| --- | --- | --- |
| Bold | Ctrl or Command + B | `**bold**` |
| Italic | Ctrl or Command + I | `*italic*` |
| Bulleted list, Numbered list | none | `- item` or `1. item` on each selected line; pressing again removes it |
| Link | Ctrl or Command + K | `[words](https://…)`; a selected web address becomes the link |
| Inline code | Ctrl or Command + E | `` `code` `` |
| Code block | none | a fenced block of lines kept as typed |

Sent messages, yours and Firstmate's, show these marks as formatting. Quarterdeck
escapes everything else, so a tag or script in a message is shown as text. A link
must be a web address (`http` or `https`); any other address stays as typed.
`_italic_` and bare web addresses work too. Headings, quotes and tables do not.

## Attach files

In a box with an **Attach** button you can:

- select **Attach** and pick files,
- paste an image from the clipboard, or
- drag files onto the box.

Each file shows as a chip with its name, size and upload progress. A file that is
too large or of a type Quarterdeck does not accept shows the reason in red. Select
**Remove** on a chip to drop it. **Send** waits until every upload is finished.

You can send up to 5 files of at most 10 MB each: PNG, JPEG and WebP images, and
PDF, text, Markdown, CSV, JSON, log, ZIP, Word, Excel and PowerPoint files. Quarterdeck
decides the type from the file's contents, not its name. Pages, scripts, SVG
images and programs are refused.

In the sent message, images show in place and a link to each full image; any other
file is a named download. Quarterdeck does not edit or delete a sent file, and it
does not scan files for viruses. Attachments on Firstmate's replies are not supported.
A message needs text even when it carries files.

## What Firstmate receives

The note keeps its first line and body, which is the Markdown as you typed it.
When the message has files, the note ends with a list, one file per line:

```text
CONVERSATION Q12 3f9c… Topic: Harbor lamp colours
Which **amber** suits the pier lamps?

Attachments (1):
- <state folder>/quarterdeck/attachments/q12/0b6e…c1.png (name: "lamps.png", type: image/png, 5120 bytes)
```

The path is absolute, so Firstmate can open the file with its own tools. A reader
that only looks at the body gets the same text as before. A card ask (`ASK Q4.1 …`)
ends the same way. [`quarterdeck show`](../reference/cli-and-config.md) prints each
file as an `Attachment:` line with the same path, name and type.

Files are stored under the state folder; see the
[store layout](../reference/item-store.md#attachments).
