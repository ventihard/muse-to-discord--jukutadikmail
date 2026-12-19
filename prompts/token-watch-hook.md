# Token watch hook

Watches the free weekly Muse token usage and sends ONE Discord DM to the
owner when usage reaches 90% (10% remaining). It checks with a plain bash
script every 15 minutes, so checking costs no LLM tokens; a worker agent
only wakes when the threshold is crossed.

## Polling script (every 15 minutes)

```bash
#!/usr/bin/env bash
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"
STATE_DIR="$HATCH_HOOK_STATE_DIR"
ALERTED="$STATE_DIR/token_alerted"
OUT=$(subscription-status status 2>&1 || true)
USAGE=$(printf '%s' "$OUT" | grep -oE 'Usage: [0-9]+%' | grep -oE '[0-9]+' || true)
if [ -z "$USAGE" ]; then
  silent "token usage unreadable"
fi
# Hysteresis: clear the alerted flag when usage drops back below 80%.
if [ "$USAGE" -lt 80 ] && [ -f "$ALERTED" ]; then
  if [ "$HATCH_HOOK_DRY_RUN" != "1" ]; then
    rm -f "$ALERTED"
  fi
fi
if [ "$USAGE" -lt 90 ]; then
  silent "token usage ${USAGE}% below 90%"
fi
if [ -f "$ALERTED" ]; then
  silent "token alert already sent at ${USAGE}%"
fi
if [ "$HATCH_HOOK_DRY_RUN" = "1" ]; then
  silent "dry run would wake at ${USAGE}%"
fi
echo "$USAGE" > "$ALERTED"
wake "token usage ${USAGE}%" "{\"usage_percent\": $USAGE}"

```

## Worker prompt

<AGENT_NAME> token alert, woken by the token watch. First run `subscription-status status` yourself to confirm the current free weekly usage percent and the reset date. Then send ONE short Discord DM to the user as <AGENT_NAME> in Indonesian, using: python3 ~/workspace/custom-connectors/custom.discord-bot/bin/discord_bot.py send <DM_CHANNEL_ID> <content>. The DM must include BOTH: the usage percent (for example 90%) and the reset date from subscription-status (for example "Reset <RESET_DATE>"). Example content: "Bro, token gratis mingguan kita udah kepake 90%, sisa 10%. Reset <RESET_DATE>. Hemat-hemat dulu ya." Use the actual percent and actual reset date you just read, not made-up numbers. Do not send to the group channel, only the DM. Do not repeat the alert in this run. Do not edit MEMORY.md.

## Notes

- The alert is sent to the owner's DM channel (`<DM_CHANNEL_ID>`), never to
  the group channel, and only once — it does not repeat until usage drops
  below 80% (hysteresis in the script).
- The worker must run `subscription-status status` itself to read the
  current usage percent and the reset date, and include BOTH in the DM.
- Adjust the 90% / 80% thresholds in the script if you want a different
  warning level.
