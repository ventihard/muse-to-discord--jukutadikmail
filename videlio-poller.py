#!/usr/bin/env python3
"""muse-to-discord--jukutadikmail poller - minimal REST poller, no repo code.
DM: normal chat, only from the allowed user ID in DISCORD_ALLOWED_USER_ID.
Channel: reply only when the bot (DISCORD_BOT_ID) is tagged.
Ignores untagged channel messages, ignores our own messages.
!help / !status are answered directly by the poller.
Other qualifying messages are appended to queue.jsonl for Muse to answer.

Configuration comes from environment variables (see .env.example).
Required: DISCORD_BOT_ID, DISCORD_ALLOWED_USER_ID, DISCORD_CHANNEL_ID.
Optional: DISCORD_GUILD_ID, DISCORD_PEER_BOT_ID, DISCORD_AGENT_NAME,
DISCORD_PEER_AGENT_NAME.

Adopted ideas (not copied code):
- typing heartbeat: re-send typing every ~8s for up to 90s while a queued entry is pending
- split long messages at 1950 chars, allowed_mentions {"parse": []} (no mass pings)
- 429: honour Retry-After / retry_after (cap 45s), exponential backoff 1s doubling to 30s
- redacted logs: only message_id, author, preview <=60 chars; never log a token/surrogate
- real !status counts from queue/done files + uptime
- group sequential: messages tagging BOTH this bot and the peer bot get both_tagged=true;
  !ringkas / !rangkum queues a moderator_summary task
"""
import json, os, sys, time, urllib.request, urllib.error
sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request

BASE = os.path.dirname(os.path.abspath(__file__))
STATE_PATH = os.path.join(BASE, "poller-state.json")
QUEUE_PATH = os.path.join(BASE, "queue.jsonl")
DONE_PATH = os.path.join(BASE, "queue-done.jsonl")
LOG_PATH = os.path.join(BASE, "poller.log")

def _env_required(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"{name} is required (see .env.example)")
    return value

BOT_ID = _env_required("DISCORD_BOT_ID")
PEER_BOT_ID = os.environ.get("DISCORD_PEER_BOT_ID", "").strip()
ALLOWED_USER = _env_required("DISCORD_ALLOWED_USER_ID")
CHANNEL_ID = _env_required("DISCORD_CHANNEL_ID")
GUILD_ID = os.environ.get("DISCORD_GUILD_ID", "").strip()
AGENT_NAME = os.environ.get("DISCORD_AGENT_NAME", "Muse").strip() or "Muse"
PEER_AGENT_NAME = os.environ.get("DISCORD_PEER_AGENT_NAME", "Peer").strip() or "Peer"

UA = "DiscordBot (https://github.com/ventihard/muse-to-discord--jukutadikmail, 0.1.0)"
TEXT_LIMIT = 1950
START_TIME = time.time()

# channel_id -> {"last": float, "until": float} for typing heartbeat
_typing_heartbeat = {}

def log(msg):
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a") as f:
        f.write(line + "\n")

def preview(text, n=60):
    return (text or "").replace("\n", " ")[:n]

def retry_after_from_error(e):
    try:
        h = e.headers.get("Retry-After") if getattr(e, "headers", None) else None
        if h:
            return min(float(h), 45.0)
        body = json.loads(e.read().decode() or "{}")
        return min(float(body.get("retry_after", 0) or 0), 45.0)
    except Exception:
        return 0.0

def req(method, url, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    r.add_header("User-Agent", UA)
    r.add_header("Accept", "application/json")
    if payload is not None:
        r.add_header("Content-Type", "application/json")
    add_surrogate_to_request(r, "custom.discord-bot", allowed_hosts=["discord.com"])
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a):
            raise RuntimeError("redirect refused")
    with urllib.request.build_opener(NoRedirect()).open(r, timeout=30) as resp:
        return json.loads(resp.read().decode() or "null")

def load_state():
    if os.path.exists(STATE_PATH):
        return json.load(open(STATE_PATH))
    return {"last_channel_id": None, "last_dm_id": None, "dm_channel_id": None}

def save_state(s):
    json.dump(s, open(STATE_PATH, "w"), indent=2)

def split_message(text):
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

def send(channel_id, content):
    # allowed_mentions parse []: replies never ping @everyone/@here/roles/users.
    for chunk in split_message(content):
        payload = {"content": chunk, "allowed_mentions": {"parse": []}}
        for attempt in range(2):
            try:
                req("POST", f"https://discord.com/api/v10/channels/{channel_id}/messages", payload)
                break
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt == 0:
                    time.sleep(retry_after_from_error(e) or 5.0)
                    continue
                raise

def typing(channel_id):
    # Same pattern as the bridge zip's rest_poll.py: POST /channels/{id}/typing
    # shows "<bot> is typing..." for ~10s while the worker picks the message up.
    try:
        return req("POST", f"https://discord.com/api/v10/channels/{channel_id}/typing")
    except Exception as e:
        log(f"typing failed: {e}")
        return None

def start_typing_heartbeat(channel_id):
    now = time.time()
    _typing_heartbeat[channel_id] = {"last": now, "until": now + 90}

def heartbeat_tick():
    """Re-send typing every ~8s while a queued entry is still pending (max 90s)."""
    now = time.time()
    pending_channels = set()
    try:
        if os.path.exists(QUEUE_PATH):
            for line in open(QUEUE_PATH):
                try:
                    pending_channels.add(json.loads(line).get("channel_id"))
                except Exception:
                    pass
    except Exception:
        pass
    for channel_id in list(_typing_heartbeat):
        hb = _typing_heartbeat[channel_id]
        if now >= hb["until"] or channel_id not in pending_channels:
            del _typing_heartbeat[channel_id]
            continue
        if now - hb["last"] >= 8:
            typing(channel_id)
            hb["last"] = now

def react(channel_id, message_id):
    # 👀 ack reaction, same idea as the bridge zip's bot.py _ack reaction mode.
    try:
        return req("PUT", f"https://discord.com/api/v10/channels/{channel_id}/messages/{message_id}/reactions/%F0%9F%91%80/@me")
    except Exception as e:
        log(f"react failed: {e}")
        return None

def count_lines(path):
    try:
        with open(path) as f:
            return sum(1 for _ in f)
    except FileNotFoundError:
        return 0

HELP_TEXT = (
    f"{AGENT_NAME} — agen Muse di Discord.\n"
    "DM: chat normal, hanya dari pemilik.\n"
    f"Channel: hanya balas kalau ditag @{AGENT_NAME}.\n"
    "Perintah: !help, !status, !ringkas"
)

SIMPLE_REPLIES = {
    "hello": "Halo bro!",
    "halo": "Halo bro!",
    "hi": "Halo bro!",
    "hai": "Halo bro!",
    "tes": f"Tes diterima bro, {AGENT_NAME} online.",
    "test": f"Tes diterima bro, {AGENT_NAME} online.",
    "pagi": "Pagi bro!",
    "malam": "Malam bro!",
}

def handle_qualifying(source, msg):
    content = (msg.get("content") or "").strip()
    author = msg.get("author", {})
    channel_id = msg.get("channel_id")
    if content == "!help":
        send(channel_id, HELP_TEXT)
        log(f"replied !help in {source} msg {msg['id']}")
        return
    if content == "!status":
        pending = count_lines(QUEUE_PATH)
        done = count_lines(DONE_PATH)
        uptime_min = int((time.time() - START_TIME) // 60)
        send(channel_id,
             f"Bridge aktif\nPending: {pending} · Selesai: {done} · Uptime poller: {uptime_min} mnt\n"
             f"{AGENT_NAME} online — DM + channel tag-only.")
        log(f"replied !status in {source} msg {msg['id']} pending={pending} done={done}")
        return
    # !ringkas / !rangkum: moderator summary task, answered by the worker (not directly).
    if content.split()[0].lower() in ("!ringkas", "!rangkum") if content else False:
        mentions = [m.get("id") for m in msg.get("mentions", [])]
        entry = {
            "ts": time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
            "source": source,
            "task": "moderator_summary",
            "message_id": msg["id"],
            "channel_id": channel_id,
            "author_id": author.get("id"),
            "author_username": author.get("username"),
            "content": content,
            "both_tagged": BOT_ID in mentions and PEER_BOT_ID in mentions,
            "attachments": [
                {"filename": a.get("filename"), "url": a.get("url"), "size": a.get("size"), "content_type": a.get("content_type")}
                for a in (msg.get("attachments") or [])
                if a.get("url")
            ],
        }
        typing(channel_id)
        react(channel_id, msg["id"])
        start_typing_heartbeat(channel_id)
        with open(QUEUE_PATH, "a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        log(f"queued moderator_summary {source} msg {msg['id']} from {author.get('username')}")
        return
    # Simple chat: answer directly in the same channel/DM, no queue, no LLM.
    # Strip a leading @<bot> mention for channel messages before matching.
    plain = content.replace(f"<@{BOT_ID}>", "").strip().lower()
    if plain in SIMPLE_REPLIES:
        send(channel_id, SIMPLE_REPLIES[plain])
        log(f"replied simple '{plain}' in {source} msg {msg['id']}")
        return
    mentions = [m.get("id") for m in msg.get("mentions", [])]
    entry = {
        "ts": time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        "source": source,
        "message_id": msg["id"],
        "channel_id": channel_id,
        "author_id": author.get("id"),
        "author_username": author.get("username"),
        "content": content,
        "both_tagged": BOT_ID in mentions and PEER_BOT_ID in mentions,
        "attachments": [
            {"filename": a.get("filename"), "url": a.get("url"), "size": a.get("size"), "content_type": a.get("content_type")}
            for a in (msg.get("attachments") or [])
            if a.get("url")
        ],
    }
    # Show typing + 👀 ack immediately, like the bridge zip's rest_poll.py.
    typing(channel_id)
    react(channel_id, msg["id"])
    start_typing_heartbeat(channel_id)
    with open(QUEUE_PATH, "a") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    log(f"queued {source} msg {msg['id']} from {author.get('username')}: {preview(content)}")

def main():
    state = load_state()
    if not state.get("dm_channel_id"):
        try:
            dm = req("POST", "https://discord.com/api/v10/users/@me/channels", {"recipient_id": ALLOWED_USER})
            state["dm_channel_id"] = dm["id"]
            save_state(state)
            log(f"DM channel opened: {dm['id']}")
        except Exception as e:
            log(f"DM channel open failed: {e}")
    log(f"{AGENT_NAME} poller started")
    backoff = 1.0
    while True:
        try:
            # group channel
            msgs = req("GET", f"https://discord.com/api/v10/channels/{CHANNEL_ID}/messages?limit=10")
            for msg in sorted(msgs, key=lambda m: int(m["id"])):
                if state.get("last_channel_id") and int(msg["id"]) <= int(state["last_channel_id"]):
                    continue
                state["last_channel_id"] = msg["id"]
                if msg.get("author", {}).get("id") == BOT_ID:
                    continue
                mentions = [m.get("id") for m in msg.get("mentions", [])]
                if BOT_ID not in mentions:
                    continue
                handle_qualifying("channel", msg)
            # DM
            dm_id = state.get("dm_channel_id")
            if dm_id:
                msgs = req("GET", f"https://discord.com/api/v10/channels/{dm_id}/messages?limit=10")
                for msg in sorted(msgs, key=lambda m: int(m["id"])):
                    if state.get("last_dm_id") and int(msg["id"]) <= int(state["last_dm_id"]):
                        continue
                    state["last_dm_id"] = msg["id"]
                    if msg.get("author", {}).get("id") == BOT_ID:
                        continue
                    if msg.get("author", {}).get("id") != ALLOWED_USER:
                        continue
                    handle_qualifying("dm", msg)
            save_state(state)
            backoff = 1.0
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = retry_after_from_error(e) or backoff
                log(f"poll rate-limited (429), backing off {wait}s")
                time.sleep(wait)
                backoff = min(backoff * 2, 30.0)
                continue
            log(f"poll HTTP error: {e}")
            time.sleep(backoff)
            backoff = min(backoff * 2, 30.0)
        except Exception as e:
            log(f"poll error: {e}")
            time.sleep(backoff)
            backoff = min(backoff * 2, 30.0)
        heartbeat_tick()
        time.sleep(2)

if __name__ == "__main__":
    main()
