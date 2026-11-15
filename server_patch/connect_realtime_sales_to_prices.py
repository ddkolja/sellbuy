from datetime import datetime
from pathlib import Path
import shutil


path = Path("/root/sellbuybot/main.py")
stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
backup = Path(f"/root/sellbuybot-backups/realtime-prices-{stamp}")
backup.mkdir(parents=True, exist_ok=True)
shutil.copy2(path, backup / path.name)

text = path.read_text(encoding="utf-8")
old = '''        logger.info(f"📨 [{classified['msg_type'].upper()}] {classified.get('brand','')} {classified.get('product','')} | chat={message.chat.id}")

        users = await get_all_radar_users()
'''
new = '''        logger.info(f"📨 [{classified['msg_type'].upper()}] {classified.get('brand','')} {classified.get('product','')} | chat={message.chat.id}")

        # Реальные объявления «Продам» из читаемых радаром чатов также питают
        # прайс-каталог. WTB/спам/сервисные сообщения сюда не попадают.
        if classified["msg_type"] == "wts" and classified["is_spam"] == 0:
            try:
                from parser_module import process_parser_message
                confirmed_at = (
                    message.date.isoformat()
                    if getattr(message, "date", None)
                    else None
                )
                await process_parser_message(
                    text,
                    getattr(message.chat, "title", "") or str(message.chat.id),
                    message.chat.id,
                    confirmed_at=confirmed_at,
                )
            except Exception as exc:
                logger.error(f"Realtime price ingestion failed: {exc}")

        users = await get_all_radar_users()
'''
count = text.count(old)
if count != 1:
    raise RuntimeError(f"Expected one realtime insertion point, got {count}")
path.write_text(text.replace(old, new), encoding="utf-8")
print(f"Connected realtime WTS messages to parser prices. Backup: {backup}")
