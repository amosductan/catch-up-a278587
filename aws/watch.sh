#!/bin/bash
# Mirrors the box's results folder here and exits on a new verdict line, a stall, or loss of contact.
# Usage: bash watch.sh <ip> [events-already-seen]
IP=$1; SEEN=${2:-0}; cd "$(dirname "$0")/results"
miss=0; last=""; same=0
while true; do
  if s=$(curl -sf --max-time 15 http://$IP:8000/status.txt); then
    miss=0; echo "$s" > status.txt
    for f in $(curl -sf --max-time 15 http://$IP:8000/ | grep -o 'href="[^"]*\.\(log\|txt\)"' | cut -d'"' -f2); do curl -sf --max-time 30 -o "$f" "http://$IP:8000/$f"; done
    ev=$(grep -cE 'AGREE|ALL DONE|FAIL|NO RESULT' status.txt)
    if [ "$ev" -gt "$SEEN" ]; then echo "EVENT ($ev)"; tail -4 status.txt; exit 0; fi
    sig=$(cat main_*.log check_*.log 2>/dev/null | wc -c)
    if [ "$sig" = "$last" ]; then same=$((same+1)); else same=0; last=$sig; fi
    if [ $same -ge 18 ]; then echo "STALL: no log growth for 90 minutes"; tail -2 status.txt; tail -qn1 main_*.log check_*.log; exit 3; fi
  else
    miss=$((miss+1)); if [ $miss -ge 4 ]; then echo "UNREACHABLE for 20 minutes"; exit 4; fi
  fi
  sleep 300
done
