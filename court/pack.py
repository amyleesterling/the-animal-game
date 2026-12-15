from pathlib import Path
import zipfile
import io
import hashlib
import json
# Keep the large original, rig and walk separable for bandwidth-limited clients.
path=Path('result')
for g in list(path.glob('*.glb')):
    group=g.stem if g.stem in ('motion','rig') else 'source'
    pack=io.BytesIO()
    with zipfile.ZipFile(pack,'w',zipfile.ZIP_DEFLATED,compresslevel=4) as z:
        z.write(g,arcname=g.name)
    data=pack.getvalue()
    step=27*1024*1024
    for i,p in enumerate(range(0,len(data),step)):
        Path(f'{group}-{i}.dat').write_bytes(data[p:p+step])
    (path/(group+'.sha256')).write_text(hashlib.sha256(data).hexdigest())
