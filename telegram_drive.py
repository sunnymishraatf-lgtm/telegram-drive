import getpass
import json
import mimetypes
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

BASE = Path(__file__).resolve().parent
CONFIG = BASE / "config.json"
UPLOAD = BASE / "Upload"
UPLOADED = BASE / "Uploaded"
FAILED = BASE / "Failed"
LOG = BASE / "telegram-drive.log"
MAX_BYTES = 50 * 1024 * 1024
SKIP_SUFFIXES = {".tmp", ".part", ".crdownload", ".download"}


def log(message):
    line = time.strftime("%Y-%m-%d %H:%M:%S") + " " + message
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def api(token, method, fields=None, file_path=None, timeout=120):
    url = "https://api.telegram.org/bot" + token + "/" + method
    fields = fields or {}
    if file_path is None:
        data = json.dumps(fields).encode("utf-8")
        request = urllib.request.Request(
            url, data=data, headers={"Content-Type": "application/json"}
        )
    else:
        boundary = "----TelegramDrive" + uuid.uuid4().hex
        body = bytearray()
        for name, value in fields.items():
            body += ("--" + boundary + "\r\n").encode()
            body += (
                'Content-Disposition: form-data; name="' + name + '"\r\n\r\n'
            ).encode()
            body += str(value).encode("utf-8") + b"\r\n"
        mime = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        safe_name = file_path.name.replace('"', "'")
        body += ("--" + boundary + "\r\n").encode()
        body += (
            'Content-Disposition: form-data; name="document"; filename="'
            + safe_name
            + '"\r\n'
        ).encode("utf-8")
        body += ("Content-Type: " + mime + "\r\n\r\n").encode()
        body += file_path.read_bytes()
        body += b"\r\n--" + boundary.encode() + b"--\r\n"
        request = urllib.request.Request(
            url,
            data=bytes(body),
            headers={"Content-Type": "multipart/form-data; boundary=" + boundary},
        )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")
        raise RuntimeError("Telegram error " + str(error.code) + ": " + detail) from error
    if not result.get("ok"):
        raise RuntimeError("Telegram error: " + json.dumps(result))
    return result["result"]


def ensure_folders():
    for folder in (UPLOAD, UPLOADED, FAILED):
        folder.mkdir(exist_ok=True)


def load_config():
    if not CONFIG.exists():
        raise SystemExit("Run setup.bat first.")
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    if not config.get("bot_token") or not config.get("chat_id"):
        raise SystemExit("Config is incomplete. Run setup.bat again.")
    return config


def move_unique(source, folder):
    target = folder / source.name
    if target.exists():
        stamp = time.strftime("%Y%m%d-%H%M%S")
        target = folder / (source.stem + "-" + stamp + source.suffix)
    shutil.move(str(source), str(target))
    return target


def upload_file(config, path):
    if path.stat().st_size > MAX_BYTES:
        move_unique(path, FAILED)
        log("File larger than 50 MB moved to Failed: " + path.name)
        return False
    api(
        config["bot_token"],
        "sendDocument",
        {"chat_id": config["chat_id"], "caption": path.name},
        file_path=path,
    )
    move_unique(path, UPLOADED)
    log("Uploaded: " + path.name)
    return True


def setup():
    ensure_folders()
    print("Telegram Drive setup")
    print("1. Open @BotFather on Telegram and create a bot with /newbot.")
    print("2. Paste the bot token here. Never share the token in chat.")
    me = None
    token = ""
    while me is None:
        token = getpass.getpass("Bot token: ").strip().strip('"').strip("'")
        if not token:
            print("Token is empty. Paste the full token.")
            continue
        if ":" not in token or not token.split(":", 1)[0].isdigit():
            print("This does not look like a token. Paste the full token from BotFather.")
            continue
        try:
            me = api(token, "getMe", timeout=30)
        except RuntimeError:
            print("Token is wrong or incomplete. Copy the full token from BotFather and paste it again.")
    username = me.get("username", "")
    print("Bot found: @" + username)
    print("3. Create a private channel on Telegram.")
    print("4. Add @" + username + " as an Administrator of the channel.")
    print("5. Send one message in the channel, for example: test")
    print("Waiting for a channel message. Press Ctrl+C to stop.")
    offset = None
    chat_id = None
    title = ""
    while chat_id is None:
        fields = {"timeout": 25, "allowed_updates": ["channel_post"]}
        if offset is not None:
            fields["offset"] = offset
        updates = api(token, "getUpdates", fields, timeout=35)
        for update in updates:
            offset = update["update_id"] + 1
            post = update.get("channel_post")
            if post:
                chat = post["chat"]
                chat_id = chat["id"]
                title = chat.get("title", "")
                break
    config = {"bot_token": token, "chat_id": chat_id, "channel_title": title}
    CONFIG.write_text(json.dumps(config, indent=2), encoding="utf-8")
    test = UPLOAD / "telegram-drive-test.txt"
    test.write_text(
        "Telegram Drive test file\nThis file came from the Upload folder to your private channel.\n",
        encoding="utf-8",
    )
    upload_file(config, test)
    print("Setup complete. The test file has been sent to the channel.")
    print("Now run start.bat. Files placed in the Upload folder will go to the channel.")


def watch():
    ensure_folders()
    config = load_config()
    log("Telegram Drive is running. Put files in the Upload folder. Press Ctrl+C to stop.")
    seen = {}
    while True:
        try:
            files = [
                p
                for p in UPLOAD.iterdir()
                if p.is_file() and p.suffix.lower() not in SKIP_SUFFIXES
            ]
        except FileNotFoundError:
            ensure_folders()
            files = []
        current = set()
        for path in files:
            current.add(path.name)
            try:
                size = path.stat().st_size
            except FileNotFoundError:
                continue
            if seen.get(path.name) != size:
                seen[path.name] = size
                continue
            try:
                upload_file(config, path)
                seen.pop(path.name, None)
            except Exception as error:
                log("Upload failed " + path.name + ": " + str(error))
                seen[path.name] = -1
                time.sleep(20)
        for name in list(seen):
            if name not in current:
                seen.pop(name, None)
        time.sleep(5)


if __name__ == "__main__":
    try:
        if "--setup" in sys.argv:
            setup()
        elif not CONFIG.exists():
            setup()
            watch()
        else:
            watch()
    except KeyboardInterrupt:
        print("\nStopped.")
