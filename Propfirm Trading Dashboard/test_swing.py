from datetime import datetime,timezone,date
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,Mock
import bernd_touch as b
from campus_raw import raw,details,code

def iso(t):return datetime.fromtimestamp(t,timezone.utc).isoformat()
NOW=1797408000
S=dict(hero=True,paper_trade_id='order-1',symbol="GC=F",setup_key="key",income_strategy="weekly",htf="1wk",ltf="1d",
       entry_price=353.,stop_price=343.,targets=[363.,373.],direction="long",order_type="limit",hero_watch=True,current_price=367.)
COT={"date":"2026-12-08","comm_net":-181263,"lspec_net":160260,"sspec_net":21003}
SCAN=dict(scan_time=iso(NOW-3000),signals=[S],account={"funding_swing":{},"prop_firm":{"breached":False}},
          indicators={"GC=F":{"cot_report":[COT]}})
def paper(**changes):
    pos=dict(S,id="order-1",status="pending",placed_at=iso(NOW-3600))
    pos.update(changes)
    return dict(account_blown=False,saved_at=iso(NOW-1200),open_positions=[pos],trade_history=[])
class Swing(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d=Path(tmp.name)
        b.arm(S,NOW-3600,self.d)
        self.p=self.d/'order-1.json'
        self.w=b.read(self.p)
    def test_duplicate_and_stop_order(self):
        self.assertFalse(b.arm(S,NOW,self.d))
        self.assertFalse(b.arm(dict(S,paper_trade_id="other",order_type="stop"),NOW,self.d))
    def test_no_touch(self):
        self.assertEqual(b.evaluate(self.w,(NOW,354,[]),NOW)['status'],"watching")
    def test_buy_equal(self):
        self.assertEqual(b.evaluate(self.w,(NOW,353.000001,[]),NOW)['status'],"touch")
    def test_sell_wick(self):
        w=dict(self.w,direction="short",stop=363)
        x=b.evaluate(w,(NOW,350,[(NOW-60,351,354)]),NOW)
        self.assertEqual(x["touch"],NOW-60)
        self.assertIn('PRICE MOVED AWAY',b.message(dict(w,**x),"pending",SCAN,NOW))
    def test_skip_before_publish(self):
        self.assertIsNone(b.evaluate(self.w,(NOW-4000,350,[]),NOW))
        self.assertEqual(b.evaluate(self.w,(NOW,355,[(NOW-3660,350,355)]),NOW)["status"],'watching')
    def test_gap_through_stop(self):
        self.assertEqual(b.evaluate(self.w,(NOW,350,[(NOW-60,341,355)]),NOW)["status"],"stop_seen")
    def test_active(self):
        self.assertEqual(b.state(self.w,paper(),NOW,{"weekly":14}),"pending")
    def test_rejections(self):
        for p in [paper(status='cancelled',close_reason='drifted'),paper(status='cancelled',close_reason='cancelled'),
                  paper(status="closed",close_reason="stop"),paper(status="active",filled_at=iso(NOW-600)),
                  paper(status="cancelled",close_reason="expired",filled_at=iso(NOW-600))]:
            self.assertEqual(b.state(self.w,p,NOW,{}),"retired")
    def test_stale_paper(self):
        self.assertEqual(b.state(self.w,paper(),NOW+7*3600,{}),"hold")
    def test_expired_even_before_scanner(self):
        self.assertEqual(b.state(self.w,paper(placed_at=iso(NOW-15*86400)),NOW,{"weekly":14}),"expired")
    def test_month_old_replay(self):
        self.w.update(sent=NOW-31*86400,through=NOW-660)
        b.save(self.p,self.w)
        b.save(self.d/'scan',SCAN)
        old=paper(status='cancelled',close_reason='expired',placed_at=iso(NOW-31*86400))
        old['trade_history']=old.pop('open_positions')
        old['open_positions']=[]
        b.save(self.d/'paper',old)
        reply=Mock(status_code=200)
        reply.json.return_value={"channel_id":b.CHANNEL,"id":"test"}
        with patch.multiple(b,WATCH=self.d/'signals',PAPER=self.d/'paper',SCAN=self.d/'scan',
                settings=lambda:{'weekly':14},fetch=lambda *_:(NOW-600,352,[]),destination=lambda:('mock','123')), \
             patch.object(b.time,'time',return_value=NOW),patch.object(b.requests,'post',return_value=reply) as post:
            b.WATCH.mkdir()
            self.p.rename(b.WATCH/self.p.name)
            b.tick(True)
            b.tick(True)
            post.assert_called_once()
            msg=post.call_args.kwargs["json"]["content"]
            for phrase in ["EXPIRED","REVIEW ONLY","DELAYED","31 days","-181,263","GC=F","BUY LIMIT"]:
                self.assertIn(phrase,msg)
            self.assertEqual(b.read(b.WATCH/self.p.name)['status'],'sent')
            print(msg)
    def test_cot(self):
        self.assertEqual(code('XAUUSD'),'088691')
        self.assertEqual(code('XAUUSD','123456'),'123456')
        r=dict(date='2026-12-01',comm_long=10,comm_short=20,noncomm_long=20,noncomm_short=12,nonrep_long=4,nonrep_short=2)
        self.assertEqual(raw([r,COT],date(2026,12,5))[1],(-10,8,2))
        self.assertEqual(raw([r,COT],date(2026,12,16),2)[1][0],-90636.5)
        self.assertIn('-181,263',details(SCAN,'GC=F'))
        self.assertIn('no COT data',details(SCAN,'ABC'))
        legs={s:{'cot_report':[COT]} for s in ('EURUSD=X','USDJPY=X')}
        text=details(dict(SCAN,indicators=legs),'EURJPY=X')
        self.assertIn("EUR futures",text)
        self.assertIn("JPY futures",text)
    def test_window_gap(self):
        self.assertEqual(b.evaluate(dict(self.w,sent=NOW-30*86400,through=NOW-8*86400),(NOW,353,[]),NOW)["status"],"history_gap")
    def test_original_message(self):
        import send_discord as sender
        with patch.object(sender,"draw_chart",None):
            msg=sender.build_signals_messages(SCAN,[S])[0]["content"]
            self.assertIn("Campus RAW",msg)
            self.assertIn("weekly",msg)
            self.assertIn("WATCH ONLY",msg)
    def test_delivery_hook(self):
        import send_discord as sender
        tmp=self.d
        b.save(tmp/'scan',dict(SCAN,pending_orders=[],positions=[],signals=[dict(S,composite=9.)]))
        b.save(tmp/'state',{"hero_announced":[]})
        with patch.multiple(sender,SCRIPT_DIR=tmp,post_to_discord=Mock(return_value=True),
             build_signals_messages=lambda *_:[dict(content='stub',image_path='test-chart',images=[])],
             _cleanup_images=Mock()),patch.object(b,"arm") as armed:
            args=['--input',str(tmp/'scan'),'--state',str(tmp/'state'),'--webhook-url','fake','--now',iso(NOW)]
            self.assertEqual(sender.main(args),0)
            self.assertEqual(sender.main(args),0)
            armed.assert_called_once()
if __name__=="__main__":unittest.main()

