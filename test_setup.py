import asyncio
import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import commands
import server


class TestSetup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for obj,attr in [(server,'WORKSPACE'),(commands,'ROOT'),(commands,'QUEUE')]:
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
        self.assertEqual(commands.request_command('pwd')['exit_code'],0)
        for cmd,decision in [('ls; echo test','deny'),('echo test','approve')]:
            key=commands.request_command(cmd)['request_id']
            self.assertEqual(commands.get_command_result(key)['status'],'not_ready')
            with patch('builtins.input',return_value=decision),patch('os.getuid',return_value=1234):
                commands.review(key)
            self.assertEqual(commands.get_command_result(key)['status'],
                             'denied' if decision=='deny' else 'completed')

    def test_viewer(self):
        async def verify():
            tools={t.name:t for t in await server.mcp.list_tools()}
            name='show_desktop_screenshot'
            uri=tools[name].meta['ui']['resourceUri']
            self.assertIn(uri,[str(r.uri) for r in await server.mcp.list_resources()])
            self.assertIn('ui/notifications/tool-result',server.desktop_viewer())
            with patch.object(server,'_view_call',return_value={'png':'YWJj'}):
                result=await server.mcp.call_tool(name,{})
                self.assertEqual(result.content[0].data,result.meta['png'])
        asyncio.run(verify())
