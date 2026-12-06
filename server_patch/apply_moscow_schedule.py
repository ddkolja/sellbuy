from pathlib import Path
import ast, re, datetime, shutil, subprocess
root=Path('/root/sellbuybot')
p=root/'main.py';c=root/'config.py'
s=p.read_text();config=c.read_text()
config,n=re.subn(r'(?m)^(PARSER_WORK_END\s*=\s*)\d+',r'\g<1>20',config);assert n==1
config,n=re.subn(r'(?m)^(PARSER_WORK_START\s*=\s*)\d+',r'\g<1>10',config);assert n==1
config,n=re.subn(r'(?m)^(PARSER_TZ\s*=\s*)["\'][^"\']+["\']',r'\g<1>"Europe/Moscow"',config);assert n==1
start=s.index('def _parser_schedule(');end=s.index('\n\nasync def poll_chats',start)
replacement='''def _parser_schedule(now=None) -> tuple[bool, int]:
    """Daily Moscow window, with sleep capped at its exact boundary."""
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    from math import ceil
    from config import (PARSER_TZ, PARSER_WORK_START, PARSER_WORK_END,
                        PARSER_PEAK_END, PARSER_SCAN_PEAK, PARSER_SCAN_NORMAL)
    tz = ZoneInfo(PARSER_TZ)
    now = datetime.now(tz) if now is None else now.astimezone(tz)
    opening = now.replace(hour=PARSER_WORK_START, minute=0, second=0, microsecond=0)
    closing = now.replace(hour=PARSER_WORK_END, minute=0, second=0, microsecond=0)
    if now < opening:
        return False, max(1, ceil((opening - now).total_seconds()))
    if now >= closing:
        return False, max(1, ceil((opening + timedelta(days=1) - now).total_seconds()))
    interval = PARSER_SCAN_PEAK if now.hour < PARSER_PEAK_END else PARSER_SCAN_NORMAL
    return True, min(interval, max(1, ceil((closing - now).total_seconds())))
'''
s=s[:start]+replacement+s[end:]
needle='if await is_parser_source(message.chat.id):\n';assert s.count(needle)==1
s=s.replace(needle,needle+'            if not force_reparse and not _parser_schedule()[0]:\n                return\n')
s,n=re.subn(r'async def _fallback_poll_sources\(failed: list\) -> None:', 'async def _fallback_poll_sources(failed: list, enforce_schedule=False) -> None:',s);assert n==1
needle='    for chat_id, src_id, chat_title, source_type, owner_uid in failed:\n';assert s.count(needle)==1
s=s.replace(needle,needle+'        if enforce_schedule and not _parser_schedule()[0]:\n            return\n')
needle='                async for m in cl.iter_messages(chat_id, limit=PARSER_SCAN_DEPTH):\n';assert s.count(needle)==1
s=s.replace(needle,needle+'                    if enforce_schedule and not _parser_schedule()[0]:\n                        return\n')
a=s.index('async def poll_chats():');b=s.index('async def poll_message_links():',a)
part=s[a:b].replace('await _fallback_poll_sources(failed_sources)','await _fallback_poll_sources(failed_sources, enforce_schedule=True)')
part=part.replace('await asyncio.sleep(sched_sleep)','await asyncio.sleep(min(_parser_schedule()[1], 1800))')
s=s[:a]+part+s[b:]
a=s.index('async def poll_message_links():');b=s.index('\n\n',s.index('await asyncio.sleep(1800)',a))
part=s[a:b].replace('    while True:\n','    while True:\n        active, delay = _parser_schedule()\n        if not active:\n            await asyncio.sleep(min(delay, 1800))\n            continue\n',1)
part=part.replace('            for link in links:\n','            for link in links:\n                if not _parser_schedule()[0]:\n                    break\n',1)
part=part.replace('await asyncio.sleep(1800)  # 30 минут','await asyncio.sleep(min(1800, _parser_schedule()[1]))')
s=s[:a]+part+s[b:]
compile(s,str(p),'exec');compile(config,str(c),'exec')
# Test actual function against a minimal config module: no Telegram, DB or exports.
import sys,types
settings=types.ModuleType('config')
for name,value in [('PARSER_TZ','Europe/Moscow'),('PARSER_WORK_START',10),('PARSER_WORK_END',20),('PARSER_PEAK_END',12),('PARSER_SCAN_PEAK',900),('PARSER_SCAN_NORMAL',900)]:setattr(settings,name,value)
sys.modules['config']=settings
ns={};exec(replacement,ns)
for stamp,expected in [('2026-09-10T06:59:59+00:00',(False,1)),('2026-09-10T07:00:00+00:00',(True,900)),('2026-09-10T16:59:59+00:00',(True,1)),('2026-09-10T17:00:00+00:00',(False,50400)),('2026-09-12T07:00:00+00:00',(True,900)),('2026-09-13T07:00:00+00:00',(True,900))]:
 assert ns['_parser_schedule'](datetime.datetime.fromisoformat(stamp))==expected,stamp
backup=Path('/root/sellbuybot-backups')/('moscow-window-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ'));backup.mkdir()
for file in [p,c]:shutil.copy2(file,backup/file.name)
p.write_text(s);c.write_text(config)
print('Six boundary/weekend tests passed. Backup:',backup,flush=True)
subprocess.run(['systemctl','restart','sellbuybot.service'],check=True)
subprocess.run(['systemctl','show','sellbuybot.service','-p','ActiveState','-p','SubState','-p','NRestarts'],check=True)
