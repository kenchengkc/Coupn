import base64
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import deep_search as mail


class InboxTests(TestCase):
    def test_nested_html_and_image_offer(self):
        image = base64.b64encode(b"x" * (275 * 1024)).decode()
        html = (
            '<p>Save today</p><a href="https://example.org/deal">Redeem</a>'
            '<a href="https://example.org/deal">Shop</a><a href="mailto:store@example.org"></a>'
            f'<img src="data:image/png;base64,{image}">'
        )
        part = {"mimeType": "text/html", "body": {"data": base64.urlsafe_b64encode(html.encode())}}
        service = Mock()
        messages = service.users().messages()
        messages.list().execute.return_value = {"messages": [{"id": "example"}]}
        messages.get().execute.return_value = {"payload": {"parts": [{"parts": [part]}]}}
        with TemporaryDirectory() as tmp, patch.object(mail, "classify_words", return_value="SAVE20"), \
                patch.object(mail, "process_message", return_value={"Promo code": "SAVE20"}) as extract:
            self.assertEqual(mail.get_newest_emails(service, tmp), [{"Promo code": "SAVE20"}])
            self.assertEqual(extract.call_args.args[0].split(),
                             ["Save", "today", "Redeem", "Shop", "https://example.org/deal", "SAVE20"])

    def test_nested_image_attachment_without_filename(self):
        service = Mock()
        attachments = service.users().messages().attachments()
        attachments.get().execute.return_value = {"data": base64.urlsafe_b64encode(b"x" * (275 * 1024))}
        image = {"mimeType": "image/png", "body": {"attachmentId": "test-image"}}
        msg = {"id": "example", "payload": {"parts": [{"parts": [image]}]}}
        with TemporaryDirectory() as tmp, patch.object(mail, "classify_words", return_value="OFFER"):
            self.assertEqual(mail.process_attachments(service, msg, tmp), "OFFER")

    def test_small_images_skip_ocr_and_disk(self):
        with TemporaryDirectory() as tmp:
            self.assertEqual(mail.read_image(b"x" * (275 * 1024 - 1), tmp), "")
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_oauth_cache_round_trip(self):
        with TemporaryDirectory() as tmp, patch.object(mail, "TOKEN_FILE", Path(tmp) / "token.json"), \
                patch.dict("os.environ", OAUTH2_CLIENT_SECRETS_FILE="example"), \
                patch.object(mail, "InstalledAppFlow") as flow, patch.object(mail, "build"):
            creds = flow.from_client_secrets_file.return_value.run_local_server.return_value
            creds.to_json.return_value = '{"refresh_token":"test","client_id":"test","client_secret":"test","token":"test","expiry":"2099-01-01T00:00:00Z"}'
            mail.get_service()
            mail.get_service()
            flow.from_client_secrets_file.assert_called_once()
