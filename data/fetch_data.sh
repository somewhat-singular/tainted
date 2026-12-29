#!/bin/sh
# Download the Trace Commons sessions (pinned revision) and check them. Files already there are kept.
set -eu
cd "$(dirname "$0")/trace-commons"
BASE="https://huggingface.co/datasets/trace-commons/agent-traces/resolve/112ebd4d03ce852b00e935d523107c3d0c9a65bf/sessions/claude_code"
while read -r _ name; do
  [ -f "$name" ] || { echo "$name"; curl -fsSL -o "$name.part" "$BASE/$name"; mv "$name.part" "$name"; }
done < SHA256SUMS
shasum -a 256 -c SHA256SUMS
