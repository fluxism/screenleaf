"""Fail closed on missing context. Content detection is a second, imperfect layer."""
import os,sys,re,time,subprocess,json
from pathlib import Path
from urllib.parse import urlsplit,urlunsplit
import numpy as np
import cv2
from PIL import ImageDraw
from .store import binary
BANNED=re.compile(r'keepass|bitwarden|1password|kwallet|password manager|authentication required|polkit|remmina|krdc|anydesk|teamviewer|rustdesk|private browsing|incognito|inprivate|pinentry|screen locker|sign.in request|notification|recall³|recall3',re.I)
BROWSER=re.compile('firefox|chrom|brave|vivaldi|opera|librewolf|zen-browser|msedge|falkon',re.I)
SECRET=re.compile(r'(?:\b(?:password|passphrase|private key|otp|one.time (?:password|code)|verification code|recovery phrase|seed phrase|access token|api.?key|bearer)\b|(?:sk-|ghp_|AKIA|xox[baprs]-)[\w-]{8,}|(?:\d[ -]?){13,19}|\b\d{3}-\d{2}-\d{4}\b)',re.I)
def matches(value,patterns):
    return any(p.strip().casefold() in value.casefold() for p in re.split(r'[,\n]',patterns) if p.strip())
def safeurl(url):
    p=urlsplit(url)
    if p.scheme not in ('http','https') or not p.hostname or p.username or p.password:return ''
    return urlunsplit((p.scheme,p.netloc,p.path,'',''))
def eligible(context,cfg,browsers=()):
    if not context or time.time()-context.get('ts',0)>2 or context.get('unsafe'):raise ValueError('Unverified workspace')
    active=None
    for w in context['windows']:
        label=w['app']+' '+w['title']
        if not w['app'] or BANNED.search(label) or SECRET.search(label):raise ValueError('Sensitive window')
        if cfg['fullPause'] and w.get('full'):raise ValueError('Fullscreen')
        url=''
        if BROWSER.search(w['app']):
            candidates=[b for b in browsers if b.get('title') and b['title'] in w['title'] and time.time()-b['ts']<2]
            if len(candidates)!=1 or not (url:=safeurl(candidates[0]['url'])):raise ValueError('Unverified browser')
        label+=' '+url
        if matches(label,cfg['exclude']) or (cfg['allow'] and not matches(label,cfg['allow'])):raise ValueError('Source rules')
        if w['active']:active=dict(app=w['app'],title=w['title'],url=url,desktop=context.get('desktop',''),activity=context.get('activity',''),project=w['app'],action=context.get('action',''))
    if not active:raise ValueError('No eligible focus')
    return active

def ocr(im,lang):
    cmd=['tesseract','stdin','stdout','-l',lang,'--psm','11','-c','tessedit_create_tsv=1']
    if lang=='eng' and (Path(sys.prefix)/'tessdata/eng.traineddata').is_file():cmd+=['--tessdata-dir',str(Path(sys.prefix)/'tessdata')]
    p=subprocess.run(cmd,input=binary(im,'PPM'),capture_output=True,timeout=35,env={**os.environ,'OMP_THREAD_LIMIT':'2'})
    if p.returncode or not p.stdout.startswith(b'level'):raise RuntimeError("OCR failed. Check language data.")
    lines={}
    for line in p.stdout.decode(errors='replace').splitlines()[1:]:
        parts=line.split('\t',11)
        if len(parts)!=12 or parts[0]!='5' or not parts[11].strip():continue
        x,y,w,h=map(int,parts[6:10])
        lines.setdefault(tuple(parts[1:5]),[]).append([x,y,w,h,parts[11],int(float(parts[10]))])
    return list(lines.values())
def inspect(im,cfg):
    im=im.convert('RGB');draw=ImageDraw.Draw(im)
    tags=[];boxes=[];text=[]
    for line in cfg['zones'].splitlines():
        if not line.strip():continue
        x,y,w,h=map(float,line.split(','))
        if min(x,y,w,h)<0 or x+w>100 or y+h>100:raise ValueError('Zone requires x,y,width,height in percent')
        draw.rectangle((x*im.width/100,y*im.height/100,(x+w)*im.width/100,(y+h)*im.height/100),fill='#101018');tags.append('masked')
    # Never request decoded content from the detector.
    gray=cv2.cvtColor(np.asarray(im),cv2.COLOR_RGB2GRAY)
    detector=cv2.QRCodeDetector()
    found,points=detector.detectMulti(gray)
    if not found:
        found,points=detector.detect(gray)
    qr=[]
    if found:
        tags.append('qr')
        for points_ in points:
            x,y,w,h=cv2.boundingRect(points_)
            qr.append((x-12,y-12,x+w+12,y+h+12))
    screened=im.copy()
    for rect in qr:ImageDraw.Draw(screened).rectangle(rect,fill='#14141a')
    sensitive=False
    for words in ocr(screened,cfg['language']):
        line=' '.join(w[4] for w in words)
        if SECRET.search(line):
            sensitive=True;tags.append('masked');continue
        boxes.extend(words);text.append(line)
    if sensitive:
        # A value can be several lines away from its label.
        raise ValueError('Sensitive text')
    original=binary(im,lossless=True) if qr and cfg['qrTrust'] else None
    hue=cv2.cvtColor(np.asarray(screened.resize((80,60))),cv2.COLOR_RGB2HSV)
    for name,l,h in [('red',0,10),('orange',11,20),('yellow',21,35),('green',36,80),('blue',81,124),('purple',125,155),('pink',156,179)]:
        if ((hue[:,:,0]>=l)&(hue[:,:,0]<=h)&(hue[:,:,1]>90)&(hue[:,:,2]>90)).mean()>.045:tags.append(name)
    if gray.mean()<100:tags.append('dark')
    return screened,dict(text='\n'.join(text),tags=' '.join(set(tags))),boxes,original

