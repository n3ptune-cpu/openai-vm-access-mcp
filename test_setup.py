import asyncio
import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import json
import runpy
import datetime
import os
with patch('runpy.run_path', return_value={'rpc': None}):
    import server
worker = runpy.run_path('dev-vm-command-policy-worker')
runner = runpy.run_path('approve-dev-vm-command')


class TestSetup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for obj,attr in [(server,'WORKSPACE')]:
            p = patch.object(obj,attr,self.root)
            p.start()
            self.addCleanup(p.stop)

    def test_workspace(self):
        server.write_file('note','hello')
        self.assertEqual(server.read_file('note'),'hello')
        (self.root/'link').symlink_to('/etc')
        for bad in ['../bad','/etc/passwd','link/passwd']:
            with self.assertRaises((ValueError,PermissionError)):
                server.safe_path(bad)

    def test_chunks(self):
        server.upload_file_chunk('bin','YWJj',0,3,True)
        self.assertEqual((self.root/'bin').read_bytes(),b'abc')

    def test_policy(self):
        p=json.loads(Path('policy.json').read_text())['auto_approve']
        cwd='/home/llm-user/workspace'
        for cmd in ['git status','python3 test.py','python3 -m pytest','go test ./...','make','npm run build','cat README.md','curl https://example.com']:
            with self.subTest(cmd=cmd):
                self.assertTrue(worker['classify'](cmd,cwd,p)[0])
        for cmd in ['git push','sudo id','apt install git','python3 -c print(1)','npm install','systemctl restart dev-vm-mcp','make && git push','rm /etc/hosts']:
            with self.subTest(cmd=cmd):
                self.assertFalse(worker['classify'](cmd,cwd,p)[0])
        self.assertFalse(worker['classify']('git status','/',p)[0])

    def test_reject(self):
        key='a'*32
        req=self.root/(key+'.json')
        result=self.root/'results'
        result.mkdir()
        payload=dict(id=key,command='git push',cwd=str(self.root),
                     created_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
        req.write_text(json.dumps(payload))
        decide=runner['decide']
        with patch.dict(decide.__globals__,REQUESTS=str(self.root),RESULTS=str(result),REQUEST_UID=os.getuid()), patch('builtins.input',return_value='REJECT'), patch('subprocess.run') as check, patch('os.chown'):
            check.return_value.returncode=0
            decide(key,False)
            self.assertFalse(req.exists())
            self.assertEqual(json.loads((result/req.name).read_text())['status'],'rejected')

    def test_bad_id(self):
        with self.assertRaises(ValueError):
            server.get_command_result('../bad')

    def test_runner(self):
        with patch.dict(runner['decide'].__globals__,load_request=lambda key:dict(command='pwd',cwd='/tmp'),save_result=lambda *args:None), patch('builtins.input',return_value='APPROVE'), patch('os.unlink'), patch('subprocess.Popen',side_effect=RuntimeError('mock launch')) as launch:
            with self.assertRaisesRegex(RuntimeError,'mock launch'):
                runner['decide']('b'*32,True)
            argv=launch.call_args.args[0]
            for option in ['--property=User=llm-user','--property=NoNewPrivileges=yes','--property=RuntimeMaxSec=1800s','--property=CapabilityBoundingSet=']:
                self.assertIn(option,argv)

    def test_viewer(self):
        async def verify():
            tools={t.name:t for t in await server.mcp.list_tools()}
            name='show_desktop_screenshot'
            uri=tools[name].meta['ui']['resourceUri']
            self.assertIn(uri,[str(r.uri) for r in await server.mcp.list_resources()])
            self.assertIn('ui/notifications/tool-result',server.nsx_viewer())
            with patch.object(server,'_view_call',return_value={'png':'YWJj'}):
                result=await server.mcp.call_tool(name,{})
                self.assertEqual(result.content[0].data,result.meta['preview'])
        asyncio.run(verify())
