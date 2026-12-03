set -euo pipefail
stamp=$(date -u +%Y%m%dT%H%M%SZ)
backup=/root/backup_customer_registry_${stamp}
mkdir -p "$backup/pricebot" "$backup/sellbuybot/webapp"
cp /root/pricebot/usage_analytics.py /root/pricebot/bot.py "$backup/pricebot/"
cp /root/sellbuybot/bot_usage_reader.py /root/sellbuybot/webapp_server.py "$backup/sellbuybot/"
cp /root/sellbuybot/webapp/analytics.html "$backup/sellbuybot/webapp/"
install -m 0644 /tmp/usage_analytics.py /root/pricebot/usage_analytics.py
install -m 0644 /tmp/bot.py /root/pricebot/bot.py
install -m 0644 /tmp/bot_usage_reader.py /root/sellbuybot/bot_usage_reader.py
install -m 0644 /tmp/novelty_reader.py /root/sellbuybot/novelty_reader.py
install -m 0644 /tmp/webapp_server.py /root/sellbuybot/webapp_server.py
install -m 0644 /tmp/analytics.html /root/sellbuybot/webapp/analytics.html
python3 -m py_compile /root/pricebot/usage_analytics.py /root/pricebot/bot.py /root/sellbuybot/bot_usage_reader.py /root/sellbuybot/novelty_reader.py /root/sellbuybot/webapp_server.py
systemctl restart pricebot
systemctl restart sellbuybot
systemctl is-active pricebot sellbuybot
printf 'backup=%s\n' "$backup"
