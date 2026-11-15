from pathlib import Path
import hashlib,shutil,subprocess,os
from datetime import datetime,timezone
root=Path('/root/sellbuybot');stage=Path('/tmp/veranda-readers-fix')
assert hashlib.sha256((root/'main.py').read_bytes()).hexdigest()=='8187a69dc6595caea3f3001e3ba31044b30249b55e86c1b656a6dd92fb29efb7','Source changed'
backup=Path('/root/sellbuybot-backups')/('parser-readers-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
backup.mkdir(mode=0o700)
for name in ('main.py','parser_readers.py'):
 compile((stage/name).read_text(),name,'exec')
 if (root/name).exists():shutil.copy2(root/name,backup/name)
 shutil.copy2(stage/name,root/(name+'.new'));os.chmod(root/(name+'.new'),0o644);os.replace(root/(name+'.new'),root/name)
subprocess.run(['systemctl','restart','sellbuybot.service'],check=True)
print('backup',backup)
print(subprocess.check_output(['systemctl','is-active','sellbuybot.service'],text=True).strip())
