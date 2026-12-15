"""Create only the named asset in this batch, then collect GLBs and the credit receipt."""
from pathlib import Path
import base64
import json
import os
import re
import sys
import time

import requests

api = 'https://api.meshy.ai/openapi/v2/'
headers = {'Authorization': 'Bearer ' + os.environ['MESHY_API_KEY']}
name = sys.argv[1]
plan = json.loads(Path('court/batch.json').read_text())
asset = plan['models'][name]
out = Path('result')
out.mkdir(exist_ok=True)
assert re.fullmatch('[a-z0-9_-]+', name)
issued = 0


def price(item):
    return (15 if item.get('game') else 35 if item.get('ultra') else 30) + (5 if item.get('height') else 0)


assert sum(price(item) for item in plan['models'].values()) == plan['ceiling']


def create(kind, parameters, cost):
    global issued
    issued += cost
    if issued > price(asset):
        raise SystemExit('Cost guard')
    # Never retry a create. Subsequent reads only poll the returned task ID.
    try:
        response = requests.post(api + kind, json=parameters, headers=headers,
                                 timeout=120, allow_redirects=False)
    except requests.RequestException:
        raise SystemExit('Create outcome unknown. Inspect recent tasks before continuing.')
    if response.status_code not in (200, 201, 202):
        code = response.json().get('code', '') if response.headers.get('content-type','').startswith('application/json') else ''
        raise SystemExit(f'{kind} create HTTP {response.status_code} {code}')
    task = response.json()
    job_id = task.get('id') or task.get('result')
    assert job_id and re.fullmatch('[a-zA-Z0-9_-]+',job_id)
    (out/(kind+'.txt')).write_text(job_id)
    last = None
    for _ in range(150):
        time.sleep(9)
        try:
            response = requests.get(api+'tasks/'+job_id, headers=headers, timeout=30, allow_redirects=False)
            if not response.ok:
                continue
            job = response.json()
        except requests.RequestException:
            continue
        status = job['status']
        if last != job.get('progress'):
            print(kind, status, job.get('progress'), flush=True)
            last = job.get('progress')
        if status in ('SUCCEEDED','FAILED','CANCELED'):
            receipt = {k:job.get(k) for k in ['id','status','consumed_credits','type']}
            (out/(kind+'.json')).write_text(json.dumps(receipt))
            print(kind, status, 'credits', receipt['consumed_credits'], flush=True)
            if status != 'SUCCEEDED':
                raise SystemExit('Task did not succeed')
            return job_id, job['output']
    raise SystemExit('Collect the existing task by its saved ID')


def save(filename, url, folder=out):
    if not url or not url.startswith('https://'):
        return
    for _ in range(3):
        try:
            response = requests.get(url, timeout=120)
            if response.ok and response.content:
                (folder/filename).write_bytes(response.content)
                print('Saved', filename, len(response.content), flush=True)
                return
        except requests.RequestException:
            pass
        time.sleep(3)
    print('Could not fetch', filename, flush=True)


image = Path('court/references/'+name+'.jpg').read_bytes()
parameters = dict(image_url='data:image/jpeg;base64,'+base64.b64encode(image).decode(),
                  ai_model='meshy-t2.5' if asset.get('game') else 'meshy-7.5',
                  texture_model='meshy-7',texture_resolution='4k',enable_pbr=True,
                  should_texture=True,should_remesh=True,save_pre_remeshed_model=False,
                  target_polycount=asset['faces'],topology='triangle',multi_view_thumbnails=True,
                  image_enhancement=False,thumbnail_resolution=512,target_formats=['glb'])
if asset.get('ultra'):
    parameters['geometry_resolution'] = '2k'
if asset.get('height'):
    parameters['pose_mode'] = 'a-pose'
generated, files = create('image-to-3d',parameters,price(asset)-(5 if asset.get('height') else 0))
save('preview.png',files.get('thumbnail_url'))
for side,url in (files.get('thumbnail_urls') or {}).items():
    if side in ('front','back','left','right'):
        save(side+'.png',url)
save(name+'.glb',files['model_urls']['glb'])
if asset.get('height'):
    _,rig = create('rigging',dict(input_task_id=generated,height_meters=asset['height'],
                                  skeleton_template='mixamo',include_fingers=True),5)
    save('rig.glb',rig['rigged_character_glb_url'])
    if asset.get('walk'):
        save('walk.glb',(rig.get('basic_animations') or {}).get('walking_glb_url'))
