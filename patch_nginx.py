import re

with open('/etc/nginx/sites-available/dieza.net', 'r') as f:
    content = f.read()

proxy_config = """
    location /webapp/ {
        proxy_pass http://127.0.0.1:9443;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /api/ {
        proxy_pass http://127.0.0.1:9443;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location / {
"""

if "location /webapp/" not in content:
    content = content.replace("    location / {", proxy_config, 1)
    with open('/tmp/dieza.net.tmp', 'w') as f:
        f.write(content)
    import os
    os.system("sudo mv /tmp/dieza.net.tmp /etc/nginx/sites-available/dieza.net")
    os.system("sudo systemctl reload nginx")
    print("Nginx patched and reloaded.")
else:
    print("Already patched.")
