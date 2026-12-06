"""Apply the narrow Go shadow feed hook to a copied live parser/main pair.

Usage: python patch_live_feed.py PARSER_IN MAIN_IN PARSER_OUT MAIN_OUT
The script requires exact anchors and aborts if the live code has drifted.
"""

import sys
from pathlib import Path


def replace_one(text, old, new):
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f'expected one exact anchor, got {count}: {old[:80]!r}')
    return text.replace(old, new)


parser_in, main_in, parser_out, main_out = map(Path, sys.argv[1:])
parser = parser_in.read_text()
main = main_in.read_text()

parser = replace_one(
    parser,
    'filter_brands=None, filter_categories=None, confirmed_at=None):\n'
    '    """Parse a message from a supplier source and update DB"""',
    'filter_brands=None, filter_categories=None, confirmed_at=None, message_id=0):\n'
    '    """Parse a message from a supplier source and update DB"""',
)
parser = replace_one(
    parser,
    '    if not items:\n        return 0\n\n    fb = [b.lower() for b in (filter_brands or [])]',
    '    # Shadow feed is best-effort and reads only explicitly active price sources.\n'
    '    from go_shadow_feed import emit_approved_message\n'
    '    await emit_approved_message(chat_id_int, message_id, text, confirmed_at, items)\n\n'
    '    if not items:\n        return 0\n\n    fb = [b.lower() for b in (filter_brands or [])]',
)
main = replace_one(
    main,
    'filter_categories=_filter_cats, confirmed_at=confirmed_at)\n'
    '            if count > 0:',
    'filter_categories=_filter_cats, confirmed_at=confirmed_at,\n'
    '                                                  message_id=message.id)\n'
    '            if count > 0:',
)
main = replace_one(
    main,
    '                    confirmed_at=confirmed_at,\n'
    '                )\n            except Exception as exc:',
    '                    confirmed_at=confirmed_at,\n'
    '                    message_id=message.id,\n'
    '                )\n            except Exception as exc:',
)
main = replace_one(
    main,
    'filter_brands=fb, filter_categories=fc, confirmed_at=confirmed_at) or 0',
    'filter_brands=fb, filter_categories=fc, confirmed_at=confirmed_at,\n'
    '                        message_id=m.id) or 0',
)
main = replace_one(
    main,
    'filter_categories=_lfc, confirmed_at=confirmed_at)\n'
    '                    await update_parser_message_link_hash',
    'filter_categories=_lfc, confirmed_at=confirmed_at,\n'
    '                                                         message_id=link["message_id"])\n'
    '                    await update_parser_message_link_hash',
)
main = replace_one(
    main,
    '                    count = await process_parser_excel_items(items, chat_title, message.chat.id,\n',
    '                    from go_shadow_feed import emit_approved_excel\n'
    '                    await emit_approved_excel(message.chat.id, message.id, doc.file_name,\n'
    '                                              buf, confirmed_at, items)\n'
    '                    count = await process_parser_excel_items(items, chat_title, message.chat.id,\n',
)
main = replace_one(
    main,
    '                        count = await process_parser_excel_items(parsed, chat_title, chat_id,\n',
    '                        from go_shadow_feed import emit_approved_excel\n'
    '                        await emit_approved_excel(chat_id, m.id, file.name, buf,\n'
    '                                                  confirmed_at, parsed)\n'
    '                        count = await process_parser_excel_items(parsed, chat_title, chat_id,\n',
)
parser_out.write_text(parser)
main_out.write_text(main)
