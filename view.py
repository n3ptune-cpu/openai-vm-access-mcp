"""Private graphical session for the Dev VM. No TCP listener."""
import base64, json, os, re, socket, subprocess as sp, sys, time, tempfile
from pathlib import Path
from urllib.parse import urlsplit
SOCK='/run/nsx-view.sock'
def rpc(action,value='',x=0,y=0):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(45)
        s.connect(SOCK)
        s.sendall(json.dumps(dict(action=action,value=value,x=x,y=y)).encode()+b'\n')
        line=s.makefile('rb').readline(9_000_000)
        return json.loads(line)

def serve(listener):
    from playwright.sync_api import sync_playwright
    pw=pw_start=None
    def tool(*args):
        return sp.check_output(args,timeout=8,stderr=sp.DEVNULL)
    def act(action,value='',x=0,y=0):
        nonlocal pw,pw_start
        if not isinstance(value,str) or len(value)>4096: raise ValueError('Invalid text length')
        if action=='status':
            return dict(display=os.environ['DISPLAY'],windows=tool('xdotool','getdisplaygeometry').decode().strip())
        if action=='screen':
            with tempfile.TemporaryDirectory() as d:
                p=Path(d)/'screen.png'
                tool('scrot',str(p))
                return dict(png=base64.b64encode(p.read_bytes()).decode())
        if action in ('click','right_click','move','type','key','scroll_up','scroll_down','terminal','files'):
            if action in ('click','right_click','move'):
                if not (0<=x<1280 and 0<=y<800): raise ValueError('Outside 1280x800')
                tool('xdotool','mousemove',str(x),str(y))
                if action!='move': tool('xdotool','click','1' if action=='click' else '3')
            elif action=='type': tool('xdotool','type','--clearmodifiers','--delay','1','--',value)
            elif action=='key':
                if not re.fullmatch(r'[A-Za-z0-9_+]{1,60}',value): raise ValueError('Invalid key')
                tool('xdotool','key','--clearmodifiers',value)
            elif action.startswith('scroll'): tool('xdotool','click','--repeat','4','4' if action=='scroll_up' else '5')
            else:
                sp.Popen(['xfce4-terminal','--disable-server'] if action=='terminal' else ['thunar'],stdout=sp.DEVNULL,stderr=sp.DEVNULL)
            time.sleep(.25)
            return dict(action=action)
        if action=='close':
            if pw: pw.close()
            pw=None
            return dict(closed=True)
        if action not in ('goto','view','links','follow','back'): raise ValueError('Unknown action')
        if action=='goto' and (urlsplit(value).scheme not in ('http','https') or not urlsplit(value).hostname): raise ValueError('Expected HTTP(S) URL')
        if not pw_start: pw_start=sync_playwright().start()
        if not pw or not pw.is_connected():
            pw=pw_start.chromium.launch(executable_path='/usr/bin/chromium',headless=False,chromium_sandbox=True,args=['--window-size=1240,740'])
            pw.new_page(no_viewport=True,accept_downloads=False)
        ctx=pw.contexts[0] if pw.contexts else pw.new_context(no_viewport=True,accept_downloads=False)
        page=ctx.pages[-1] if ctx.pages else ctx.new_page()
        page.set_default_timeout(12000)
        if action=='goto': page.goto(value,wait_until='domcontentloaded')
        if action=='back': page.go_back(wait_until='domcontentloaded')
        if action=='follow': page.get_by_role('link',name=value,exact=True).first.click()
        if action=='links':
            return dict(url=page.url,links=page.locator('a').evaluate_all("a=>a.slice(0,60).map(e=>[e.innerText.slice(0,90),e.href.slice(0,300)])"))
        return dict(url=page.url,title=page.title(),text=page.locator('body').inner_text()[:5500])
    while True:
        c,_=listener.accept()
        with c:
            c.settimeout(10)
            try:
                req=json.loads(c.makefile('rb').readline(32000))
                data=act(**req)
            except Exception as e: data=dict(error=str(e)[:800])
            try:c.sendall(json.dumps(data).encode()+b'\n')
            except OSError:pass

if __name__=='__main__':
    if sys.argv[1:]==['--serve']:
        listener=socket.socket(fileno=3)
        import secrets
        os.environ['DISPLAY']=':97'
        os.environ['XAUTHORITY']=os.path.join(os.environ['XDG_RUNTIME_DIR'],'agent.Xauthority')
        Path(os.environ['XAUTHORITY']).touch(mode=0o600)
        sp.run(['xauth','-q'],input='add :97 . '+secrets.token_hex(16)+'\n',text=True,check=True)
        xv=sp.Popen(['Xvfb',':97','-screen','0','1280x800x24','-nolisten','tcp','-auth',os.environ['XAUTHORITY']])
        for i in range(60):
            if xv.poll() is not None: raise RuntimeError('Xvfb stopped')
            if sp.run(['xdpyinfo'],stdout=sp.DEVNULL,stderr=sp.DEVNULL).returncode==0:break
            time.sleep(.1)
        else: raise RuntimeError('Xvfb did not start')
        sp.Popen(['dbus-run-session','--','xfce4-session'],stdout=sp.DEVNULL,stderr=sp.DEVNULL)
        time.sleep(2)
        listener.settimeout(900)
        try: serve(listener)
        except socket.timeout: pass
    elif sys.argv[1:]==['--test']:
        with tempfile.TemporaryDirectory() as d:
            SOCK=d+'/check'
            s=socket.socket(socket.AF_UNIX)
            s.bind(SOCK);s.listen()
            pid=os.fork()
            if pid==0: serve(s);os._exit(0)
            try:
                for a,v in [('status',''),('goto','https://example.com'),('screen',''),('close','')]:
                    r=rpc(a,v)
                    if 'png' in r: r={'PNG bytes':len(base64.b64decode(r['png']))}
                    print(a,str(r)[:420],flush=True)
            finally: os.kill(pid,15);os.waitpid(pid,0)
    else:
        args=sys.argv[1:]
        if not args: sys.exit('Specify an action')
        r=rpc(args[0],args[1] if len(args)>1 else '',*(int(i) for i in args[2:4]))
        if 'png' in r:
            with tempfile.NamedTemporaryFile(dir='screenshots',suffix='.png',delete=False) as f:
                f.write(base64.b64decode(r['png']));print(f.name)
        else: print(json.dumps(r))
