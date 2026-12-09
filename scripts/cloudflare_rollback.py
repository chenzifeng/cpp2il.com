"""Explicit, operator-approved rollback to a successful production deployment only."""
import argparse,json,os,re,urllib.parse
from operations import request

def rollback(deployment,client=request):
    if not re.fullmatch(r'[0-9a-fA-F-]{36}',deployment):raise ValueError('Deployment UUID required')
    account=os.environ['CLOUDFLARE_ACCOUNT_ID'];project=os.environ['CF_PROJECT'];token=os.environ['CLOUDFLARE_API_TOKEN']
    base='https://api.cloudflare.com/client/v4/accounts/'+urllib.parse.quote(account,safe='')+'/pages/projects/'+urllib.parse.quote(project,safe='')+'/deployments/'+deployment
    def result(url,method):
        _,body=client(url,token=token,method=method);obj=json.loads(body)
        if obj.get('success') is not True:raise RuntimeError('Cloudflare API returned failure')
        return obj['result']
    d=result(base,'GET');stage=d.get('latest_stage',{})
    if d.get('id')!=deployment or d.get('environment')!='production' or stage.get('name')!='deploy' or stage.get('status')!='success':raise ValueError('Target must be successful production deployment')
    r=result(base+'/rollback','POST');print('Cloudflare rollback accepted:',r.get('id'));return r.get('id')

def main():
    p=argparse.ArgumentParser();p.add_argument('deployment');p.add_argument('--confirm',action='store_true');a=p.parse_args()
    if not a.confirm or os.getenv('PAUSE_PRODUCTION')!='true':p.error('Pause production first, then confirm rollback')
    rollback(a.deployment)
if __name__=='__main__':main()
