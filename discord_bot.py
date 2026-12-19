#!/usr/bin/env python3
"""Discord Bot helper for the muse-to-discord--jukutadikmail custom connector (custom.discord-bot).

NOTE: this helper only works inside Muse, with a Discord Bot credential
stored in Muse Secure Vault. It uses a dynamic-credential surrogate
that Muse swaps for the real token on approved HTTPS requests
to discord.com. It will NOT work with a raw token pasted here, and it does
not work for the Discord gateway websocket (see README.md).

Adopted from muse2gate ideas (not its code):
- split long messages at 1950 chars (Discord limit is 2000)
- allowed_mentions {"parse": []} so replies never mass-ping / ping the quoted user
- 429: honour Retry-After header / retry_after JSON, capped at 45s, retry once
- no token / surrogate is ever printed or logged

Usage:
  python3 discord_bot.py me
  python3 discord_bot.py get --url https://discord.com/api/v10/users/@me
  python3 discord_bot.py send <channel_id> <content>
  python3 discord_bot.py sendfile <channel_id> <file_path> [caption]
  python3 discord_bot.py download <url> <output_path>
  python3 discord_bot.py typing <channel_id>
"""
import json, mimetypes, os, sys, time, urllib.request, urllib.error, uuid
sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request, read_json_response

UA = "DiscordBot (https://github.com/ventihard/muse-to-discord--jukutadikmail, 0.1.0)"
TEXT_LIMIT = 1950

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError("redirect refused, verify the endpoint")

def split_message(text):
    """Split at <=1950 chars, preferring a newline, then a sentence end, then a hard cut."""
    if len(text) <= TEXT_LIMIT:
        return [text]
    chunks, rest = [], text
    while len(rest) > TEXT_LIMIT:
        cut = rest.rfind("\n", 0, TEXT_LIMIT)
        if cut < TEXT_LIMIT // 2:
            cut = max(rest.rfind(". ", 0, TEXT_LIMIT), rest.rfind(" ", 0, TEXT_LIMIT))
        if cut <= 0:
            cut = TEXT_LIMIT
        chunks.append(rest[:cut].rstrip())
        rest = rest[cut:].lstrip()
    if rest:
        chunks.append(rest)
    return chunks

def retry_after_seconds(resp):
    try:
        h = resp.headers.get("Retry-After")
        if h:
            return min(float(h), 45.0)
        body = json.loads(resp.read().decode() or "{}")
        return min(float(body.get("retry_after", 0) or 0), 45.0)
    except Exception:
        return 0

def post(url, payload):
    data = json.dumps(payload).encode("utf-8")
    for attempt in range(2):
        request = urllib.request.Request(url, data=data, method="POST")
        request.add_header("User-Agent", UA)
        request.add_header("Accept", "application/json")
        request.add_header("Content-Type", "application/json")
        add_surrogate_to_request(request, "custom.discord-bot", allowed_hosts=["discord.com"])
        try:
            with urllib.request.build_opener(NoRedirect()).open(request, timeout=30) as response:
                return read_json_response(response)
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt == 0:
                wait = retry_after_seconds(e) or 5.0
                time.sleep(wait)
                continue
            raise

def get(url):
    request = urllib.request.Request(url)
    request.add_header("User-Agent", UA)
    request.add_header("Accept", "application/json")
    add_surrogate_to_request(request, "custom.discord-bot", allowed_hosts=["discord.com"])
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=30) as response:
        print(json.dumps(read_json_response(response), indent=2))

def send(channel_id, content):
    # allowed_mentions parse []: never ping @everyone/@here/roles/users from the text.
    sent = []
    for chunk in split_message(content):
        payload = {"content": chunk, "allowed_mentions": {"parse": []}}
        sent.append(post(f"https://discord.com/api/v10/channels/{channel_id}/messages", payload))
    print(json.dumps(sent, indent=2))

def sendfile(channel_id, file_path, caption=""):
    """Upload a video/audio/image file as a Discord message attachment.
    Multipart: payload_json + files[0], same pattern muse2gate uses.
    Limit 20 MB (Discord bot default is 20 MiB per file; keep a margin)."""
    if not os.path.isfile(file_path):
        raise SystemExit(f"file not found: {file_path}")
    size = os.path.getsize(file_path)
    if size > 20 * 1024 * 1024:
        raise SystemExit(f"file too large: {size} bytes, max 20 MB")
    filename = os.path.basename(file_path)
    mime = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    with open(file_path, "rb") as f:
        data_bytes = f.read()
    boundary = uuid.uuid4().hex
    payload_json = json.dumps({"content": caption[:1950] if caption else "", "allowed_mentions": {"parse": []}})
    body = b""
    body += f"--{boundary}\r\n".encode()
    body += b'Content-Disposition: form-data; name="payload_json"\r\nContent-Type: application/json\r\n\r\n'
    body += payload_json.encode() + b"\r\n"
    body += f"--{boundary}\r\n".encode()
    body += f'Content-Disposition: form-data; name="files[0]"; filename="{filename}"\r\nContent-Type: {mime}\r\n\r\n'.encode()
    body += data_bytes + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    url = f"https://discord.com/api/v10/channels/{channel_id}/messages"
    for attempt in range(2):
        request = urllib.request.Request(url, data=body, method="POST")
        request.add_header("User-Agent", UA)
        request.add_header("Accept", "application/json")
        request.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
        add_surrogate_to_request(request, "custom.discord-bot", allowed_hosts=["discord.com"])
        try:
            with urllib.request.build_opener(NoRedirect()).open(request, timeout=120) as response:
                print(json.dumps(read_json_response(response), indent=2))
                return
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt == 0:
                wait = retry_after_seconds(e) or 5.0
                time.sleep(wait)
                continue
            raise

def download(url, output_path):
    """Download a Discord CDN attachment URL (signed, no auth needed) to a file. Max 20 MB."""
    if not (url.startswith("https://cdn.discordapp.com/") or url.startswith("https://media.discordapp.net/")):
        raise SystemExit("download only allows Discord CDN URLs")
    request = urllib.request.Request(url)
    request.add_header("User-Agent", UA)
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=60) as response:
        data = response.read(20 * 1024 * 1024 + 1)
        if len(data) > 20 * 1024 * 1024:
            raise SystemExit("file too large: max 20 MB")
        with open(output_path, "wb") as f:
            f.write(data)
    print(json.dumps({"saved": output_path, "bytes": len(data)}))

def typing(channel_id):
    data = b""
    request = urllib.request.Request(f"https://discord.com/api/v10/channels/{channel_id}/typing", data=data, method="POST")
    request.add_header("User-Agent", UA)
    add_surrogate_to_request(request, "custom.discord-bot", allowed_hosts=["discord.com"])
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=30) as response:
        print(response.status)

if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "me":
        get("https://discord.com/api/v10/users/@me")
    elif len(sys.argv) >= 3 and sys.argv[1] == "get":
        get(sys.argv[2])
    elif len(sys.argv) >= 4 and sys.argv[1] == "send":
        send(sys.argv[2], sys.argv[3])
    elif len(sys.argv) >= 4 and sys.argv[1] == "sendfile":
        # sendfile <channel_id> <file_path> [caption]
        sendfile(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) >= 5 else "")
    elif len(sys.argv) >= 4 and sys.argv[1] == "download":
        # download <url> <output_path>
        download(sys.argv[2], sys.argv[3])
    elif len(sys.argv) >= 3 and sys.argv[1] == "typing":
        typing(sys.argv[2])
    else:
        print(__doc__)
        sys.exit(2)
