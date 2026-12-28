import base64
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import requests
from bs4 import BeautifulSoup

from flask import Flask, request, jsonify
from flask_cors import CORS
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from dotenv import load_dotenv
from imageOCR import classify_words
from message_processing import process_message

app = Flask(__name__)
CORS(app, origins=["http://localhost:3000", "http://127.0.0.1:3000"])
load_dotenv()

SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']

TOKEN_FILE = Path.home() / ".config" / "coupn" / "gmail-token.json"


def get_service():
    creds = None
    if TOKEN_FILE.is_file():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            client_file = os.environ["OAUTH2_CLIENT_SECRETS_FILE"]
            flow = InstalledAppFlow.from_client_secrets_file(client_file, SCOPES)
            creds = flow.run_local_server(port=8080)
        TOKEN_FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")

    return build("gmail", "v1", credentials=creds)


def message_parts(payload):
    yield payload
    for part in payload.get("parts", []):
        yield from message_parts(part)


def message_body(payload, mime_type):
    for part in message_parts(payload):
        data = part.get("body", {}).get("data")
        if data and part.get("mimeType") == mime_type and not part.get("filename"):
            return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
    return ""


def html_text(document):
    # A call to action often says only "Shop now". Keep its destination.
    links = dict.fromkeys(a["href"].strip() for a in document.find_all("a", href=True))
    urls = [href for href in links if href.lower().startswith(("https://", "http://"))]
    return "\n".join([document.get_text(" ", strip=True), *urls])


def read_image(data, store_dir):
    # Process one image at a time without persisting any user-supplied filename.
    if len(data) < 275 * 1024:
        return ""
    path = Path(store_dir) / "image.jpg"
    path.write_bytes(data)
    return classify_words(str(path))


def process_attachments(service, msg, store_dir):
    texts = []
    for part in message_parts(msg["payload"]):
        if not part.get("mimeType", "").startswith("image/"):
            continue
        body = part.get("body", {})
        if not body.get("data"):
            if not body.get("attachmentId"):
                continue
            body = service.users().messages().attachments().get(
                userId="me", messageId=msg["id"], id=body["attachmentId"]
            ).execute()
        data = base64.urlsafe_b64decode(body["data"])
        texts.append(read_image(data, store_dir))
    return "\n".join(filter(None, texts))


def process_inline_images(document, store_dir):
    texts = []
    for img in document.find_all("img"):
        src = img.get("src") or ""
        try:
            if src.startswith("data:"):
                data = base64.b64decode(src.split(",", 1)[1])
            elif src.startswith(("https://", "http://")):
                response = requests.get(src, timeout=10)
                response.raise_for_status()
                data = response.content
            else:
                continue
            texts.append(read_image(data, store_dir))
        except Exception as exc:
            print(f"Skipped inline image ({type(exc).__name__})")
    return "\n".join(filter(None, texts))


def get_newest_emails(service, store_dir):
    results = service.users().messages().list(userId='me', maxResults=3, q='category:promotions').execute()
    messages = results.get('messages', [])

    if not messages:
        print("No messages found.")
        return []

    processed_promotions = []
    for message in messages:
        msg = service.users().messages().get(userId='me', id=message['id'], format='full').execute()
        payload = msg["payload"]
        msg_str = message_body(payload, "text/plain")

        # Process attachments and capture OCR results
        attachments_text = process_attachments(service, msg, store_dir)

        # Process inline HTML images and capture OCR results
        html_content = message_body(payload, "text/html")
        inline_images_text = ""
        if html_content:
            document = BeautifulSoup(html_content, "html.parser")
            if not msg_str.strip():
                msg_str = html_text(document)
            inline_images_text = process_inline_images(document, store_dir)

        # Combine the original message text with classified image text
        combined_text = msg_str + "\n" + attachments_text + "\n" + inline_images_text

        # Process the combined message text with the AI message processor
        processed_promotion = process_message(combined_text)
        if processed_promotion:
            processed_promotions.extend(processed_promotion if isinstance(processed_promotion, list) else [processed_promotion])

    return processed_promotions


@app.route('/fetch-emails', methods=['GET'])
def fetch_emails():
    try:
        service = get_service()
        with TemporaryDirectory() as store_dir:
            promotions = get_newest_emails(service, store_dir)
        return jsonify(promotions)
    except Exception as e:
        print(f"Failed to fetch promotions ({type(e).__name__})")
        return jsonify({"error": "Failed to fetch promotions"}), 500


@app.route('/gmail-webhook', methods=['POST'])
def gmail_webhook():
    envelope = request.get_json()
    if not envelope:
        return 'Bad Request: No JSON payload received', 400
    if 'message' not in envelope:
        return 'Bad Request: No message field in JSON payload', 400
    message = envelope['message']
    if 'data' not in message:
        return 'Bad Request: No data field in message', 400

    fetch_emails()

    return 'OK', 200


if __name__ == '__main__':
    print("Starting Flask server...")
    app.run(port=5000, host='127.0.0.1')
