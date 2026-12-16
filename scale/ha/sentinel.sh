set -eu
umask 077
if ! test -s /data/sentinel.conf;then
 cat >/data/sentinel.conf <<CONF
port 26379
dir /data
requirepass $LAB_KEY
sentinel resolve-hostnames yes
sentinel monitor fw broker-0.broker 6379 2
sentinel auth-pass fw $LAB_KEY
sentinel down-after-milliseconds fw 3000
sentinel failover-timeout fw 15000
sentinel parallel-syncs fw 2
CONF
fi
exec redis-sentinel /data/sentinel.conf
