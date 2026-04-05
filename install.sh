#!/bin/bash
# Install AbletonBridge SMiLE fork into Ableton's MIDI Remote Scripts.
# Run with: sudo bash install.sh

set -e

SRC="$(cd "$(dirname "$0")/AbletonBridge_Remote_Script" && pwd)"
DEST="/Applications/Ableton Live 12 Suite.app/Contents/App-Resources/MIDI Remote Scripts/AbletonBridge"

echo "Source:      $SRC"
echo "Destination: $DEST"

# Clear provenance xattrs that block writes inside app bundles
xattr -cr "$DEST"

# Copy all files
cp -r "$SRC/" "$DEST"

echo "Done. Restart Ableton to load the updated bridge."
