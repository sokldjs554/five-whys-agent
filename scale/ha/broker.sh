set -eu
export REDISCLI_AUTH="$LAB_KEY"
while test -e /data/suspended;do sleep 1;done
# Only a virgin broker-0 may bootstrap. A restart after node loss can have
# working storage before DNS, and the previous ordinal may now be a follower.
if test "$HOSTNAME" != broker-0 || test -d /data/appendonlydir; then
  self=$(hostname -i | awk '{print $1}')
  while :; do
    votes=$(
      for h in sentinel-0.sentinel sentinel-1.sentinel sentinel-2.sentinel;do
        timeout 2 redis-cli --raw -h "$h" -p 26379 sentinel get-master-addr-by-name fw 2>/dev/null | head -1
      done
    )
    master=$(printf '%s\n' "$votes" | awk '/^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$/ {if(++count[$1]==2) print $1}')
    if test -n "$master" && test "$master" != "$self" &&
        timeout 2 redis-cli --raw -h "$master" info replication 2>/dev/null | grep -q '^role:master'; then
      echo "quorum-confirmed replica upstream $master"
      set -- --replicaof "$master" 6379
      break
    fi
    sleep 1
  done
else
  set --
fi
exec redis-server --dir /data --appendonly yes --appendfsync everysec --save "" --requirepass "$LAB_KEY" --masterauth "$LAB_KEY" --maxmemory 144mb --maxmemory-policy noeviction --repl-diskless-sync-delay 1 "$@"
