#!/bin/bash
# sync.sh : every 15 min, refresh topos.json in the app repo and push, so maps appear as they're built
cd /tmp/claude-0/s/786938536169/scratchpad/topo
while :; do
  python3 mkcat.py > /dev/null
  cd /home/user/oldground
  cp /tmp/claude-0/s/786938536169/scratchpad/topo/published.txt tools/topo/published.txt
  if ! git diff --quiet topos.json; then
    N=$(grep -c . tools/topo/published.txt)
    git add topos.json tools/topo/published.txt && git commit -qm "Map library: $N ready-made maps published

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_019d28aUtKBbEGS6XALr1iF5" && for k in 1 2 3 4; do git pull -q --rebase origin main && git push -q origin main && break; sleep $((k*5)); done
    python3 /home/user/oldground/tools/app/deploy.py || true
  fi
  cd /tmp/claude-0/s/786938536169/scratchpad/topo
  pgrep -f "batch.sh" > /dev/null || { echo "batch done"; exit 0; }
  sleep 900
done
