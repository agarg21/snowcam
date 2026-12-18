"""Match saved daylight frames to their reference again and write the fit (scale, roll, inliers, shift at corner and centre) per frame."""
import sys,glob,os,json,sqlite3
sys.path.insert(0,'.')
import cv2,numpy as np
from PIL import Image
from multiprocessing import Pool
from snowcam import gates
S=sys.argv[1]  # work dir: ref/ = the data branch, art/<run>/ = unpacked frames-<run> artifacts, w/ = output; snowcam.db at /tmp/s.db
cv2.setNumThreads(1)
def feats(p):
    g=cv2.cvtColor(gates._work(Image.open(p).convert('RGB')),cv2.COLOR_BGR2GRAY)
    k,d=cv2.ORB_create(1500).detectAndCompute(g,None); return g.shape,k,d
def one(cam_rows):
    cam,rows=cam_rows; out=[]
    try: sb,kb,db=feats(f'{S}/ref/refs/{cam}/clear.jpg')
    except Exception: return out
    mp=f'{S}/ref/refs/{cam}/metrics.json'; set_at=json.load(open(mp)).get('set_at','') if os.path.exists(mp) else ''
    for fid,ts,st,val,fails,p in rows:
        if set_at and ts<set_at: continue
        sa,ka,da=feats(p); r=dict(cam=cam,id=fid,ts=ts,st=st,val=val,fails=fails,p=p)
        if da is not None and db is not None and len(ka)>=30 and len(kb)>=30:
            pairs=cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(da,db,k=2)
            good=[q[0] for q in pairs if len(q)==2 and q[0].distance<0.8*q[1].distance]; r['good']=len(good)
            if len(good)>=12:
                src=np.float32([ka[m.queryIdx].pt for m in good]); dst=np.float32([kb[m.trainIdx].pt for m in good])
                M,inl=cv2.estimateAffinePartial2D(src,dst,method=cv2.RANSAC,ransacReprojThreshold=4.0)
                if M is not None:
                    w,h=sa[1],sa[0]; n=int(inl.sum()); c=M@np.array([w/2,h/2,1]); ins=src[inl.ravel()==1]
                    r.update(n=n,scale=float(np.hypot(M[0,0],M[1,0])),rot=float(np.degrees(np.arctan2(M[1,0],M[0,0]))),corner=float(np.hypot(M[0,2],M[1,2])/w),
                      centre=float(np.hypot(c[0]-w/2,c[1]-h/2)/w),spread=float(np.prod(ins.max(0)-ins.min(0))/(w*h)))
        out.append(r)
    return out
con=sqlite3.connect('/tmp/s.db'); local={}
for p in glob.glob(f'{S}/art/*/frames/*/*/*.jpg'): local['/'.join(p.split('/')[-3:])]=p
by={}
for i,cam,ts,g,p in con.execute("select id,cam,ts,gates,path from frames where ts>='2026-12-16T12' and path is not null"):
    k='/'.join(p.split('/')[-3:])
    if k not in local: continue
    g=json.loads(g or '{}'); ch=g.get('checks',{}); m=ch.get('moved')
    if not m or g['metrics'].get('sun_elevation',-9)<3: continue
    by.setdefault(cam,[]).append((i,ts,m['status'],m.get('value'),[a for a,v in ch.items() if v['status']=='fail'],local[k]))
print(len(by),sum(map(len,by.values())))
with Pool() as po: res=[r for x in po.imap_unordered(one,by.items()) for r in x]
json.dump(res,open(f'{S}/w/match.json','w')); print(len(res))
