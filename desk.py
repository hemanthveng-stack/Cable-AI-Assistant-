"""CableDesk. Python 3.10+ standard library."""
from contextlib import contextmanager, closing
import argparse, base64, hashlib, hmac, json, os, re, sqlite3, threading, time
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZIP_DEFLATED

os.umask(0o077)
env = os.environ
fields = ['Issue','Name','Callback','House and street','Locality','Landmark']
questions = [
 'మీ కేబుల్ టీవీలో ఏం సమస్య వస్తోందో చెబుతారా?',
 'మీ పేరు చెప్పగలరా?',
 'మా టెక్నీషియన్ మీకు ఏ నంబరుకు ఫోన్ చేయాలి? పది అంకెలు ఒక్కొక్కటిగా చెప్పండి లేదా కీప్యాడ్‌లో నొక్కండి.',
 'మీ ఇంటి నంబరు, వీధి పేరుతో సహా పూర్తి చిరునామా చెబుతారా?',
 'విజయవాడలో మీది ఏ ఏరియా?',
 'మీ ఇంటి దగ్గర సులభంగా గుర్తుపట్టగల ప్రదేశం ఏదైనా ఉందా?']
intro = 'నమస్కారం! విజయవాడ కేబుల్ సేవలకు స్వాగతం. నేను ఏఐ సహాయకురాలిని. రిపేరు కోసం మీ వివరాలు నమోదు చేసి మా టెక్నీషియన్లకు పంపిస్తాను. '
numbers = 'సున్నా ఒకటి రెండు మూడు నాలుగు ఐదు ఆరు ఏడు ఎనిమిది తొమ్మిది'.split()
words = {w:str(i) for seq in [numbers,'zero one two three four five six seven eight nine'.split(),'జీరో వన్ టూ త్రీ ఫోర్ ఫైవ్ సిక్స్ సెవెన్ ఎయిట్ నైన్'.split()] for i,w in enumerate(seq)}

def phone(s):
    s = ''.join(words.get(x,x) for x in re.split(r'[ ,.+()-]+',s.lower()))
    s = ''.join(str(int(x)) if x.isdecimal() else x for x in s)
    return s[-10:] if re.fullmatch(r'(?:91)?[6-9][0-9]{9}',s) else ''

def now():
    return datetime.now(timezone(timedelta(hours=5,minutes=30))).isoformat(timespec='seconds')

def code(i):
    return f'VJA-{i:05d}'

def prompt(k,a):
    if k < 6:
        return questions[k]
    if k == 7:
        return 'ఏ వివరాన్ని మార్చాలి? సమస్యకు ఒకటి, పేరుకు రెండు, ఫోన్ నంబరుకు మూడు, చిరునామాకు నాలుగు, ఏరియాకు ఐదు, గుర్తుకు ఆరు నొక్కండి లేదా చెప్పండి.'
    issue,name,tel,addr,area,mark = a
    digits = ', '.join(numbers[int(x)] for x in tel)
    return (f'{name} గారూ, మీరు చెప్పిన సమస్య {issue}. ఫోన్ నంబరు {digits}. '
            f'చిరునామా {addr}, {area}, విజయవాడ. దగ్గరి గుర్తు {mark}. '
            'ఈ వివరాలన్నీ సరైనవేనా? సరైతే అవును అనండి లేదా ఒకటి నొక్కండి. మార్పు కోసం కాదు అనండి లేదా రెండు నొక్కండి.')

def message(i,a):
    return code(i)+' | Vijayawada cable repair\n'+'\n'.join(f'{x}: {y}' for x,y in zip(fields,a))+'\nReply DONE '+code(i)

class Desk:
    def __init__(self,path,mode='mock',recover=True,routes=None):
        self.routes = routes or {}
        self.path = Path(path)
        self.path.mkdir(parents=True,exist_ok=True)
        self.mode = mode
        self.lock = threading.Lock()
        with self.db() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS calls(sid PRIMARY KEY,n,k,a,errors,reply);
            CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY AUTOINCREMENT,sid UNIQUE,created,a,done DEFAULT '',tech DEFAULT '',route,state,tries DEFAULT 0,due DEFAULT 0,mid UNIQUE,destination DEFAULT '');
            CREATE TABLE IF NOT EXISTS events(eid PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS dirty(x PRIMARY KEY);

            INSERT OR IGNORE INTO dirty VALUES(1);
            """)

            if 'destination' not in [r[1] for r in c.execute('pragma table_info(tickets)')]:
                c.execute("ALTER TABLE tickets ADD COLUMN destination DEFAULT ''")
            if recover:
                c.execute("UPDATE tickets SET state='review' WHERE state='sending'")

    @contextmanager
    def db(self):
        c = sqlite3.connect(self.path/'desk.sqlite',timeout=5)
        c.row_factory = sqlite3.Row
        with closing(c), c:
            yield c

    def turn(self,sid,n,s=''):
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            row = c.execute('SELECT * FROM calls WHERE sid=?',(sid,)).fetchone()
            if row and (n<=row['n'] or row['k']==8):
                return json.loads(row['reply'])
            if n != (row['n']+1 if row else 0):
                raise ValueError()
            s = re.sub(r'\s+',' ',s).strip().strip('.,?!। ').lower() if row and row['k']>=6 else ' '.join(s.split())
            s = ''.join(x for x in s if x.isprintable() or x in '\u200c\u200d')
            a = json.loads(row['a']) if row else ['']*6
            k,errors = (row['k'],row['errors']) if row else (0,0)
            old = k
            if row and k<6 and 0<len(s)<=160:
                value = phone(s) if k==2 else s
                if value:
                    a[k] = value
                    k = a.index('') if '' in a else 6
            elif k==6 and s in ('అవును','అవునండి','సరే','సరైనవే','కరెక్ట్','yes','1','ఒకటి'):
                dest = self.routes.get(a[4].casefold(),self.routes.get('*','')) if self.mode=='direct' else ''
                i = c.execute("INSERT INTO tickets(sid,created,a,route,state,destination) VALUES(?,?,?,?,?,?)",
                              (sid,now(),json.dumps(a),self.mode,'manual' if self.mode=='manual' else 'pending',dest)).lastrowid
                c.execute('INSERT OR IGNORE INTO dirty VALUES(1)')
                k = 8
                speech = 'మీ ఫిర్యాదు నమోదైంది. మీ ఫిర్యాదు నంబరు వి జె ఎ, '+', '.join(numbers[int(x)] for x in code(i)[4:])+'. ధన్యవాదాలు.'
            elif k==6 and s in ('కాదు','లేదండి','లేదు','మార్చాలి','no','2','రెండు'):
                k = 7
            elif k==7:
                for j,aliases in enumerate(['సమస్య issue','పేరు name','ఫోన్ నంబరు నంబర్ callback phone','చిరునామా అడ్రస్ address','ఏరియా ప్రాంతం locality','గుర్తు ల్యాండ్‌మార్క్ landmark']):
                    if s in aliases.split()+[numbers[j+1],str(j+1)]:
                        k = j
            errors = errors+1 if row and old==k else 0
            if errors>=4:
                k,speech = 8,'క్షమించండి. మీ ఫిర్యాదు నమోదు కాలేదు. దయచేసి మళ్లీ ఫోన్ చేయండి.'
            if k!=8:
                speech = (intro if not row else 'క్షమించండి, మరోసారి చెప్పండి. ' if errors else '')+prompt(k,a)
            reply = [n+1,k,speech]
            c.execute('INSERT OR REPLACE INTO calls VALUES(?,?,?,?,?,?)',(sid,n,k,json.dumps(a),errors,json.dumps(reply)))
            return reply

    def done(self,i,tech,eid,route):
        with self.db() as c:
            if c.execute('INSERT OR IGNORE INTO events VALUES(?)',(eid,)).rowcount and c.execute(
              "UPDATE tickets SET done=?,tech=? WHERE id=? AND route=? AND done=''",(now(),tech,i,route)).rowcount:
                c.execute('INSERT OR IGNORE INTO dirty VALUES(1)')
                return True
        return False

    def webhook(self,p,group,allowed):
        for e in p['entry']:
            for change in e['changes']:
                v = change['value']
                for m in v.get('messages',[]):
                    if m.get('group_id')!=group or not m.get('from') or (group and m['from'] not in allowed):
                        continue
                    t = m.get('text',{}).get('body','').strip()
                    found = re.fullmatch(r'done\s+VJA-(\d{5,10})',t,re.I)
                    parent = m.get('context',{}).get('id')
                    if parent:
                        with self.db() as c:
                            r = c.execute('SELECT id FROM tickets WHERE mid=?',(parent,)).fetchone()
                        if not r or (found and int(found[1])!=r[0]):
                            continue
                    if found or (parent and t.lower()=='done'):
                        ticket = int(found[1]) if found else r[0]
                        if not group:
                            with self.db() as c:
                                if not c.execute('SELECT 1 FROM tickets WHERE id=? AND destination=?',(ticket,m['from'])).fetchone():
                                    continue
                        self.done(ticket,m['from'],m['id'],'group' if group else 'direct')
                for st in v.get('statuses',[]):
                    if st['status']=='failed':
                        with self.db() as c:
                            c.execute("UPDATE tickets SET state='review' WHERE mid=?",(st['id'],))
                            c.execute('INSERT OR IGNORE INTO dirty VALUES(1)')

    def send_one(self,send):
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            r = c.execute("SELECT * FROM tickets WHERE route=? AND state='pending' AND due<=? AND done='' ORDER BY id LIMIT 1",(self.mode,time.time())).fetchone()
            if not r:
                return False
            i = r['id']
            c.execute("UPDATE tickets SET state='sending',tries=tries+1 WHERE id=?",(i,))
        mid,state = None,'review'
        try:
            a = json.loads(r['a'])
            mid = send(i,a,r['destination']) if self.mode=='direct' else send(i,message(i,a))
            if mid:
                state = 'mocked' if self.mode=='mock' else 'accepted'
        except HTTPError as ex:
            ex.close()
            if ex.code==429 and r['tries']<5:
                state = 'pending'
        except Exception:
            pass # ambiguous acceptance, never resend blindly
        with self.db() as c:
            c.execute("UPDATE tickets SET state=?,mid=?,due=? WHERE id=?",(state,mid,time.time()+30*2**r['tries'],i))
            c.execute('INSERT OR IGNORE INTO dirty VALUES(1)')
        return True

    def export(self):
        with self.lock,self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            if not c.execute('DELETE FROM dirty').rowcount:
                return
            rows = [['Ticket','Created IST',*fields,'Status','Completed IST','Technician','Route','Dispatch','Attempts','Message ID','Recipient']]
            for r in c.execute('SELECT * FROM tickets ORDER BY id'):
                rows.append([code(r['id']),r['created'],*json.loads(r['a']),'Done' if r['done'] else 'Open',r['done'],r['tech'],r['route'],r['state'],str(r['tries']),r['mid'] or '',r['destination']])
            tmp = self.path/'tickets.tmp'
            workbook(tmp,rows)
            tmp.replace(self.path/'tickets.xlsx')

def workbook(path,rows):
    ns = 'http://schemas.openxmlformats.org/'
    doc = ns+'officeDocument/2006/relationships'
    sheet = ns+'spreadsheetml/2006/main'
    def rel(kind,target):
        return f'<Relationships xmlns="{ns}package/2006/relationships"><Relationship Id="rId1" Type="{doc}/{kind}" Target="{target}"/></Relationships>'
    with ZipFile(path,'w',ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml',f'''<Types xmlns="{ns}package/2006/content-types">
        <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
        <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
        <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>''')
        z.writestr('_rels/.rels',rel('officeDocument','xl/workbook.xml'))
        z.writestr('xl/_rels/workbook.xml.rels',rel('worksheet','worksheets/sheet1.xml'))
        z.writestr('xl/workbook.xml',f'<workbook xmlns="{sheet}" xmlns:r="{doc}"><sheets><sheet name="Complaints" sheetId="1" r:id="rId1"/></sheets></workbook>')
        body = ''.join('<row>'+''.join(f'<c t="inlineStr"><is><t>{escape(x)}</t></is></c>' for x in row)+'</row>' for row in rows)
        z.writestr('xl/worksheets/sheet1.xml',f'<worksheet xmlns="{sheet}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" state="frozen"/></sheetView></sheetViews><cols><col min="1" max="16" width="27" customWidth="1"/></cols><sheetData>{body}</sheetData><autoFilter ref="A1:P{len(rows)}"/></worksheet>')

def clips():
    for text in [intro+questions[0],*questions,prompt(7,[])]:
        yield hashlib.sha256(text.encode()).hexdigest()[:20]+'.wav',text

def twiml(reply):
    n,k,s = reply
    say = f'<Say language="te-IN" voice="Google.te-IN-Standard-C">{escape(s)}</Say>'
    if env.get('TTS')=='indic':
        for name,text in clips():
            if s==text and (Path('audio')/name).is_file():
                say = f'<Play>{escape(env["BASE_URL"])}/audio/{name}</Play>'
    if k==8:
        return '<Response>'+say+'<Hangup/></Response>'
    inp = f'input="dtmf speech" numDigits="{10 if k==2 else 1}"' if k in (2,6,7) else 'input="speech"'
    return f'<Response><Gather {inp} language="te-IN" speechModel="googlev2_long" speechTimeout="2" timeout="7" actionOnEmptyResult="true" action="/voice/{n}" method="POST">{say}</Gather></Response>'

def signature(url,data,token):
    raw = url+''.join(k+v for k in sorted(data) for v in sorted(set(data[k])))
    return base64.b64encode(hmac.digest(token.encode(),raw.encode(),'sha1')).decode()

def deliver(i,body,dest=None):
    if dest:
        params = [dict(type='text',text=x) for x in [code(i),*body]]
        template = dict(name=env['WA_TEMPLATE'],language=dict(code=env.get('WA_LANG','en')),
                        components=[dict(type='body',parameters=params)])
        data = dict(messaging_product='whatsapp',recipient_type='individual',to=dest,type='template',template=template)
    else:
        data = dict(messaging_product='whatsapp',recipient_type='group',to=env['GROUP_ID'],type='text',text=dict(body=body))
    req = Request('https://waba-v2.360dialog.io/messages',json.dumps(data).encode(),
                  {'Content-Type':'application/json','D360-API-KEY':env['D360_KEY']})
    with urlopen(req,timeout=10) as resp:
        return json.load(resp)['messages'][0]['id']

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_GET(self):
        name = self.path.removeprefix('/audio/')
        if self.path!='/audio/'+name or name not in dict(clips()) or not (Path('audio')/name).is_file():
            return self.send_error(404)
        data = (Path('audio')/name).read_bytes()
        self.send_response(200)
        self.send_header('Content-Type','audio/wav')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        try:
            length = int(self.headers.get('Content-Length','0'))
            if not 0<length<=512000:
                return self.send_error(413)
            self.connection.settimeout(10)
            raw = self.rfile.read(length)
            match = re.fullmatch('/voice/([0-9]{1,5})',self.path)
            if match:
                data = parse_qs(raw.decode(),keep_blank_values=True)
                sig = signature(env['BASE_URL']+self.path,data,env['TWILIO_AUTH_TOKEN'])
                if not hmac.compare_digest(sig,self.headers.get('X-Twilio-Signature','')):
                    return self.send_error(403)
                s = (data.get('Digits') or data.get('SpeechResult') or [''])[0]
                if 'Confidence' in data and data['Confidence'][0] and float(data['Confidence'][0])<0.5:
                    s = ''
                out = twiml(self.server.desk.turn(data['CallSid'][0],int(match[1]),s))
            elif self.path=='/wa' and self.server.desk.mode in ('group','direct'):
                auth = 'Basic '+base64.b64encode(env['WA_BASIC'].encode()).decode()
                if not hmac.compare_digest(auth,self.headers.get('Authorization','')):
                    return self.send_error(403)
                self.server.desk.webhook(json.loads(raw),env['GROUP_ID'] if self.server.desk.mode=='group' else None,env.get('TECHS','').split(','))
                out = '<ok/>'
            else:
                return self.send_error(404)
            self.send_response(200)
            self.send_header('Content-Type','text/xml; charset=utf-8')
            self.end_headers()
            self.wfile.write(out.encode())
        except (ValueError,KeyError,TypeError,IndexError):
            self.send_error(400)
        except sqlite3.Error:
            self.send_error(503)

def worker(d,fn):
    while True:
        try:
            fn()
        except Exception as e:
            print('Worker will retry',fn.__name__,type(e).__name__,flush=True)
        time.sleep(1)

sample = ['సిగ్నల్ రావడం లేదు','నమూనా','9000000000','డెమో ఇల్లు 12, పరీక్ష వీధి','పటమట','నమూనా పార్కు','కాదు','6','నమూనా పాఠశాల','అవును']

def simulate(d,interactive=False):
    sid = os.urandom(12).hex()
    n,k,s = d.turn(sid,0)
    while k!=8:
        print('\nVoice preview |',s)
        hints = fields + ['Confirm with 1 or correct with 2','Enter field number 1–6 in intake order']
        a = input(hints[k]+' > ') if interactive else sample[n-1]
        if not interactive:
            print('Caller >',a)
        n,k,s = d.turn(sid,n,a)
    print(s)
    def fake(i,body):
        print('\nSimulated WhatsApp | No network\n'+body)
        return 'mock-'+code(i)
    while d.send_one(fake):
        pass
    with d.db() as c:
        r = c.execute('SELECT id FROM tickets WHERE sid=?',(sid,)).fetchone()
    if r and interactive:
        print('Open ticket',code(r[0]),'| To close, run python3 desk.py done',code(r[0]),'--by Demo')
    if r and not interactive:
        d.done(r[0],'Demo technician',sid,'mock')
        print('Simulated completion recorded',code(r[0]))
    d.export()

def main():
    p = argparse.ArgumentParser(description='Vijayawada CableDesk')
    p.add_argument('action',choices=['demo','call','serve','list','show','done','retry','export'])
    p.add_argument('ticket',nargs='?',type=lambda t:int(t.upper().removeprefix('VJA-')))
    p.add_argument('--office',action='store_true')
    p.add_argument('--by')
    args = p.parse_args()
    if args.action in ('demo','call'):
        if args.office:
            p.error('Demo uses sandbox only')
        return simulate(Desk('sandbox'),args.action=='call')
    if args.action=='serve':
        mode = env.get('DISPATCH','manual')
        keys = ['BASE_URL','TWILIO_AUTH_TOKEN']
        if mode=='group':
            keys += ['GROUP_ID','TECHS','WA_BASIC','D360_KEY']
        routes = {}
        if mode=='direct':
            keys += ['WA_TEMPLATE','WA_BASIC','D360_KEY']
            routes = {k.strip().casefold():v for k,v in json.loads(env.get('ROUTES','{}')).items()}
            if '*' not in routes or any(not re.fullmatch('[1-9][0-9]{7,14}',v) for v in routes.values()):
                p.error('Set ROUTES with a fallback and digits-only international numbers')
        if mode not in ('manual','group','direct') or any(not env.get(x) for x in keys) or not re.fullmatch('https://[^/]+',env['BASE_URL']):
            p.error('Check server environment in README')
        if mode!='manual' and (':' not in env['WA_BASIC'] or len(env['WA_BASIC'].split(':',1)[1])<24):
            p.error('Set WA_BASIC to username:random-password with at least 24 password characters')
        if mode=='group' and not re.fullmatch(r'[1-9][0-9]{7,14}(,[1-9][0-9]{7,14})*',env['TECHS']):
            p.error('TECHS must contain comma-separated international numbers')
        server = ThreadingHTTPServer(('127.0.0.1',8080),Handler)
        server.desk = d = Desk('office',mode,routes=routes)
        for fn in [d.export,lambda:d.send_one(deliver)]:
            threading.Thread(target=worker,args=(d,fn),daemon=True).start()
        print('Listening on loopback port 8080 |',mode,flush=True)
        server.serve_forever()
    d = Desk('office' if args.office else 'sandbox',recover=False)
    with d.db() as c:
        if args.action=='list':
            for r in c.execute('SELECT * FROM tickets ORDER BY id DESC'):
                print(code(r['id']),r['created'],r['route'],r['state'],'Done' if r['done'] else 'Open')
        elif args.action!='export':
            r = c.execute('SELECT * FROM tickets WHERE id=?',(args.ticket,)).fetchone()
            if not r:
                p.error('Specify an existing ticket')
            if args.action=='show':
                print(message(r['id'],json.loads(r['a'])))
            elif args.action=='done':
                if not args.by or not d.done(r['id'],args.by,'desk-'+code(r['id']),r['route']):
                    p.error('Use --by NAME on an open ticket')
            elif args.action=='retry':
                if not c.execute("UPDATE tickets SET state='pending',due=0,tries=0 WHERE id=? AND state='review' AND done=''",(r['id'],)).rowcount:
                    p.error('Only open tickets in review can be retried')
    if args.action in ('export','done','retry'):
        d.export()

if __name__=='__main__':
    main()
