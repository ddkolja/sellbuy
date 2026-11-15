import ast, asyncio, unittest, sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from pathlib import Path
source=ast.parse(Path(__file__).with_name('sessions.py').read_text())
ns={'os':__import__('os'),'_session_path':lambda uid:'missing', 'TelegramClient':None, 'API_ID':0, 'API_HASH':''}
exec(compile(ast.Module(body=[n for n in source.body if isinstance(n,ast.AsyncFunctionDef) and n.name in {'_matches_account','_verify_account','is_authorised'}],type_ignores=[]),'sessions.py','exec'),ns)
class Tests(unittest.IsolatedAsyncioTestCase):
 async def test_wrong_account_rejected(self):
  c=SimpleNamespace(get_me=AsyncMock(return_value=SimpleNamespace(id=2)),disconnect=AsyncMock())
  with self.assertRaises(ValueError):await ns['_verify_account'](c,1)
 async def test_right_account_accepted(self):
  c=SimpleNamespace(get_me=AsyncMock(return_value=SimpleNamespace(id=1)))
  await ns['_verify_account'](c,1)
 async def test_live_unauthorized_not_reported_connected(self):
  c=SimpleNamespace(is_user_authorized=AsyncMock(return_value=False))
  with patch.dict(sys.modules,{'main':SimpleNamespace(_helper_clients={1:c})}):
   self.assertFalse(await ns['is_authorised'](1))
 async def test_live_wrong_account_not_reported_connected(self):
  c=SimpleNamespace(is_user_authorized=AsyncMock(return_value=True),get_me=AsyncMock(return_value=SimpleNamespace(id=2)))
  with patch.dict(sys.modules,{'main':SimpleNamespace(_helper_clients={1:c})}):
   self.assertFalse(await ns['is_authorised'](1))
 async def test_locked_file_not_reported_connected(self):
  c=SimpleNamespace(connect=AsyncMock(side_effect=__import__('sqlite3').OperationalError('database is locked')),disconnect=AsyncMock())
  with patch.dict(ns,{'TelegramClient':lambda *a:c}),patch('os.path.exists',return_value=True):
   self.assertFalse(await ns['is_authorised'](1))
  c.disconnect.assert_awaited_once()
unittest.main()
