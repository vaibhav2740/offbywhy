#!/usr/bin/env python3
"""Upload a finished video to YouTube with the official YouTube Data API. Made to run on the channel owner's own computer.

  python3 upload.py check   --meta meta.json --video film.mp4 --thumbnail thumb.jpg          no internet, no sign-in: finds mistakes
  python3 upload.py login   --credentials DIR                                                once: opens the browser, you sign in to Google
  python3 upload.py upload  --credentials DIR --meta meta.json --video film.mp4 [--thumbnail thumb.jpg]   PRIVATE unless --public
  python3 upload.py publish --credentials DIR --id VIDEOID --public                          makes an uploaded video public

DIR is a folder of yours that holds client_secret.json (from Google Cloud). After login the script keeps its permission there too, in
token-*.json, readable only by you. It writes secrets nowhere else and never prints them. Delete DIR, or remove the app at
https://myaccount.google.com/connections, to take the permission away.
Needs once:  python3 -m pip install google-api-python-client google-auth-oauthlib"""
import argparse,datetime,json,os,random,re,struct,sys,time
from pathlib import Path
UPLOAD=['https://www.googleapis.com/auth/youtube.upload','https://www.googleapis.com/auth/youtube.readonly']    # can add videos and read; cannot change or delete
MANAGE=['https://www.googleapis.com/auth/youtube.force-ssl']                                                  # only for publish: Google has no narrower permission for it
def stop(m): sys.exit('STOP  '+m)

# ---------------------------------------------------------------- checks that need no internet
def image_size(f):
    b=f.read_bytes()
    if b[:8]==b'\x89PNG\r\n\x1a\n': return ('image/png',)+struct.unpack('>II',b[16:24])
    if b[:2]==b'\xff\xd8':
        i=2
        while i+9<len(b):
            if b[i]!=0xff: i+=1; continue
            m=b[i+1]
            if 0xc0<=m<=0xcf and m not in (0xc4,0xc8,0xcc): h,w=struct.unpack('>HH',b[i+5:i+9]); return 'image/jpeg',w,h
            i+=2+struct.unpack('>H',b[i+2:i+4])[0] if m not in (0xff,) and not 0xd0<=m<=0xd9 else 1 if m==0xff else 2
    return None,0,0
def tag_chars(tags): return sum(len(t)+(2 if ' ' in t else 0) for t in tags)+max(0,len(tags)-1)                # the way YouTube counts them
def check(meta,video=None,thumb=None):
    bad=[]; note=[]; t=meta.get('title',''); d=meta.get('description',''); g=meta.get('tags',[])
    known={'title','description','tags','category','language','made_for_kids','realistic_altered_or_synthetic'}
    if set(meta)-known: bad.append(f'meta file: unknown entries {sorted(set(meta)-known)}')
    if not isinstance(t,str) or not t.strip(): bad.append('the title is empty')
    else:
        if len(t)>100: bad.append(f'title has {len(t)} characters, 100 is the limit')
        elif len(t)>60: note.append(f'title has {len(t)} characters; phones cut it at roughly 40 to 60')
    if len(d.encode())>5000: bad.append(f'description is {len(d.encode())} bytes, 5000 is the limit')
    if not d.strip(): note.append('the description is empty')
    for n,s in (('title',t),('description',d)):
        if '<' in s or '>' in s: bad.append(f'{n}: < and > are not allowed')
        if re.search(r'TODO|FIXME|\[\.\.\.\]|lorem ipsum',s,re.I): bad.append(f'{n}: placeholder text left in')
    if not isinstance(g,list) or any(not isinstance(x,str) or not x.strip() for x in g): bad.append('tags must be a list of words')
    elif tag_chars(g)>500: bad.append(f'tags add up to {tag_chars(g)} characters, 500 is the limit')
    if not str(meta.get('category','')).isdigit(): bad.append('category must be a number, e.g. "28" Science & Technology or "27" Education')
    for k in ('made_for_kids','realistic_altered_or_synthetic'):
        if not isinstance(meta.get(k),bool): bad.append(f'{k} must be true or false: it is a declaration to YouTube, so decide it')
    if video is not None:
        if not video.is_file(): bad.append(f'no such video: {video}')
        elif video.stat().st_size<10000: bad.append('the video file is nearly empty')
    if thumb is not None:
        if not thumb.is_file(): bad.append(f'no such thumbnail: {thumb}')
        else:
            m,w,h=image_size(thumb)
            if not m: bad.append('the thumbnail must be a JPG or PNG')
            else:
                if thumb.stat().st_size>50*2**20: bad.append('thumbnail is over 50 MB')
                if min(w,h)<360 or max(w,h)<640: bad.append(f'thumbnail is only {w}x{h}')
                if min(abs(w/h-16/9),abs(w/h-9/16))>.02: note.append(f'thumbnail is {w}x{h}: use 16:9 for long videos, 9:16 for Shorts')
    return bad,note
def body(meta,privacy,at=None):
    s=dict(privacyStatus=privacy,selfDeclaredMadeForKids=meta['made_for_kids'],containsSyntheticMedia=meta['realistic_altered_or_synthetic'])
    if at: s['publishAt']=at
    n=dict(title=meta['title'].strip(),description=meta.get('description',''),tags=meta.get('tags',[]),categoryId=str(meta['category']))
    if meta.get('language'): n['defaultLanguage']=n['defaultAudioLanguage']=meta['language']
    return dict(snippet=n,status=s)

# ---------------------------------------------------------------- sign-in
def private_write(f,text):
    fd=os.open(f,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,'w') as h: h.write(text)
    os.chmod(f,0o600)
def credentials(d,scopes,kind,interactive):
    try:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from google.auth.exceptions import RefreshError
    except ImportError: stop('missing packages. Run:  python3 -m pip install google-api-python-client google-auth-oauthlib')
    secret,tok=d/'client_secret.json',d/f'token-{kind}.json'; c=None
    if not secret.is_file(): stop(f'no client_secret.json in {d}. references/publishing.md explains how to get it.')
    if tok.is_file():
        c=Credentials.from_authorized_user_file(str(tok),scopes)
        if not c.valid and c.refresh_token:
            try: c.refresh(Request()); private_write(tok,c.to_json())
            except RefreshError: c=None; print('The saved permission is no longer accepted by Google (it ends after 7 days while the app is in "Testing").')
    if c is None or not c.valid:
        if not interactive: stop(f'sign-in needed. On your own computer run:  python3 upload.py login --credentials "{d}"'+(' --for publish' if kind=='publish' else ''))
        from google_auth_oauthlib.flow import InstalledAppFlow
        c=InstalledAppFlow.from_client_secrets_file(str(secret),scopes).run_local_server(port=0,open_browser=True); private_write(tok,c.to_json())
    return c
def service(d,kind,interactive=False):
    c=credentials(d,UPLOAD if kind=='upload' else MANAGE,kind,interactive)
    from googleapiclient.discovery import build
    return build('youtube','v3',credentials=c,cache_discovery=False)

# ---------------------------------------------------------------- talking to YouTube
def reason(e):
    try: j=json.loads(e.content.decode())['error']; return f"{e.resp.status} {(j.get('errors') or [{}])[0].get('reason','')}: {re.sub('<[^>]+>','',j.get('message',''))}"
    except Exception: return f'{e.resp.status}'
def send(request,tries=8,wait=time.sleep):
    """a cut connection resumes where it stopped; other errors are not repeated, so nothing is uploaded twice"""
    from googleapiclient.errors import HttpError
    import http.client,socket
    n=0
    while True:
        try:
            s,r=request.next_chunk()
            if s: print(f'  {s.progress():.0%}',flush=True)
            n=0
            if r is not None: return r
            continue
        except HttpError as e:
            if e.resp.status not in (500,502,503,504): stop('YouTube refused the upload: '+reason(e))
            why=e.resp.status
        except (OSError,http.client.HTTPException,socket.timeout) as e: why=type(e).__name__
        n+=1
        if n>tries: stop(f'gave up after {tries} tries ({why}). Look in YouTube Studio before trying again: the video may have arrived.')
        w=min(64,2**n)*(.5+random.random()/2); print(f'  connection problem ({why}), again in {w:.0f} s',flush=True); wait(w)
def set_thumbnail(y,vid,thumb,minutes=20,wait=time.sleep):
    """for Shorts YouTube accepts a thumbnail only after it has finished processing the video, so wait for that"""
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload
    end=time.time()+minutes*60; st=None
    while time.time()<end:
        i=y.videos().list(part='processingDetails,status',id=vid).execute().get('items',[]); st=(i[0].get('processingDetails',{}) if i else {}).get('processingStatus')
        if st in ('succeeded','failed','terminated'): break
        print(f'  YouTube is processing the video ({st or "not listed yet"})',flush=True); wait(20)
    if st!='succeeded': print(f'NOTE  processing: {st}. Thumbnail not set; run "upload.py thumbnail --id {vid} ..." later.'); return False
    try: y.thumbnails().set(videoId=vid,media_body=MediaFileUpload(str(thumb),mimetype=image_size(thumb)[0])).execute(); print('thumbnail set'); return True
    except HttpError as e: print('NOTE  the video is uploaded, but YouTube refused the thumbnail: '+reason(e)+'\n      Custom thumbnails need a phone-verified channel: https://www.youtube.com/verify'); return False
def upload(y,a,meta,wait=time.sleep):
    from googleapiclient.http import MediaFileUpload
    receipt=a.video.with_suffix('.upload.json')
    if receipt.exists() and not a.again: stop(f"this file was already uploaded: https://youtu.be/{json.loads(receipt.read_text())['id']}  (use --again to upload a second copy)")
    b=body(meta,'public' if a.public else 'private',a.publish_at); print(f"uploading '{b['snippet']['title']}' as {b['status']['privacyStatus'].upper()}"+(f', to go public at {a.publish_at}' if a.publish_at else ''))
    r=send(y.videos().insert(part='snippet,status',body=b,notifySubscribers=bool(a.public or a.publish_at),media_body=MediaFileUpload(str(a.video),mimetype='video/mp4',chunksize=8*2**20,resumable=True)),wait=wait)
    vid=r['id']; got=r.get('status',{}).get('privacyStatus'); receipt.write_text(json.dumps(dict(id=vid,privacy=got,title=b['snippet']['title'],uploaded=datetime.datetime.now().isoformat(timespec='seconds')),indent=1))
    print(f'uploaded: https://youtu.be/{vid}   now {got}\nstudio:   https://studio.youtube.com/video/{vid}/edit')
    if got!=b['status']['privacyStatus']: print(f"NOTE  asked for {b['status']['privacyStatus']}, YouTube made it {got}. Change it in YouTube Studio.")
    if a.thumbnail: set_thumbnail(y,vid,a.thumbnail,wait=wait)
    return vid
def publish(y,vid,privacy):
    i=y.videos().list(part='snippet,status',id=vid).execute().get('items',[])
    if not i: stop('no such video on this account')
    s=i[0]['status']; keep={k:s[k] for k in ('license','embeddable','publicStatsViewable','selfDeclaredMadeForKids') if k in s}      # update clears what it is not given
    r=y.videos().update(part='status',body=dict(id=vid,status=dict(keep,privacyStatus=privacy))).execute(); print(f"'{i[0]['snippet']['title']}' is now {r['status']['privacyStatus']}: https://youtu.be/{vid}")

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter); s=p.add_subparsers(dest='cmd',required=True)
    def add(n,cred=True):
        q=s.add_parser(n)
        if cred: q.add_argument('--credentials',type=Path,required=True,help='folder with client_secret.json')
        return q
    q=add('check',False); q.add_argument('--meta',type=Path,required=True); q.add_argument('--video',type=Path); q.add_argument('--thumbnail',type=Path)
    add('login').add_argument('--for',dest='kind',choices=('upload','publish'),default='upload')
    q=add('upload'); q.add_argument('--meta',type=Path,required=True); q.add_argument('--video',type=Path,required=True); q.add_argument('--thumbnail',type=Path); q.add_argument('--again',action='store_true')
    q.add_argument('--public',action='store_true',help='everyone can see it at once'); q.add_argument('--publish-at',help='stays private until then, e.g. 2027-01-05T18:30:00+05:30')
    q=add('thumbnail'); q.add_argument('--id',required=True); q.add_argument('--thumbnail',type=Path,required=True)
    q=add('publish'); q.add_argument('--id',required=True); q.add_argument('--public',action='store_true',required=True)
    a=p.parse_args(argv)
    if a.cmd in ('check','upload'):
        if not a.meta.is_file(): stop(f'no such file: {a.meta}')
        try: meta=json.loads(a.meta.read_text())
        except json.JSONDecodeError as e: stop(f'{a.meta} is not valid JSON: {e}')
        bad,note=check(meta,a.video,a.thumbnail); [print('NOTE ',n) for n in note]; [print('FIX  ',b) for b in bad]
        if bad: sys.exit(1)
        if a.cmd=='check': print('ready to upload'); return
    if a.cmd=='upload' and a.publish_at:
        if a.public: stop('use either --public or --publish-at')
        try: w=datetime.datetime.fromisoformat(a.publish_at)
        except ValueError: stop('--publish-at: write it like 2027-01-05T18:30:00+05:30')
        if w.tzinfo is None: stop('--publish-at needs a time zone, e.g. +05:30')
        if w<datetime.datetime.now(w.tzinfo): stop('--publish-at is in the past: YouTube would publish at once')
        a.publish_at=w.astimezone(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    a.credentials=a.credentials.expanduser()
    if a.cmd=='login': service(a.credentials,a.kind,True); print('signed in; the permission is stored in',a.credentials/f'token-{a.kind}.json'); return
    if a.cmd=='upload': upload(service(a.credentials,'upload'),a,meta)
    elif a.cmd=='thumbnail':
        if not a.thumbnail.is_file() or not image_size(a.thumbnail)[0]: stop('the thumbnail must be an existing JPG or PNG')
        set_thumbnail(service(a.credentials,'upload'),a.id,a.thumbnail)
    elif a.cmd=='publish': publish(service(a.credentials,'publish'),a.id,'public')
if __name__=='__main__': main()
