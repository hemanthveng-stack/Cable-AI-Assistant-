import unittest, tempfile, json, threading, http.client
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from xml.etree import ElementTree as ET
from urllib.error import HTTPError
import desk as m

class TestDesk(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = m.Desk(tmp.name,'group')

    def ticket(self,confirm=True):
        for n,s in enumerate(['']+m.sample[:(10 if confirm else 9)]):
            reply = self.d.turn('call',n,s)
        return reply

    def rows(self):
        with self.d.db() as c:
            return c.execute('select * from tickets').fetchall()

    def test_confirmation(self):
        self.assertEqual(self.ticket(False)[1],6)
        self.assertEqual(self.rows(),[])
        self.assertEqual(self.d.turn('call',10,'అవును కాదు')[1],6)
        self.assertEqual(self.rows(),[])
        with ThreadPoolExecutor(6) as pool:
            results = list(pool.map(lambda _:self.d.turn('call',11,'1'),range(12)))
        self.assertEqual(len(set(map(str,results))),1)
        r, = self.rows()
        self.assertEqual(json.loads(r['a'])[-1],m.sample[-2])

    def test_silence(self):
        for n in range(5):
            reply = self.d.turn('silent',n)
        self.assertIn('Hangup',m.twiml(reply))
        self.assertFalse(self.rows())

    def test_phone(self):
        self.assertFalse(m.phone('123'))
        self.assertEqual(m.phone('+91 ౯౦౦౦౦౦౦౦౦౦'),'9000000000')
        self.assertEqual(m.phone(' '.join(m.numbers[::-1])),'9876543210')

    def test_retry(self):
        self.ticket()
        def busy(*a):
            raise HTTPError('mock',429,'busy',{},None)
        self.d.send_one(busy)
        self.assertFalse(self.d.send_one(busy))
        with self.d.db() as c:
            c.execute('update tickets set due=0')
        self.d.send_one(lambda *a:'abc')
        self.assertEqual(self.rows()[0]['tries'],2)
        self.assertFalse(self.d.send_one(busy))

    def test_recovery(self):
        self.ticket()
        with self.d.db() as c:
            c.execute("update tickets set state='sending'")
        self.d = m.Desk(self.d.path,'group')
        self.assertEqual(self.rows()[0]['state'],'review')
        self.assertFalse(self.d.send_one(None))

    def test_webhook(self):
        self.ticket()
        self.d.send_one(lambda *a:'abc')
        msg = dict(id='event',group_id='g',text=dict(body='done'))
        msg['from']='tech'
        def invoke():
            self.d.webhook(dict(entry=[dict(changes=[dict(value=dict(messages=[msg]))])]),'g',['tech'])
        invoke()
        self.assertFalse(self.rows()[0]['done'])
        msg['context']={'id':'abc'}
        msg['from']='other'
        invoke()
        self.assertFalse(self.rows()[0]['done'])
        msg['from']='tech'
        invoke()
        invoke()
        self.assertEqual(self.rows()[0]['tech'],'tech')

    def test_explicit_done(self):
        self.ticket()
        msg = {'id':'evt','from':'t','group_id':'g','text':{'body':'DONE VJA-00001'}}
        self.d.webhook(dict(entry=[dict(changes=[dict(value=dict(messages=[msg]))])]),'g',['t'])
        self.assertTrue(self.rows()[0]['done'])

    def test_xlsx(self):
        self.ticket()
        with patch.object(m.Path,'replace',side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                self.d.export()
        self.d.export()
        with m.ZipFile(self.d.path/'tickets.xlsx') as z:
            for name in z.namelist():
                ET.fromstring(z.read(name))
            self.assertIn(m.sample[-2],z.read('xl/worksheets/sheet1.xml').decode())

    def test_payload(self):
        with patch.dict(m.env,GROUP_ID='group',D360_KEY='fake'),patch.object(m,'urlopen') as send:
            send.return_value.__enter__.return_value.read.return_value=b'{"messages":[{"id":"abc"}]}'
            self.assertEqual(m.deliver(1,'hello'),'abc')
            self.assertEqual(json.loads(send.call_args.args[0].data)['recipient_type'],'group')

    @unittest.skipUnless(m.env.get('TEST_LOOPBACK')=='1','optional socket test')
    def test_http(self):
        with m.ThreadingHTTPServer(('127.0.0.1',0),m.Handler) as server,patch.dict(m.env,BASE_URL='https://example.invalid',TWILIO_AUTH_TOKEN='secret'):
            server.desk = self.d
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                conn = http.client.HTTPConnection(*server.server_address)
                conn.request('POST','/voice/0','CallSid=test')
                self.assertEqual(conn.getresponse().status,403)
                sig = m.signature('https://example.invalid/voice/0',{'CallSid':['test']},'secret')
                conn.request('POST','/voice/0','CallSid=test',{'X-Twilio-Signature':sig})
                result = conn.getresponse()
                self.assertEqual(result.status,200)
                self.assertEqual(ET.fromstring(result.read()).find('Gather').get('language'),'te-IN')
                conn.close()
            finally:
                server.shutdown()

    def test_direct(self):
        self.d = m.Desk(self.d.path,'direct',routes={'పటమట':'99111111111','*':'99222222222'})
        self.ticket()
        with patch.dict(m.env,WA_TEMPLATE='repair',D360_KEY='mock'),patch.object(m,'urlopen') as post:
            post.return_value.__enter__.return_value.read.return_value=b'{"messages":[{"id":"out"}]}'
            self.d.send_one(m.deliver)
            payload = json.loads(post.call_args.args[0].data)
            self.assertEqual(payload['to'],'99111111111')
            self.assertEqual(payload['template']['components'][0]['parameters'][6]['text'],m.sample[-2])
        msg = {'id':'evt','from':'99222222222','text':{'body':'done'},'context':{'id':'out'}}
        event = dict(entry=[dict(changes=[dict(value=dict(messages=[msg]))])])
        self.d.webhook(event,None,[])
        self.assertFalse(self.rows()[0]['done'])
        msg['from']=payload['to']
        self.d.webhook(event,None,[])
        self.assertTrue(self.rows()[0]['done'])

    def test_http_in_memory(self):
        from io import BytesIO
        from unittest.mock import Mock
        def request(path,body,headers):
            sock = Mock()
            sock.makefile.return_value = BytesIO(f'POST {path} HTTP/1.0\r\nContent-Length: {len(body)}\r\n{headers}\r\n\r\n{body}'.encode())
            m.Handler(sock,('127.0.0.1',1),Mock(desk=self.d))
            return b''.join(call.args[0] for call in sock.sendall.call_args_list)
        with patch.dict(m.env,BASE_URL='https://example.invalid',TWILIO_AUTH_TOKEN='secret',GROUP_ID='g',TECHS='t',WA_BASIC='test:test'):
            self.assertIn(b'403 Forbidden',request('/voice/0','CallSid=test',''))
            sig = m.signature('https://example.invalid/voice/0',{'CallSid':['test']},'secret')
            self.assertIn(b'<Gather',request('/voice/0','CallSid=test','X-Twilio-Signature: '+sig))
            self.assertIn(b'403 Forbidden',request('/wa','{"entry":[]}',''))
            self.assertIn(b'200 OK',request('/wa','{"entry":[]}','Authorization: Basic dGVzdDp0ZXN0'))

    def test_audio(self):
        from unittest.mock import MagicMock
        from render_voice import render
        with patch.dict(m.env,TTS='indic',BASE_URL='https://example.invalid'),patch.object(m.Path,'is_file',return_value=True):
            self.assertIn('<Play>',m.twiml(self.d.turn('a',0)))
            self.assertIn('<Say',m.twiml([1,6,'dynamic']))
        model = MagicMock()
        with patch.object(m.Path,'mkdir'),patch.object(m.Path,'replace'):
            render(model,MagicMock(),MagicMock(),MagicMock(),MagicMock(),'cpu')
        self.assertEqual(model.generate.call_count,8)
