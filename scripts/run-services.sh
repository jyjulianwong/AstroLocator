#!/usr/bin/env bash
# Runs the specialist agents, each its own A2A server on a fixed port, until Ctrl-C:
#
#   immigration_agent 8301, careers_agent 8302
#
# Start the API separately (`uv run uvicorn astrolocator.servers.dev:app --port 8000`) with
# the URLs this script prints in ASTRO_A2A_SERVER_URLS (.env.example has the same values).
# The guide offers a specialist only if it has an entry there. Needs ASTRO_TAVILY_API_KEY
# and a model key (ASTRO_GEMINI_API_KEY or ASTRO_OPENROUTER_API_KEY) in .env or the
# environment, and `uv sync --all-extras` first.

set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

HOST=127.0.0.1
SPECIALISTS="immigration_agent:8301 careers_agent:8302"
START_TIMEOUT_S=90

urls=""
for entry in $SPECIALISTS; do
  urls="${urls:+$urls,}${entry%%:*}=http://$HOST:${entry##*:}"
done
echo "run-services: ASTRO_A2A_SERVER_URLS=$urls"

PIDS=()
# However this script ends (Ctrl-C, SIGTERM, an error), every service is stopped. `kill 0`
# signals the whole process group, which also reaches what `uv run` started; this script
# ignores that SIGTERM so it keeps its own exit status.
stop_services() {
  trap '' TERM
  trap - INT EXIT
  kill 0 2>/dev/null || true
}
trap stop_services EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

answers() { curl -s -o /dev/null --max-time 1 "$1"; } # Any HTTP answer counts, even an error.

for entry in $SPECIALISTS; do
  name=${entry%%:*} port=${entry##*:}
  url="http://$HOST:$port/.well-known/agent-card.json"
  if answers "$url"; then
    echo "run-services: $name: something already answers at $url" >&2
    exit 1
  fi
  uv run --no-sync python -m astrolocator.servers.specialists "$name" --host "$HOST" --port "$port" &
  PIDS+=($!)
done

for entry in $SPECIALISTS; do
  name=${entry%%:*} port=${entry##*:}
  url="http://$HOST:$port/.well-known/agent-card.json"
  deadline=$((SECONDS + START_TIMEOUT_S))
  until answers "$url"; do
    sleep 0.3
    ((SECONDS < deadline)) || {
      echo "run-services: $name didn't answer at $url in ${START_TIMEOUT_S}s" >&2
      exit 1
    }
  done
  echo "run-services: $name ready at $url"
done

echo "run-services: all specialists are up. Ctrl-C stops them."

# Stay up while every service does; one that dies takes the rest down with it.
while true; do
  for pid in "${PIDS[@]}"; do
    kill -0 "$pid" 2>/dev/null || {
      echo "run-services: a specialist exited (its log is above); stopping the rest" >&2
      exit 1
    }
  done
  sleep 2
done
