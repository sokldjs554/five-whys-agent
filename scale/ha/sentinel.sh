set -eu
umask 077
case "$HOSTNAME" in
 sentinel-0) self=$VOTE_0_SERVICE_HOST;;
 sentinel-1) self=$VOTE_1_SERVICE_HOST;;
 sentinel-2) self=$VOTE_2_SERVICE_HOST;;
 *) exit 2;;
esac
if ! test -s /data/sentinel.conf;then
 cat >/data/sentinel.conf <<CONF
port 26379
dir /data
requirepass $LAB_KEY
sentinel resolve-hostnames yes
sentinel announce-ip $self
sentinel monitor fw $TARGET_0_SERVICE_HOST 6379 2
sentinel auth-pass fw $LAB_KEY
sentinel down-after-milliseconds fw 3000
sentinel failover-timeout fw 15000
sentinel parallel-syncs fw 2
CONF
fi
exec redis-sentinel /data/sentinel.conf
