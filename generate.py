import requests, pathlib, os, time, base64, sys
out = pathlib.Path('result')
data = pathlib.Path('references', sys.argv[1]+'.png').read_bytes()
args = dict(image_url='data:image/png;base64,'+base64.b64encode(data).decode(),
            ai_model='meshy-7.5',texture_model='meshy-7',texture_resolution='2k',
            enable_pbr=True,should_texture=True,should_remesh=True,save_pre_remeshed_model=False,
            target_polycount=22000 if sys.argv[1].endswith('kid') else 40000,topology='triangle',multi_view_thumbnails=True,
            image_enhancement=False,thumbnail_resolution=512,target_formats=['glb'])
api = 'https://api.meshy.ai/openapi/v2/'
headers = {'Authorization':'Bearer '+os.environ['MESHY_API_KEY']}
for attempt in range(90):
    res=requests.post(api+'image-to-3d',json=args,headers=headers,timeout=90,allow_redirects=False)
    if res.status_code!=429:break
    time.sleep(20)
if res.status_code not in (200,201,202):
    sys.exit(f'Meshy create HTTP {res.status_code}')
job=res.json()
task=job.get('id') or job.get('result')
if not task: sys.exit('No ID returned')
(out/'task.txt').write_text(task)
for i in range(100):
    time.sleep(10)
    try:
        res=requests.get(api+'tasks/'+task,headers=headers,timeout=25,allow_redirects=False)
        res.raise_for_status()
        job=res.json()
    except requests.RequestException:
        continue
    print(job['status'],job.get('progress'),flush=True)
    if job['status']=='SUCCEEDED': break
    if job['status'] in ('FAILED','CANCELED'): sys.exit('Generation failed')
else: sys.exit('Resume download with saved ID')
print('Credits', job.get('consumed_credits'))
files=job['output']
def save(name,url):
    if not url or not url.startswith('https://'):return
    for i in range(3):
        try:
            r=requests.get(url,timeout=100)
            if r.ok:
                (out/name).write_bytes(r.content)
                return
        except requests.RequestException:pass
    print('Download failed',name)
save(sys.argv[1]+'.glb',files['model_urls']['glb'])
save('preview.png',files.get('thumbnail_url'))
for side,url in (files.get('thumbnail_urls') or {}).items():
    if side in ('front','back','left','right'): save(side+'.png',url)
save('original.glb',files['model_urls'].get('pre_remeshed_glb'))
if not (out/(sys.argv[1]+'.glb')).exists():sys.exit('No GLB')
