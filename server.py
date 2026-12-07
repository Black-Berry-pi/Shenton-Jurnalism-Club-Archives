#!/usr/bin/env python3

import base64
import binascii
import errno
import json
import os
import secrets
import socket
import threading
import uuid
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlsplit


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
PDF_DIR = DATA_DIR / "newsletters"
ARCHIVE_FILE = DATA_DIR / "newsletters.json"
TOKEN_FILE = DATA_DIR / ".upload-token"
MAX_FILE_SIZE = 500 * 1024 * 1024
TERMS = ("Term 1", "Term 2", "Term 3", "Term 4", "Other")
TERM_ORDER = {term: index for index, term in enumerate(TERMS)}
LOCK = threading.Lock()


def get_lan_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route_probe:
            route_probe.connect(("192.0.2.1", 80))
            return route_probe.getsockname()[0]
    except OSError:
        return None


class InvalidUpload(ValueError):
    pass


def load_or_create_upload_token():
    DATA_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    PDF_DIR.mkdir(mode=0o700, exist_ok=True)

    if TOKEN_FILE.exists():
        token = TOKEN_FILE.read_text(encoding="utf-8").strip()
        if len(token) < 32:
            raise RuntimeError(
                f"{TOKEN_FILE} is invalid. Remove that file and restart to make a new key."
            )
        return token

    token = secrets.token_urlsafe(32)
    descriptor = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as token_file:
        token_file.write(token)
    return token


def read_archive():
    if not ARCHIVE_FILE.exists():
        return []
    records = json.loads(ARCHIVE_FILE.read_text(encoding="utf-8"))
    if not isinstance(records, list):
        raise ValueError("The local newsletter index must be a JSON list.")
    return records


def write_archive(records):
    temporary_file = DATA_DIR / f".newsletters-{uuid.uuid4()}.tmp"
    try:
        temporary_file.write_text(
            json.dumps(records, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.chmod(temporary_file, 0o600)
        os.replace(temporary_file, ARCHIVE_FILE)
    finally:
        temporary_file.unlink(missing_ok=True)


class ArchiveHandler(SimpleHTTPRequestHandler):
    upload_token = ""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/newsletters":
            self.handle_list()
        elif path.startswith("/files/"):
            self.handle_download(path)
        elif path in ("/", "/index.html", "/styles.css", "/app.js"):
            self.path = path or "/"
            super().do_GET()
        else:
            self.send_error(404, "Not found")

    def do_POST(self):
        path = urlsplit(self.path).path
        if path not in ("/api/unlock", "/api/newsletters"):
            self.send_error(404, "Not found")
            return

        if not self.is_authorized():
            self.send_json(401, {"error": "The upload key is incorrect."})
            return

        if path == "/api/unlock":
            self.send_json(200, {"authorized": True})
            return

        self.handle_upload()

    def handle_list(self):
        try:
            with LOCK:
                records = read_archive()
            records.sort(
                key=lambda record: (
                    int(record["year"]),
                    TERM_ORDER.get(record["term"], -1),
                    record["created_at"],
                ),
                reverse=True,
            )
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.send_json(500, {"error": f"Could not read the newsletter archive: {error}"})
            return

        self.send_json(200, {"newsletters": records})

    def handle_download(self, path):
        filename = path.removeprefix("/files/")
        if not filename.endswith(".pdf"):
            self.send_error(404, "Not found")
            return

        try:
            newsletter_id = str(uuid.UUID(filename[:-4]))
        except ValueError:
            self.send_error(404, "Newsletter not found")
            return

        try:
            with LOCK:
                record = next(
                    (
                        item
                        for item in read_archive()
                        if item.get("id") == newsletter_id
                    ),
                    None,
                )
            if record is None:
                self.send_error(404, "Newsletter not found")
                return
            pdf_path = PDF_DIR / f"{newsletter_id}.pdf"
            file_size = pdf_path.stat().st_size
        except (OSError, KeyError, TypeError) as error:
            self.send_json(500, {"error": f"Could not read this newsletter: {error}"})
            return

        safe_filename = quote(record["file_name"], safe="")
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        self.send_header(
            "Content-Disposition",
            f"attachment; filename=\"newsletter.pdf\"; filename*=UTF-8''{safe_filename}",
        )
        self.send_header("Content-Length", str(file_size))
        self.send_header("Cache-Control", "private, max-age=3600")
        self.end_headers()

        with pdf_path.open("rb") as pdf_file:
            while chunk := pdf_file.read(64 * 1024):
                self.wfile.write(chunk)

    def handle_upload(self):
        content_length = self.headers.get("Content-Length")
        try:
            file_size = int(content_length or "")
        except ValueError:
            self.send_json(411, {"error": "A valid Content-Length header is required."})
            return

        if file_size <= 0 or file_size > MAX_FILE_SIZE:
            self.close_connection = True
            self.send_json(413, {"error": "PDF files must be larger than 0 bytes and no larger than 500 MB."})
            return

        content_type = self.headers.get("Content-Type", "")
        if content_type.split(";", 1)[0].strip().lower() != "application/pdf":
            self.send_json(400, {"error": "Upload a PDF newsletter."})
            return

        try:
            metadata = self.parse_metadata(self.headers.get("X-Newsletter-Metadata", ""))
        except InvalidUpload as error:
            self.send_json(400, {"error": str(error)})
            return

        newsletter_id = str(uuid.uuid4())
        temporary_path = PDF_DIR / f".{newsletter_id}.upload"
        pdf_path = PDF_DIR / f"{newsletter_id}.pdf"
        record = {
            **metadata,
            "id": newsletter_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        try:
            self.stream_pdf(temporary_path, file_size)
            with LOCK:
                records = read_archive()
                os.replace(temporary_path, pdf_path)
                try:
                    write_archive([*records, record])
                except Exception:
                    pdf_path.unlink(missing_ok=True)
                    raise
        except InvalidUpload as error:
            self.send_json(400, {"error": str(error)})
            return
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.send_json(500, {"error": f"Could not save the newsletter: {error}"})
            return
        finally:
            temporary_path.unlink(missing_ok=True)

        self.send_json(201, {"newsletter": record})

    @staticmethod
    def parse_metadata(encoded_metadata):
        if not encoded_metadata or len(encoded_metadata) > 8192:
            raise InvalidUpload("Newsletter details are missing or too long.")
        try:
            metadata = json.loads(
                base64.b64decode(
                    encoded_metadata,
                    altchars=b"-_",
                    validate=True,
                ).decode("utf-8")
            )
        except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise InvalidUpload("Newsletter details are invalid.") from error

        if not isinstance(metadata, dict) or set(metadata) != {
            "year",
            "term",
            "description",
            "file_name",
        }:
            raise InvalidUpload("Newsletter details are incomplete.")

        year = metadata["year"]
        if type(year) is not int:
            raise InvalidUpload("Enter a valid newsletter year.")
        if not 1900 <= year <= 2100:
            raise InvalidUpload("The newsletter year must be between 1900 and 2100.")

        term = metadata["term"]
        description = metadata["description"]
        original_filename = metadata["file_name"]
        if term not in TERMS:
            raise InvalidUpload("Choose a valid term.")
        if not isinstance(description, str):
            raise InvalidUpload("The description is invalid.")
        if len(description) > 500:
            raise InvalidUpload("The description must be 500 characters or fewer.")
        if not isinstance(original_filename, str):
            raise InvalidUpload("Choose a PDF with a valid filename.")

        filename = original_filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
        if (
            not filename.lower().endswith(".pdf")
            or len(filename) > 255
            or any(ord(character) < 32 or ord(character) == 127 for character in filename)
        ):
            raise InvalidUpload("Choose a PDF with a valid filename.")

        title = f"{term} Newsletter" if term != "Other" else f"Newsletter {year}"
        return {
            "title": title,
            "year": year,
            "term": term,
            "description": description,
            "file_name": filename,
        }

    def stream_pdf(self, temporary_path, file_size):
        remaining = file_size
        header = bytearray()
        with temporary_path.open("xb") as output_file:
            while remaining:
                chunk = self.rfile.read(min(1024 * 1024, remaining))
                if not chunk:
                    raise InvalidUpload("The upload ended before all data was received.")
                if len(header) < 5:
                    header.extend(chunk[: 5 - len(header)])
                output_file.write(chunk)
                remaining -= len(chunk)

        if header != b"%PDF-":
            raise InvalidUpload("The selected file is not a valid PDF.")

    def is_authorized(self):
        authorization = self.headers.get("Authorization", "")
        prefix = "Bearer "
        if not authorization.startswith(prefix):
            return False
        return secrets.compare_digest(
            authorization[len(prefix) :],
            self.upload_token,
        )

    def send_json(self, status, payload):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)


def main():
    ArchiveHandler.upload_token = load_or_create_upload_token()
    try:
        server = ThreadingHTTPServer(("0.0.0.0", 8000), ArchiveHandler)
    except OSError as error:
        if error.errno != errno.EADDRINUSE:
            raise
        server = ThreadingHTTPServer(("0.0.0.0", 0), ArchiveHandler)
    server.daemon_threads = True
    port = server.server_address[1]
    print(f"Shenton College newsletter archive is running at http://127.0.0.1:{port}")
    lan_ip = get_lan_ip()
    if lan_ip:
        print(f"On this Wi-Fi/LAN, open http://{lan_ip}:{port} on another computer")
    else:
        print(f"To connect from another computer, use this computer's LAN IP with port {port}")
    print("Local upload key (keep private):")
    print(ArchiveHandler.upload_token)
    print("Press Ctrl+C to stop the server.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping the local archive.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
