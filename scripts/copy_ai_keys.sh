#!/bin/bash
# Copies the shared AI keys of AIPhotoEdit to this app's Real titles settings,
# on the deployment computer (git config ship.host). The keys go straight from
# one container to the other and are never printed.
#   scripts/copy_ai_keys.sh          copy them
#   scripts/copy_ai_keys.sh --names  only say which services have one
set -euo pipefail

HOST="$( git config --get ship.host || true )"
[ -n "$HOST" ] || { echo "git config ship.host does not name the deployment computer" >&2; exit 1; }
NAMES=""
case "${1:-}" in
	"") ;;
	--names) NAMES="names" ;;
	*) echo "usage: scripts/copy_ai_keys.sh [--names]" >&2; exit 2 ;;
esac

TAKE="docker exec -i aiphotoedit python - $NAMES"
[ -n "$NAMES" ] || TAKE="set -o pipefail; $TAKE | docker exec -i youtube-playlist-manager python -m app manage import-ai-keys"

ssh "$HOST" "bash -c '$TAKE'" <<'PY'
import json , sys

from app.core import config , instances
from app.models import ai_keys

cfg = config.load()
manager = instances.Manager.open( cfg , cfg.app_dir / "server.lock" )
found = {}
for instance in manager.active():
    with manager.borrow( instance.iid ) as store:
        for provider , key in ai_keys.server_keys( store ).items():
            name = { "meta": "muse" }.get( provider , provider )
            if key.checked and name in ( "claude" , "openai" , "gemini" , "muse" ):
                found.setdefault( name , ai_keys.open_key( store , key ) )
print( ", ".join( found ) if "names" in sys.argv else json.dumps( found ) )
PY
