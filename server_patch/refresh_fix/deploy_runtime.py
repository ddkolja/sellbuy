from pathlib import Path
import hashlib,shutil,subprocess,os
from datetime import datetime,timezone
p=Path('/root/sellbuybot/main.py')
assert hashlib.sha256(p.read_bytes()).hexdigest()=='2cf9738cfac8f2e855ec35a795dd49992c53794d05c6e56d06bfaf1f613662bb', 'Source changed'
b=Path('/root/sellbuybot-backups')/('main-shared-runtime-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.py')
shutil.copy2(p,b)
new=Path('/tmp/veranda-refresh-fix/main.py')
compile(new.read_text(),'main.py','exec')
shutil.copy2(new,str(p)+'.new');os.chmod(str(p)+'.new',0o644);os.replace(str(p)+'.new',p)
subprocess.run(['systemctl','restart','sellbuybot.service'],check=True)
print('backup',b)
print(subprocess.check_output(['systemctl','is-active','sellbuybot.service'],text=True).strip())
