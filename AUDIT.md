# AUDIT — muse-to-discord--jukutadikmail public package

Prepared 2026-12-20 from the live setup. This package was prepared
for publication as `ventihard/muse-to-discord--jukutadikmail`. It was NOT pushed to GitHub
in this preparation step.

## What was checked

- Grepped the whole output directory for the real Discord IDs used in the
  live setup (bot, allowed user, guild, channel, peer bot), the DM channel
  ID, any message IDs, any chat UUIDs, the owner's name/email, the live
  bot/channel names, and the literal surrogate prefix. **Result: none found.**
  The only 19-digit numbers in the package are the intentional
  `0000000000000000000` placeholders in `.env.example`.
- Grepped for a `Bot ` prefix followed by a long token value. **Result: none
  found** — SETUP.md only shows `Bot <token-asli>` as a placeholder.
- Verified no token, no credential file, and no live runtime file was copied:
  no `.env`, no `queue.jsonl` / `queue-done.jsonl` / `queue-claim.jsonl`,
  no `poller-state.json`, no `poller.log`, no `venv-gateway/`, no `MEMORY.md`,
  and no queue/state/log content of any kind.
- Ran `python3 -m py_compile` on both Python files. **Result: both compile.**
- Ran the generalized poller with an empty environment. **Result: it exits
  with code 1 and the clear message `DISCORD_BOT_ID is required
  (see .env.example)`** — it does not fall back to any hardcoded ID.

## Placeholders used

- `.env.example`: all IDs are `0000000000000000000`; names are `Muse` /
  `Peer`. No real values anywhere in the package.
- `prompts/*.md`: real IDs replaced with `<CHANNEL_ID>`, `<PEER_BOT_ID>`,
  `<DM_CHANNEL_ID>`; names replaced with `<AGENT_NAME>`,
  `<PEER_AGENT_NAME>`, `<OWNER_NAME>`; paths replaced with `<REPO_DIR>` /
  `<CONNECTOR_DIR>`.
- `videlio-poller.py`: all IDs now come from environment variables
  (`DISCORD_BOT_ID`, `DISCORD_ALLOWED_USER_ID`, `DISCORD_CHANNEL_ID`
  required; `DISCORD_GUILD_ID`, `DISCORD_PEER_BOT_ID`,
  `DISCORD_AGENT_NAME`, `DISCORD_PEER_AGENT_NAME` optional). The file
  keeps the original behaviour: 2s polling, typing heartbeat, 1950-char
  split, anti-ping, 429 Retry-After + exponential backoff, redacted logs,
  `!help` / `!status` / `!ringkas`, `both_tagged`, attachment capture.
- `discord_bot.py`: kept as-is except the User-Agent now points at
  `ventihard/muse-to-discord--jukutadikmail` and the docstring documents that the
  surrogate credential only works inside Muse with a Secure Vault
  credential. The 20 MB sendfile limit note was corrected to the Discord
  bot default of 20 MiB per file.

## Known limitations (stated in README.md, not hidden)

- The Discord gateway does **not** work from inside Muse with a Secure
  Vault surrogate token (login is rejected). The package therefore uses
  REST polling, and says so honestly.
- The 20 MB per-file limit is Discord's bot default on a server without
  boosts; 50 MB needs Boost Level 2 or Nitro. Files over 20 MB are sent
  as a download link instead.
- The token-watch hook depends on Muse's `subscription-status` command and
  on Muse hooks/crons, so it only works in a Muse environment, not on a
  plain server.
