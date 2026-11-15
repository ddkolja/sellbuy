import ast,asyncio,sqlite3,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace,ModuleType
from unittest.mock import AsyncMock,patch
import aiosqlite

class RefreshTests(unittest.IsolatedAsyncioTestCase):
 async def scenario(self,primary_ok):
  with tempfile.TemporaryDirectory() as tmp:
   path=str(Path(tmp)/'database.db')
   c=sqlite3.connect(path)
   c.execute('create table parser_sources(id integer, chat_id integer, chat_title text, is_active integer, access_error text)')
   c.execute("insert into parser_sources values(1,123,'Supplier',1,'old error')");c.commit();c.close()
   source={'id':1,'chat_id':123,'chat_title':'Supplier','is_active':1,'source_type':'new'}
   async def history(*a,**k):
    if not primary_ok:raise ValueError('no access')
    yield object()
   async def fallback(failed):
    # Other session also lacks access; persist the actual result.
    with sqlite3.connect(path) as c:c.execute("update parser_sources set access_error='no access'")
   exporter=AsyncMock(return_value=(True,'ok'))
   database=ModuleType('database');database.get_parser_sources=AsyncMock(return_value=[source])
   parser=ModuleType('parser_module');parser.run_export=exporter
   config=ModuleType('config');config.PARSER_SCAN_DEPTH=10
   sqlite=ModuleType('aiosqlite');sqlite.Row=aiosqlite.Row;sqlite.connect=lambda _:aiosqlite.connect(path)
   scope={'_refresh_peer_cache':AsyncMock(),'_get_helper_clients':AsyncMock(return_value={99:object()}),
    '_load_users_map':AsyncMock(return_value={}), '_owner_uid_for_source':lambda *a:42,
    'userbot':SimpleNamespace(get_chat_history=history), 'process_chat_message':AsyncMock(),
    '_fallback_poll_sources':fallback}
   tree=ast.parse(Path(__file__).with_name('main.py').read_text());node=next(n for n in tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='force_refresh_all')
   exec(compile(ast.Module(body=[node],type_ignores=[]),'main.py','exec'),scope)
   with patch.dict('sys.modules',{'database':database,'parser_module':parser,'config':config,'aiosqlite':sqlite}),patch('os.path.exists',return_value=True):
    result=await scope['force_refresh_all']()
   if primary_ok:
    self.assertEqual(result['updated'],['Supplier']);self.assertEqual(result['failed'],[])
    exporter.assert_awaited_once()
   else:
    self.assertEqual(result['updated'],[]);self.assertEqual(result['failed'],['Supplier'])
    self.assertFalse(result['exported']);exporter.assert_not_awaited()
 async def test_expired_owner_file_does_not_skip_working_primary(self):await self.scenario(True)
 async def test_all_failed_does_not_export_existing_database(self):await self.scenario(False)

if __name__=='__main__':unittest.main()
