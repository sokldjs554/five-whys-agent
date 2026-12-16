set -eu
export REDISCLI_AUTH="$LAB_KEY"
while test -e /data/suspended;do sleep 1;done
master=""
for host in sentinel-0.sentinel sentinel-1.sentinel sentinel-2.sentinel;do
  master=$(timeout 2 redis-cli --raw -h "$host" -p 26379 sentinel get-master-addr-by-name fw 2>/dev/null|head -1)
  case "$master" in [0-9]*.*) break;; *) master="";; esac
done
args=""
if test -n "$master";then
 if test "$master" != "$(hostname -i | awk '{print $1}')"; then args="--replicaof $master 6379";fi
elif test "$HOSTNAME" != broker-0;then args="--replicaof broker-0.broker 6379";fi
exec redis-server --dir /data --appendonly yes --appendfsync everysec --save "" --requirepass "$LAB_KEY" --masterauth "$LAB_KEY" --maxmemory 144mb --maxmemory-policy noeviction --repl-diskless-sync-delay 1 $args
