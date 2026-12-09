import datetime as dt,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from site_build import digest
from source_report import report

class V41Tests(unittest.TestCase):
    def test_health_never_counts_unverified(self):
        now=dt.datetime(2026,12,10,tzinfo=dt.timezone.utc);cfg={'feeds':[{'name':n} for n in ('good','untested','failed','stale')],'github_discovery':[],'hacker_news':[]};health={'last_checked_at':now.isoformat(),'sources':{'good':{'status':'ok'},'failed':{'status':'error','consecutive_failures':3},'stale':{'status':'ok','last_attempt_at':'2026-12-01T00:00:00+00:00'}}}
        self.assertEqual(report(cfg,health,now)['counts'],{'healthy':1,'untested':1,'cooldown':1,'stale':1})
if __name__=='__main__':unittest.main()
