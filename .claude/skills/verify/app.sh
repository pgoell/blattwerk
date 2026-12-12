#!/usr/bin/env bash
# This checkout's Blattomat on 127.0.0.1:8230, on an empty data folder, with one test teacher.
#   app.sh up       build, start, sign up the teacher, print the URL and the login
#   app.sh doctor   is the running instance ours, this checkout's code, with its database?
#   app.sh down     stop what `up` started and delete its data; the evidence stays
# One instance per machine: the port and the folder are fixed, and `up` refuses while another
# checkout's instance runs.
set -euo pipefail

repo=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
port=8230
run=/tmp/blattwerk-verify
data=$run/data
pidfile=$run/server.pid
url=http://127.0.0.1:$port

# /api/me says 401 only after it has read the users table; `/` says 200 without a database.
alive() {
  python3 -c "import http.client, sys; c = http.client.HTTPConnection('127.0.0.1', $port, timeout=2); c.request('GET', '/api/me'); sys.exit(c.getresponse().status != 401)" 2>/dev/null
}

# A pid alone could by now be another process of this user, a live server among them.
ours() {
  [ -f "$pidfile" ] && grep -q 'blattwerk\.app' "/proc/$(cat "$pidfile")/cmdline" 2>/dev/null
}

# The code the server runs: every file git tracks or would track, as it is on disk.
stamp() {
  cd "$repo"
  git ls-files -co --exclude-standard -z | xargs -0 sha256sum 2>/dev/null | sha256sum
}

down() {
  if ours; then
    # The group: uv starts uvicorn as its child.
    kill -- -"$(cat "$pidfile")" 2>/dev/null || true
    # uvicorn lets go of the port only once its shutdown ends.
    end=$((SECONDS + 10))
    while [ -n "$(ss -Hltn "sport = :$port")" ] && ((SECONDS < end)); do sleep 0.2; done
  fi
  rm -rf -- "$data" "$pidfile" "$run/server.log" "$run/build.log" "$run/login.txt" "$run/repo" "$run/stamp"
}

case "${1:-}" in
  up)
    if ours && [ "$(cat "$run/repo")" != "$repo" ]; then
      echo "verify: the instance of $(cat "$run/repo") runs; its session must run down first" >&2
      exit 1
    fi
    down
    if [ -n "$(ss -Hltn "sport = :$port")" ]; then
      echo "verify: port $port is taken by something this script did not start" >&2
      exit 1
    fi
    mkdir -p "$data" "$run/evidence"
    if ! mise -C "$repo" run build >"$run/build.log" 2>&1; then
      echo "verify: the build failed; its log is $run/build.log" >&2
      exit 1
    fi
    echo "$repo" >"$run/repo"
    stamp >"$run/stamp"
    cd "$repo"
    BLATTWERK_DATA_DIR=$data setsid uv run uvicorn blattwerk.app:app --port $port >"$run/server.log" 2>&1 &
    echo $! >"$pidfile"
    end=$((SECONDS + 30))
    until alive; do
      if ((SECONDS >= end)) || ! ours; then
        echo "verify: the server did not answer; its log is $run/server.log" >&2
        exit 1
      fi
      sleep 0.5
    done
    STAGE_INVITE=$(BLATTWERK_DATA_DIR=$data uv run python -m blattwerk invite)
    export STAGE_INVITE
    login=$(python3 scripts/stage-teacher.py "$url" teacher@verify.invalid)
    echo "$login" >"$run/login.txt"
    echo "URL: $url"
    echo "$login"
    ;;
  doctor)
    ours || { echo "verify: no server of this script runs" >&2; exit 1; }
    alive || { echo "verify: the server does not answer /api/me with 401" >&2; exit 1; }
    [ "$(cat "$run/repo")" = "$repo" ] || { echo "verify: the instance belongs to $(cat "$run/repo")" >&2; exit 1; }
    [ "$(stamp)" = "$(cat "$run/stamp")" ] || { echo "verify: the code changed since up; run up again" >&2; exit 1; }
    echo "ok: $url, data $data, $(git -C "$repo" rev-parse --short HEAD)"
    ;;
  down)
    if ours && [ "$(cat "$run/repo")" != "$repo" ]; then
      echo "verify: the instance belongs to $(cat "$run/repo"); leave it to its session" >&2
      exit 1
    fi
    down
    echo "stopped; evidence stays in $run/evidence"
    ;;
  *)
    echo "usage: app.sh up|doctor|down" >&2
    exit 2
    ;;
esac
