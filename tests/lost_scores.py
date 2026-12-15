"""Assessments must not lose a student's work. Usage: python3 tests/lost_scores.py
Covers a double-tapped Done, leaving a test by accident, a score that couldn't be sent, and a server that never answers."""
import os, sys, json, threading, http.server, functools
from playwright.sync_api import sync_playwright
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); fails = []
def ok(c, m):
    print(('PASS ' if c else 'FAIL ') + m)
    if not c: fails.append(m)
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT); H.log_message = lambda *a: None
http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
U = f'http://127.0.0.1:{srv.server_address[1]}/index.html'; ID = '0123456789abcdef0123'; LINK = U + '?inst=Trumpet&test=' + ID
mode = {'v': 'fail'}; got = []
def dojo(r):
    if mode['v'] == 'fail': return r.abort()
    if mode['v'] == 'hang': return None
    got.append(json.loads(r.request.post_data)); r.fulfill(status=200, content_type='application/json', body=json.dumps({'success': True}), headers={'Access-Control-Allow-Origin': '*'})
ANSWER = """()=>{ const G=KS.G; if(G.mode===4){ document.querySelectorAll('#staff .tap').forEach((t,i)=>{ if(KS.G.notes[i].val!==0 && !KS.G.picked.has(i)) document.querySelectorAll('#staff .tap')[i].dispatchEvent(new MouseEvent('click',{bubbles:true})); }); }
  else { const n=G.notes[G.cur]; KS.submit(KS.letterOf(n.step), n.val); } }"""
def finish(pg):
    for _ in range(80):
        if pg.evaluate("()=>!KS.G"): return
        pg.evaluate(ANSWER)
        if pg.evaluate("()=>KS.G&&KS.G.mode===4"): pg.wait_for_timeout(750); pg.click('#checkBtn')
        pg.wait_for_timeout(260)
with sync_playwright() as p:
    b = p.chromium.launch(channel='chromium'); c = b.new_context(viewport={'width': 1024, 'height': 768}); errs = []
    def page():
        g = c.new_page(); g.on('pageerror', lambda e: errs.append(str(e))); g.route('https://script.google.com/**', dojo); return g
    pg = page(); pg.goto(LINK); pg.wait_for_selector('.mode')
    # a double-tapped Done must not hand in the next set blank
    pg.evaluate("()=>KS.startTest(4)"); pg.evaluate(ANSWER); pg.wait_for_timeout(750); pg.dblclick('#checkBtn'); pg.wait_for_timeout(300)
    ok(pg.evaluate("()=>KS.A.results.length") == 8, 'double-tapping Done only turns in one set')
    pg.wait_for_timeout(750); pg.click('#checkBtn'); ok(pg.evaluate("()=>KS.A && KS.A.results.length") == 8, 'Done with nothing tapped asks the student to tap notes first')
    # leaving by accident
    pg.keyboard.press('Escape'); ok(pg.evaluate("()=>!!KS.A"), 'Esc during a test does not throw it away')
    if pg.is_visible('#chooser'): pg.click('#chooser button:has-text("Keep going")')
    pg.click('#homeBtn'); ok(pg.evaluate("()=>!!KS.A") and pg.is_visible('#chooser'), 'the Modes button asks before quitting a test')
    if pg.is_visible('#chooser'): pg.click('#chooser button:has-text("Quit this test")')
    ok(pg.evaluate("()=>!KS.A") and pg.is_visible('#home'), 'quitting works when it is on purpose')
    # the score can't be sent, then the page is closed and the link reopened later
    pg.evaluate("()=>KS.startTest(1)"); finish(pg); pg.wait_for_selector('#saveBox.bad', timeout=8000); pg.close()
    mode['v'] = 'ok'; pg = page(); pg.goto(U); pg.wait_for_timeout(1200)
    ok(len(got) == 1 and got[0]['score'] == 16 and got[0]['kind'] == 'mode1' and got[0]['t'] == ID, 'an unsent score is turned in the next time the trainer opens')
    ok('turned in' in pg.inner_text('#home').lower(), 'the student is told the saved score went in')
    pg.reload(); pg.wait_for_timeout(800); ok(len(got) == 1, 'it is only sent once'); pg.close()
    # the server never answers
    mode['v'] = 'hang'; pg = page(); pg.clock.install(); pg.goto(LINK.replace(ID, 'f' * 20)); pg.evaluate("()=>KS.startTest(1)")
    for _ in range(16): pg.evaluate(ANSWER); pg.clock.run_for(300)
    pg.clock.run_for(40000); ok(pg.is_visible('#saveBox >> text=Try again'), 'a server that never answers ends in a Try again button'); mode['v'] = 'ok'
    if pg.is_visible('#saveBox >> text=Try again'):
        pg.evaluate("()=>document.querySelector('#saveBox button').click()")
        for _ in range(20):
            pg.clock.run_for(100); pg.evaluate("()=>1")
            if pg.evaluate("()=>document.querySelector('#saveBox').classList.contains('ok')"): break
        ok(len(got) == 2 and pg.evaluate("()=>document.querySelector('#saveBox').classList.contains('ok') && !localStorage.getItem('ksTrainer.unsent')"), 'Try again turns the score in and clears the saved copy')
    ok(not errs, f'no page errors {errs[:3]}'); b.close()
print(f'\n{len(fails)} failure(s)'); sys.exit(1 if fails else 0)
