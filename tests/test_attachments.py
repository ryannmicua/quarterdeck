from __future__ import annotations

import base64
import json
import re
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_quarterdeck as base  # noqa: E402

quarterdeck = base.quarterdeck

PDF = b"%PDF" + b"-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


class AttachmentCase(base.ImageCase):
    """Files the owner attaches to a message: stored under the state folder, served only through the item that lists them."""

    start = base.ServeTests.start
    fetch = base.ServeTests.fetch
    post = base.ConversationTests.post
    inbox = base.ConversationTests.inbox
    begin = base.TalkToFirstmateTests.begin

    def upload(self, port, name="shot.png", data=None, *, origin=True, path="/qd/attachments"):
        data = base.tiny_png((10, 120, 200)) if data is None else data
        base_url = f"http://127.0.0.1:{port}"
        headers = {"Content-Type": "application/octet-stream", "X-Attachment-Name": urllib.parse.quote(name)}
        if origin:
            headers["Origin"] = base_url
        request = urllib.request.Request(base_url + path, method="POST", data=data, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode()

    def get(self, port, path):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as response:
                return response.status, response.read(), dict(response.headers)
        except urllib.error.HTTPError as error:
            return error.code, error.read(), dict(error.headers)

    def attachments_dir(self) -> Path:
        return quarterdeck.store_path().with_name("attachments")

    def notes(self, home: Path) -> str:
        path = home / "notes"
        return path.read_text() if path.exists() else ""

    def assert_firstmate_received_files(self, home, item_id, entries):
        note = self.notes(home)
        stored = self.attachments_dir().resolve() / item_id.lower()
        for entry in entries:
            path = stored / entry["file"]
            self.assertTrue(path.is_file())
            self.assertIn(str(path), note)
            self.assertNotIn(str(self.attachments_dir() / "staged" / entry["file"]), note)

    def setUp(self) -> None:
        super().setUp()
        self.home = self.inbox()
        self.port = self.start("/qd", ask_home=self.home)
        self.first, _ = self.begin(self.port, "Harbor lamp colours", "Which amber suits the pier lamps?")  # Q1

    def send_with(self, files, text="See the **attached** file."):
        body = {"part": "Q1", "id": uuid.uuid4().hex, "text": text, "home": self.first["home"], "attachments": files}
        return body, self.post(self.port, "/qd/asks", body)


class UploadTests(AttachmentCase):
    def test_an_image_is_kept_under_a_generated_name_and_the_clients_path_is_dropped(self) -> None:
        status, entry = self.upload(self.port, "..\\..\\etc/passwd.png")
        self.assertEqual(status, 200)
        self.assertEqual((entry["name"], entry["type"]), ("passwd.png", "image/png"))
        self.assertRegex(entry["id"], r"^[0-9a-f]{32}$")
        staged = sorted(path.name for path in (self.attachments_dir() / "staged").iterdir())
        self.assertEqual(staged, sorted([entry["id"] + ".json", entry["id"] + ".png"]))
        self.assertEqual(oct((self.attachments_dir() / "staged" / (entry["id"] + ".png")).stat().st_mode & 0o777), "0o600")

    def test_the_type_comes_from_the_content_not_the_name(self) -> None:
        self.assertEqual(self.upload(self.port, "notes.png", b"just text")[0], 400)  # a name that claims an image
        status, entry = self.upload(self.port, "photo.txt", base.tiny_png((1, 2, 3)))  # an image named as text
        self.assertEqual((status, entry["type"]), (200, "image/png"))
        self.assertEqual(self.upload(self.port, "paper.pdf", PDF)[1]["type"], "application/pdf")
        self.assertEqual(self.upload(self.port, "paper.pdf", b"not a pdf")[0], 400)
        self.assertEqual(self.upload(self.port, "list.csv", b"a,b\n1,2\n")[1]["type"], "text/csv")
        self.assertEqual(self.upload(self.port, "list.csv", b"a,b\n\0\xff")[0], 400)

    def test_scripts_pages_vector_images_and_programs_are_refused(self) -> None:
        for name, data in (("page.html", b"<script>alert(1)</script>"), ("logo.svg", b"<svg onload='x'/>"),
                           ("run.sh", b"#!/bin/sh\nrm -rf x\n"), ("tool.exe", b"MZ\x90\x00"), ("noext", b"text"),
                           ("archive.zip", b"plain text pretending to be a zip")):
            status, message = self.upload(self.port, name, data)
            self.assertEqual(status, 400, name)
            self.assertIn("not accepted", message)
        self.assertFalse((self.attachments_dir() / "staged").exists())

    def test_empty_and_oversize_files_are_refused(self) -> None:
        self.assertEqual(self.upload(self.port, "empty.txt", b"")[0], 400)
        with patch.object(quarterdeck, "ATTACHMENT_BYTES_LIMIT", 100):
            status, message = self.upload(self.port, "big.txt", b"x" * 101)
        self.assertEqual(status, 400)
        self.assertIn("larger than", message)
        self.assertFalse((self.attachments_dir() / "staged").exists())

    def test_files_waiting_for_a_message_are_capped_and_old_ones_are_cleared(self) -> None:
        with patch.object(quarterdeck, "ATTACHMENT_STAGED_LIMIT", 2):
            first = self.upload(self.port, "a.txt", b"a")[1]
            self.assertEqual(self.upload(self.port, "b.txt", b"b")[0], 200)
            self.assertEqual(self.upload(self.port, "c.txt", b"c")[0], 400)
            with patch.object(quarterdeck, "ATTACHMENT_STAGED_SECONDS", -1):
                self.assertEqual(self.upload(self.port, "d.txt", b"d")[0], 200)
        self.assertFalse((self.attachments_dir() / "staged" / (first["id"] + ".txt")).exists())

    def test_an_upload_needs_the_pages_own_origin_and_a_configured_home(self) -> None:
        self.assertEqual(self.upload(self.port, origin=False)[0], 403)
        elsewhere = self.start("/qd")  # no firstmate_home
        self.assertEqual(self.upload(elsewhere)[0], 403)
        self.assertEqual(self.upload(self.port, path="/qd/attachments/x")[0], 405)

    def test_the_names_the_owner_sees_are_plain_text(self) -> None:
        self.assertEqual(quarterdeck.attachment_name("C:\\Users\\me\\a\x00b\u202e.txt"), "ab.txt")
        self.assertEqual(quarterdeck.attachment_name(""), "file")
        self.assertEqual(len(quarterdeck.attachment_name("x" * 500 + ".txt")), quarterdeck.ATTACHMENT_NAME_LIMIT)


class SendTests(AttachmentCase):
    def assert_claim_restored_after_store_failure(self, entry, item_id):
        staging = self.attachments_dir() / "staged"
        claimed = self.attachments_dir() / item_id.lower() / f"{entry['id']}.txt"
        self.assertFalse(claimed.exists())
        self.assertTrue((staging / f"{entry['id']}.txt").is_file())
        self.assertTrue((staging / f"{entry['id']}.json").is_file())

    def test_a_store_failure_restores_files_for_an_ask_and_new_conversation(self) -> None:
        ask_file = self.upload(self.port, "ask.txt", b"ask")[1]
        with patch.object(quarterdeck, "write_store", side_effect=OSError("disk full")):
            status, _ = self.send_with([ask_file["id"]])[1]
        self.assertEqual(status, 500)
        self.assert_claim_restored_after_store_failure(ask_file, "q1")

        start_file = self.upload(self.port, "start.txt", b"start")[1]
        body = {"id": uuid.uuid4().hex, "title": "New topic", "text": "Starting.", "home": self.first["home"],
                "attachments": [start_file["id"]]}
        with patch.object(quarterdeck, "write_store", side_effect=OSError("disk full")):
            status, _ = self.post(self.port, "/qd/conversations", body)
        self.assertEqual(status, 500)
        self.assert_claim_restored_after_store_failure(start_file, "q2")

    def test_a_failed_multi_file_claim_leaves_every_file_staged(self) -> None:
        one = self.upload(self.port, "one.txt", b"one")[1]
        two = self.upload(self.port, "two.txt", b"two")[1]
        replace = quarterdeck.os.replace
        calls = 0

        def fail_second(source, target):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("simulated move failure")
            return replace(source, target)

        with patch.object(quarterdeck.os, "replace", side_effect=fail_second):
            status, result = self.send_with([one["id"], two["id"]])[1]
        self.assertEqual((status, result["saved"]), (409, False))
        staged = self.attachments_dir() / "staged"
        for entry in (one, two):
            self.assertTrue((staged / f"{entry['id']}.txt").is_file())
            self.assertTrue((staged / f"{entry['id']}.json").is_file())
        self.assertEqual(list((self.attachments_dir() / "q1").iterdir()), [])

    def test_a_sent_message_keeps_its_files_and_tells_firstmate_where_they_are(self) -> None:
        image = self.upload(self.port, "shot.png")[1]
        paper = self.upload(self.port, "plan.pdf", PDF)[1]
        body, (status, result) = self.send_with([image["id"], paper["id"]])
        self.assertEqual((status, result["message"]), (200, "Message sent."))
        message = self.store()["items"][0]["conversation"]["item"][-1]
        self.assertEqual([entry["name"] for entry in message["attachments"]], ["shot.png", "plan.pdf"])
        folder = self.attachments_dir().resolve() / "q1"
        self.assertEqual(sorted(path.name for path in folder.iterdir()),
                         sorted(entry["file"] for entry in message["attachments"]))
        self.assertEqual(list((self.attachments_dir() / "staged").iterdir()), [])
        note = self.notes(self.home)
        self.assertIn("See the **attached** file.", note)
        self.assert_firstmate_received_files(self.home, "Q1", message["attachments"])
        shown = self.run_cli("show", "Q1")[1]
        self.assertIn(f'  Attachment: {folder / message["attachments"][0]["file"]} (name: "shot.png", type: image/png', shown)
        quarterdeck.check_store(self.store())

    def test_a_message_without_files_sends_the_same_note_as_before(self) -> None:
        self.post(self.port, "/qd/asks", {"part": "Q1", "id": uuid.uuid4().hex, "text": "Plain.", "home": self.first["home"]})
        message = self.store()["items"][0]["conversation"]["item"][-1]
        self.assertNotIn("attachments", message)
        self.assertIn("Plain.", self.notes(self.home))

    def test_a_new_conversation_takes_files_and_a_retry_does_not_claim_them_again(self) -> None:
        file = self.upload(self.port, "list.csv", b"a,b\n1,2\n")[1]
        body = {"id": uuid.uuid4().hex, "title": "Budget", "text": "Numbers attached.", "home": self.first["home"],
                "attachments": [file["id"]]}
        self.assertEqual(self.post(self.port, "/qd/conversations", body)[0], 200)
        self.assertEqual(self.post(self.port, "/qd/conversations", body)[0], 200)  # a repeat of the same request
        second = self.store()["items"][1]
        self.assertEqual((second["id"], len(self.store()["items"])), ("Q2", 2))
        self.assertEqual(second["conversation"]["item"][0]["attachments"][0]["name"], "list.csv")
        self.assertTrue((self.attachments_dir() / "q2" / second["conversation"]["item"][0]["attachments"][0]["file"]).is_file())
        self.assert_firstmate_received_files(self.home, "Q2", second["conversation"]["item"][0]["attachments"])
        self.assertEqual(self.post(self.port, "/qd/conversations", {**body, "attachments": []})[0], 400)

    def test_files_that_were_never_uploaded_or_are_used_twice_are_refused(self) -> None:
        file = self.upload(self.port, "a.txt", b"a")[1]
        _, (status, result) = self.send_with([uuid.uuid4().hex])
        self.assertEqual((status, result["saved"]), (409, False))
        self.assertIn("no longer available", result["message"])
        self.assertEqual(self.send_with([file["id"]])[1][0], 200)
        self.assertEqual(self.send_with([file["id"]])[1][0], 409)  # already claimed by the first message
        self.assertEqual(self.send_with([file["id"], file["id"]])[1][0], 400)
        self.assertEqual(self.send_with(["../../items"])[1][0], 400)
        self.assertEqual(self.send_with([])[1][0], 400)
        files = [self.upload(self.port, f"{n}.txt", b"x")[1]["id"] for n in range(quarterdeck.ATTACHMENT_COUNT_LIMIT + 1)]
        self.assertEqual(self.send_with(files)[1][0], 400)

    def test_a_repeat_with_other_files_is_a_conflict_not_a_second_message(self) -> None:
        one, two = (self.upload(self.port, f"{n}.txt", b"x")[1]["id"] for n in "ab")
        body, (status, _) = self.send_with([one])
        self.assertEqual(status, 200)
        self.assertEqual(self.post(self.port, "/qd/asks", {**body, "attachments": [two]})[0], 409)
        self.assertEqual(self.post(self.port, "/qd/asks", body)[0], 200)
        self.assertEqual(len(self.store()["items"][0]["conversation"]["item"]), 2)

    def test_a_card_ask_carries_files_in_its_note(self) -> None:
        self.add("questions", "Two decisions", "Both are open.", "--body-file", "-", stdin=json.dumps(base.QUESTIONS))
        file = self.upload(self.port, "mock.png")[1]
        page = self.fetch(self.port, "/qd/q2.html")[1]
        home = re.search(r'class="ask-button" data-home="([^"]+)"', page)[1]
        status, _ = self.post(self.port, "/qd/asks", {"part": "Q2.1", "id": uuid.uuid4().hex, "text": "Like this?",
                                                       "home": home, "attachments": [file["id"]]})
        self.assertEqual(status, 200)
        message = next(message for thread in self.store()["items"][1]["conversation"].values()
                       for message in thread if message["text"] == "Like this?")
        self.assert_firstmate_received_files(self.home, "Q2", message["attachments"])


class ServeTests(AttachmentCase):
    def send(self):
        image = self.upload(self.port, "shot.png")[1]
        paper = self.upload(self.port, 'plan "final".pdf', PDF)[1]
        waiting = self.upload(self.port, "later.txt", b"not sent")[1]
        self.send_with([image["id"], paper["id"]])
        return self.store()["items"][0]["conversation"]["item"][-1]["attachments"], waiting

    def test_the_page_shows_images_in_place_and_other_files_as_named_downloads(self) -> None:
        (image, paper), _ = self.send()
        page = self.fetch(self.port, "/qd/q1.html")[1]
        self.assertIn(f'<img src="attachments/q1/{image["file"]}" alt="shot.png"', page)
        self.assertIn(f'<a href="attachments/q1/{paper["file"]}" download="plan &quot;final&quot;.pdf">plan &quot;final&quot;.pdf</a>', page)

    def test_an_image_is_served_in_place_and_any_other_file_only_as_a_sandboxed_download(self) -> None:
        (image, paper), _ = self.send()
        status, body, headers = self.get(self.port, f"/qd/attachments/q1/{image['file']}")
        self.assertEqual((status, headers["Content-Type"], body[:4]), (200, "image/png", b"\x89PNG"))
        self.assertNotIn("Content-Disposition", headers)
        status, body, headers = self.get(self.port, f"/qd/attachments/q1/{paper['file']}")
        self.assertEqual((status, body), (200, PDF))
        self.assertEqual(headers["Content-Type"], "application/pdf")
        self.assertEqual(headers["Content-Disposition"], "attachment; filename*=UTF" + "-8''plan%20%22final%22.pdf")
        self.assertEqual(headers["Content-Security-Policy"], "default-src 'none'; sandbox")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")

    def test_only_a_file_the_item_lists_is_served(self) -> None:
        (image, _), waiting = self.send()
        self.begin(self.port, "Other", "Another conversation.")  # Q2
        for path in (f"/qd/attachments/q2/{image['file']}",  # another item's file
                     f"/qd/attachments/q1/{waiting['id']}.txt",  # staged, never sent
                     f"/qd/attachments/staged/{waiting['id']}.txt", f"/qd/attachments/q1/{waiting['id']}.json",
                     "/qd/attachments/q1/..%2Fitems.json", "/qd/attachments/q1/", "/qd/attachments/q9/" + image["file"],
                     f"/qd/attachments/Q1/{image['file']}", f"/qd/attachments/q1/{image['file'][:-4]}.exe"):
            self.assertEqual(self.get(self.port, path)[0], 404, path)

    def test_a_saved_file_that_vanished_is_not_found(self) -> None:
        (image, _), _ = self.send()
        (self.attachments_dir() / "q1" / image["file"]).unlink()
        self.assertEqual(self.get(self.port, f"/qd/attachments/q1/{image['file']}")[0], 404)

    def test_removing_the_item_deletes_its_files(self) -> None:
        (image, _), _ = self.send()
        self.assertEqual(self.run_cli("remove", "Q1")[0], 0)
        self.assertFalse((self.attachments_dir() / "q1" / image["file"]).exists())


class StoreTests(AttachmentCase):
    def test_a_damaged_attachment_record_is_refused(self) -> None:
        file = self.upload(self.port, "a.txt", b"a")[1]
        self.send_with([file["id"]])
        for change in (lambda a: a.update(file="../a.txt"), lambda a: a.update(type="text/html"),
                       lambda a: a.update(size=-1), lambda a: a.update(extra=1), lambda a: a.update(name="a/b.txt")):
            data = self.store()
            change(data["items"][0]["conversation"]["item"][-1]["attachments"][0])
            with self.assertRaises(ValueError):
                quarterdeck.check_store(data)


class BrowserTests(AttachmentCase):
    def test_task_start_sends_description_attachments_and_clears_the_chip(self) -> None:
        if not shutil.which("google-chrome"):
            self.skipTest("google-chrome is required for the attachment browser test")
        steps = r"""
const until = async (test, message) => {
  for (let i = 0; i < 240 && !test(); i++) await new Promise(resolve => setTimeout(resolve, 25));
  check(test(), message);
};
document.getElementById('task-open').click();
const form = document.getElementById('task-form');
const title = document.getElementById('task-title');
const description = document.getElementById('task-description');
title.value = 'Chart the inlet';
title.dispatchEvent(new Event('input', {bubbles: true}));
description.value = '**Sound the channel**';
description.dispatchEvent(new Event('input', {bubbles: true}));
const attach = description.previousElementSibling.querySelector('[aria-label="Attach files"]');
check(attach, 'Task description has no attachment control');
const transfer = new DataTransfer();
transfer.items.add(new File(['depths'], 'depths.txt', {type: 'text/plain'}));
const input = description.parentElement.querySelector('input[type=file]');
Object.defineProperty(input, 'files', {value: transfer.files});
input.dispatchEvent(new Event('change', {bubbles: true}));
await until(() => description.richIds().length === 1, 'The task attachment did not upload');
check(form.querySelector('[data-action="draft"]').disabled, 'A task with attachments could be saved as a draft');
form.querySelector('[data-action="start"]').click();
await until(() => document.querySelector('[data-id="Q2"][data-task]'), 'The started task was not listed');
await until(() => description.richIds().length === 0, 'The sent task attachment chip was not cleared');
""";
        page = base.WorkersTests.instrumented_page(quarterdeck.list_page, steps)
        with patch.object(quarterdeck, "list_page", page):
            outcome, stderr = base.WorkersTests.browser_page(self, self.port, "/qd/", budget=15000,
                                                               window_size="390,844")
        self.assertEqual(outcome, "PASS", stderr)
        task = self.store()["items"][1]
        first = task["conversation"]["item"][0]
        self.assertEqual(first["text"], quarterdeck.TASK_STARTED)
        self.assertEqual(first["attachments"][0]["name"], "depths.txt")
        self.assert_firstmate_received_files(self.home, "Q2", first["attachments"])

    def test_queue_failure_keeps_text_and_attachment_for_retry(self) -> None:
        if not shutil.which("google-chrome"):
            self.skipTest("google-chrome is required for the attachment browser test")
        self.add("questions", "Two decisions", "Both are open.", "--body-file", "-", stdin=json.dumps(base.QUESTIONS))
        steps = r"""
const until = async (test, message) => {
  for (let i = 0; i < 240 && !test(); i++) await new Promise(resolve => setTimeout(resolve, 25));
  check(test(), message);
};
document.getElementById('open-item-ask').click();
const field = document.getElementById('ask-Q2');
field.value = 'Review these soundings';
field.dispatchEvent(new Event('input', {bubbles: true}));
const transfer = new DataTransfer();
transfer.items.add(new File(['depths'], 'soundings.txt', {type: 'text/plain'}));
const input = field.parentElement.querySelector('input[type=file]');
Object.defineProperty(input, 'files', {value: transfer.files});
input.dispatchEvent(new Event('change', {bubbles: true}));
await until(() => field.richIds().length === 1, 'The queued attachment did not upload');
document.getElementById('queue-add').click();
const originalFetch = window.fetch.bind(window);
let reject = true;
window.fetch = (path, init) => {
  if (path === 'asks' && reject) {
    reject = false;
    return Promise.resolve({status: 409, json: async () => ({message: 'Try again', saved: false})});
  }
  return originalFetch(path, init);
};
document.getElementById('send-queue').click();
await until(() => document.querySelector('.sendbar output')?.textContent.includes('Try again'), 'The failed queue send was not reported');
check(field.value === 'Review these soundings' && field.richIds().length === 1,
      'A failed queue send discarded its text or attachment');
document.getElementById('send-queue').click();
await until(() => field.value === '' && field.richIds().length === 0, 'The successful retry did not clear the queue draft');
""";
        page = base.WorkersTests.instrumented_page(quarterdeck.item_page, steps)
        with patch.object(quarterdeck, "item_page", page):
            outcome, stderr = base.WorkersTests.browser_page(self, self.port, "/qd/q2.html", budget=15000,
                                                               window_size="390,844")
        self.assertEqual(outcome, "PASS", stderr)
        message = next(message for thread in self.store()["items"][1]["conversation"].values()
                       for message in thread if message["text"] == "Review these soundings")
        self.assert_firstmate_received_files(self.home, "Q2", message["attachments"])

    def test_a_card_ask_sends_its_attached_file(self) -> None:
        if not shutil.which("google-chrome"):
            self.skipTest("google-chrome is required for the attachment browser test")
        self.add("questions", "Two decisions", "Both are open.", "--body-file", "-", stdin=json.dumps(base.QUESTIONS))
        steps = r"""
const until = async (test, message) => {
  for (let i = 0; i < 200 && !test(); i++) await new Promise(resolve => setTimeout(resolve, 25));
  check(test(), message);
};
const field = document.getElementById('answer-Q2.1');
check(field && field.previousElementSibling.getAttribute('role') === 'toolbar', 'The question field has no formatting toolbar');
const card = document.getElementById('Q2.1');
const attach = field.previousElementSibling.querySelector('[aria-label="Attach files"]');
check(attach, 'The question ask has no attachment control');
const bytes = Uint8Array.from([97, 116, 116, 97, 99, 104, 101, 100]);
const transfer = new DataTransfer();
transfer.items.add(new File([bytes], 'decision.txt', {type: 'text/plain'}));
const input = field.parentElement.querySelector('input[type=file]');
Object.defineProperty(input, 'files', {value: transfer.files});
input.dispatchEvent(new Event('change', {bubbles: true}));
await until(() => field.richIds().length === 1, 'The attachment did not finish uploading');
field.value = '**See this**';
field.dispatchEvent(new Event('input', {bubbles: true}));
card.querySelector('.ask-button').click();
await until(() => card.querySelector('.thread-messages .attachments a'), 'The sent ask did not show its attachment');
await until(() => field.richIds().length === 0, 'The sent attachment chip was not cleared');
"""
        page = base.WorkersTests.instrumented_page(quarterdeck.item_page, steps)
        with patch.object(quarterdeck, "item_page", page):
            outcome, stderr = base.WorkersTests.browser_page(self, self.port, "/qd/q2.html", budget=15000,
                                                               window_size="390,844")
        self.assertEqual(outcome, "PASS", stderr)
        message = next(message for thread in self.store()["items"][1]["conversation"].values()
                       for message in thread if message["text"] == "**See this**")
        self.assertEqual(message["text"], "**See this**")
        self.assertEqual(message["attachments"][0]["name"], "decision.txt")

    def test_a_pasted_image_is_uploaded_shown_and_sent_with_formatted_text(self) -> None:
        if not shutil.which("google-chrome"):
            self.skipTest("google-chrome is required for the attachment browser test")
        png = base64.b64encode(base.tiny_png((10, 120, 200))).decode()
        steps = r"""
const until = async (test, message) => {
  for (let i = 0; i < 200 && !test(); i++) await new Promise(resolve => setTimeout(resolve, 25));
  check(test(), message);
};
const field = document.getElementById('message-Q1');
const send = document.getElementById('send-message');
const bar = field.previousElementSibling;
check(bar.getAttribute('role') === 'toolbar' && bar.getAttribute('aria-label') === 'Formatting for Your message', 'The box has no labelled toolbar');
const tools = [...bar.querySelectorAll('button')];
check(tools.map(b => b.getAttribute('aria-label')).join() === 'Bold,Italic,Bulleted list,Numbered list,Link,Inline code,Code block,Attach files',
      'The toolbar buttons are not named: ' + tools.map(b => b.getAttribute('aria-label')));
check(tools.filter(b => b.tabIndex === 0).length === 1, 'The toolbar is not one tab stop');
tools[0].focus();
tools[0].dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowRight', bubbles: true}));
check(document.activeElement === tools[1] && tools[1].tabIndex === 0 && tools[0].tabIndex === -1, 'Arrow keys did not move through the toolbar');
check(send.disabled, 'Send was enabled with nothing to send');
field.focus();
field.value = 'Looks great';
field.setSelectionRange(0, field.value.length);
field.dispatchEvent(new KeyboardEvent('keydown', {key: 'b', ctrlKey: true, bubbles: true, cancelable: true}));
check(field.value === '**Looks great**', 'Ctrl+B did not bold the selection: ' + field.value);
field.setSelectionRange(field.value.length, field.value.length);
tools[2].click();
check(field.value === '- **Looks great**', 'The list button did not make the line a list item: ' + JSON.stringify(field.value));
field.value = '**Looks great**\n\n- one `tide` table';
field.dispatchEvent(new Event('input', {bubbles: true}));
check(!send.disabled, 'Send stayed disabled with text');
const bytes = Uint8Array.from(atob('__PNG__'), c => c.charCodeAt(0));
const data = new DataTransfer();
data.items.add(new File([bytes], 'pasted.png', {type: 'image/png'}));
const paste = new ClipboardEvent('paste', {clipboardData: data, bubbles: true, cancelable: true});
field.dispatchEvent(paste);
check(paste.defaultPrevented, 'The pasted image was also pasted as text');
await until(() => field.richIds().length === 1, 'The pasted image was not uploaded');
const chip = document.querySelector('.chips .chip');
check(chip && chip.querySelector('img') && chip.textContent.includes('pasted.png') && chip.querySelector('.chip-status').textContent === 'Ready'
      && chip.querySelector('button').getAttribute('aria-label') === 'Remove pasted.png', 'The chip did not show the file ready: ' + (chip && chip.textContent));
const mixed = new DataTransfer();
mixed.items.add(new File([bytes], 'mixed.png', {type: 'image/png'}));
mixed.items.add('keep this text', 'text/plain');
const drag = new DragEvent('dragover', {dataTransfer: mixed, bubbles: true, cancelable: true});
field.dispatchEvent(drag);
const drop = new DragEvent('drop', {dataTransfer: mixed, bubbles: true, cancelable: true});
field.dispatchEvent(drop);
check(!drag.defaultPrevented && !drop.defaultPrevented && field.richIds().length === 1,
      'A mixed file and text drop was consumed instead of left to textarea text insertion');
send.click();
await until(() => document.querySelector('.thread-messages img[src^="attachments/q1/"]'), 'The sent message did not show the image');
const shown = document.querySelector('.msg.you:last-child');
check(shown.querySelector('.record strong')?.textContent === 'Looks great' && shown.querySelector('li code')?.textContent === 'tide', 'The message did not render its Markdown');
check(field.value === '' && !document.querySelector('.chips .chip'), 'The box and chips were not cleared after sending');
"""
        steps = steps.replace("__PNG__", png)
        page = base.WorkersTests.instrumented_page(quarterdeck.item_page, steps)
        with patch.object(quarterdeck, "item_page", page):
            outcome, stderr = base.WorkersTests.browser_page(self, self.port, "/qd/q1.html", budget=15000, window_size="390,844")
        self.assertEqual(outcome, "PASS", stderr)
        message = self.store()["items"][0]["conversation"]["item"][-1]
        self.assertEqual(message["text"], "**Looks great**\n\n- one `tide` table")
        self.assertEqual([entry["name"] for entry in message["attachments"]], ["pasted.png"])
        folder = self.attachments_dir().resolve() / "q1"
        self.assertEqual((folder / message["attachments"][0]["file"]).read_bytes(), base.tiny_png((10, 120, 200)))
        self.assert_firstmate_received_files(self.home, "Q1", message["attachments"])
