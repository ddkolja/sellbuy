#!/usr/bin/env bash
set -euo pipefail

domain=verandaby.ru
origin_ip=137.74.113.227
site_root=/var/www/veranda-wp
state_dir=/var/lib/veranda-primary-domain
final_conf=/etc/veranda-shop/verandaby.ru.final.conf
active_conf=/etc/nginx/sites-available/verandaby.ru.conf

mkdir -p "$state_dir"
if [[ -f "$state_dir/activated" ]]; then
    exit 0
fi

# The registrar has accepted the new NS, but public resolvers may still return Tilda.
# Do not change the live WordPress URL until both names reach this origin.
for resolver in 1.1.1.1 8.8.8.8; do
    for host in "$domain" "www.$domain"; do
        if ! dig +short "@$resolver" "$host" A | grep -Fxq "$origin_ip"; then
            echo "Waiting for DNS: $host via $resolver"
            exit 0
        fi
    done
done

if [[ ! -s "/etc/letsencrypt/live/$domain/fullchain.pem" ]]; then
    certbot certonly --webroot --webroot-path "$site_root" \
        --cert-name "$domain" -d "$domain" -d "www.$domain" \
        --non-interactive --agree-tos
fi

test -s "/etc/letsencrypt/live/$domain/fullchain.pem"
test -s "$final_conf"
cp "$active_conf" "$state_dir/nginx-before.conf"
cp "$final_conf" "$active_conf"
if ! nginx -t; then
    cp "$state_dir/nginx-before.conf" "$active_conf"
    nginx -t
    exit 1
fi
systemctl reload nginx

if [[ ! -s "$state_dir/database-before.sql" ]]; then
    mariadb-dump veranda_wp > "$state_dir/database-before.sql"
    chmod 600 "$state_dir/database-before.sql"
fi

sudo -u www-data wp search-replace \
    'https://verandaby.dieza.net' 'https://verandaby.ru' \
    --path="$site_root" --all-tables --skip-columns=guid
sudo -u www-data wp option update blog_public 1 --path="$site_root"

http_code=$(curl -ksS --resolve "$domain:443:127.0.0.1" \
    -o /dev/null -w '%{http_code}' "https://$domain/")
if [[ "$http_code" != 200 ]]; then
    echo "Unexpected storefront HTTP status: $http_code" >&2
    exit 1
fi

printf 'Activated %s at %s UTC\n' "$domain" "$(date -u +'%Y-%m-%d %H:%M:%S')" \
    > "$state_dir/activated"
echo "Primary domain activated: https://$domain/"
