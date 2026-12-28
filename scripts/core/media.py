"""Local bounded adapters. No remote model or automatic rights grant."""
from sources import read, digest, check, plain
from pathlib import Path
import hashlib, os, subprocess, json, re, stat, io, functools, math
IMAGES=set('jpg jpeg png gif webp tif tiff bmp heic avif'.split())
AV=set('mp4 mov webm mkv avi m4v wav flac mp3 ogg m4a aac'.split())
TEXT=set('md txt html htm eml csv tsv json jsonl docx xlsx pdf'.split())
FORMATS=sorted(IMAGES|AV|TEXT|set('vtt srt zip pptx odt ods doc xls psd svg ai xml pages'.split()))
def fingerprint(path,limit,sink=None):
    h=hashlib.sha256()
    with os.fdopen(os.open(plain(path),os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as src:
        a=os.fstat(src.fileno())
        check(stat.S_ISREG(a.st_mode) and a.st_nlink==1 and a.st_size<=limit,'asset frame or size')
        n=0
        while True:
            b=src.read(1024*1024)
            if not b:break
            n+=len(b);check(n<=limit,'growth')
            h.update(b)
            if sink:sink.write(b)
        z=path.stat(follow_symlinks=False)
        check(n==a.st_size and all(getattr(a,k)==getattr(z,k) for k in ('st_dev','st_ino','st_mtime_ns','st_ctime_ns','st_nlink')),'source changed')
    return h.hexdigest(),n
def command(argv,stdin=None):
    p=subprocess.run(argv,input=stdin,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60,check=True)
    check(len(p.stdout)<=16000000,'adapter output limit')
    return p.stdout
def ocr(b,lang):
    check(re.fullmatch('[a-zA-Z0-9_+]+',lang),'OCR language')
    return command(['tesseract','stdin','stdout','-l',lang],b).decode().strip()
def spans(text):
    def seconds(t):
        n=[float(x) for x in t.replace(',','.').split(':')]
        return sum(x*60**i for i,x in enumerate(reversed(n)))
    found={}
    for block in re.split(r'\n\s*\n',text.replace('\r','')):
        m=re.search(r'([\d:.,]+)\s+-->\s+([\d:.,]+)[^\n]*\n(.+)',block,re.S)
        if m:
            a,b=map(seconds,m.groups()[:2]);check(0<=a<b and math.isfinite(b),'caption range')
            found[f'cue:{len(found)+1}']=dict(start=a,end=b,text=m[3].strip())
    check(found,'no captions')
    return found
def image_data(path,opt,info):
    from PIL import Image,ImageStat
    with Image.open(path) as im:
        check(im.width*im.height<=40000000,'pixel limit')
        ex=im.getexif()
        info.update(width=im.width,height=im.height,mode=im.mode,frames=getattr(im,'n_frames',1),
                    captured=str(ex.get(36867,ex.get(306,''))),author=str(ex.get(315,'')),
                    color_profile=bool(im.info.get('icc_profile')),orientation=str(ex.get(274,'')))
        tiny=im.convert('L').resize((9,8));pixels=list(tiny.getdata())
        info['dhash']='%016x'%sum((pixels[i]>pixels[i+1])<<j for j,i in enumerate(i for i in range(72) if i%9!=8))
        info['contrast']=round(ImageStat.Stat(tiny).stddev[0],2)
        info['review_flags']=[k for k,v in [('small',min(im.size)<300),('low contrast',info['contrast']<12)] if v]
    if opt.get('ocr'):
        text=ocr(read(path,32000000),opt.get('language','eng'))
        if text:return {'ocr:1':{'text':text}}
    return {}
def ff(path):
    return ['ffmpeg','-nostdin','-loglevel','error','-threads','1','-protocol_whitelist','file','-format_whitelist','mov,matroska,webm,avi,wav,flac,mp3,ogg,aac','-i',str(path)]
def av_data(path,opt,info,generated):
    probe=json.loads(command(['ffprobe','-v','error','-protocol_whitelist','file','-format_whitelist','mov,matroska,webm,avi,wav,flac,mp3,ogg,aac','-show_entries','stream=index,codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels:format=duration','-of','json',str(path)]))
    streams=probe['streams'];duration=float(probe['format'].get('duration',0))
    check(math.isfinite(duration) and duration>=0,'duration')
    info.update(streams=streams,seconds=duration)
    video=any(s.get('codec_type')=='video' for s in streams)
    audio=any(s.get('codec_type')=='audio' for s in streams)
    info['kind']='video' if video else 'audio'
    seconds=min(duration,float(opt.get('seconds',180)))
    info['sample_seconds']=seconds
    rows={}
    if video and seconds>0 and opt.get('frames'):
        # Scene cuts sampled at two frames per second, bounded by sample horizon.
        raw=command(ff(path)+['-t',str(seconds),'-vf','fps=2,scale=32:18,format=gray','-f','rawvideo','pipe:1'])
        cuts=[0.0];last=None
        for i in range(0,len(raw),576):
            x=raw[i:i+576]
            if last and sum(abs(a-b) for a,b in zip(x,last))/576>=35 and i/1152<seconds:cuts.append(i/1152)
            last=x
        info['scenes']=[dict(start=a,end=b) for a,b in zip(cuts,cuts[1:]+[seconds])]
        for i,t in enumerate(cuts[:opt.get('max_frames',8)]):
            frame=command(ff(path)+['-ss',str(t),'-frames:v','1','-vf','scale=480:-2','-f','image2pipe','-c:v','png','pipe:1'])
            if frame:
                generated[f'frame-{i}.png']=frame
                info['scenes'][i]['frame']=digest(frame)
                if opt.get('ocr'):
                    text=ocr(frame,opt.get('language','eng'))
                    if text:rows[f'frame:{t}']=dict(start=t,text=text)
    if audio and seconds>0 and opt.get('audio'):
        from array import array
        pcm=command(ff(path)+['-vn','-t',str(seconds),'-ac','1','-ar','8000','-f','s16le','pipe:1'])
        a=array('h',pcm)
        info['quiet_seconds']=[i//8000 for i in range(0,len(a),8000) if max(map(abs,a[i:i+8000]),default=0)<200]
    if audio and opt.get('speech') and seconds>0:
        # Local cached model directory only. No download or shell.
        import whisper
        model=plain(opt['speech'])
        check(model.is_file() and model.suffix=='.pt','approved local model required')
        import numpy as np
        pcm=command(ff(path)+['-vn','-t',str(min(seconds,240)),'-ac','1','-ar','16000','-f','f32le','pipe:1'])
        data=whisper.load_model(str(model),device='cpu').transcribe(np.frombuffer(pcm,dtype='<f4').copy(),fp16=False,verbose=None)
        for i,x in enumerate(data['segments']):
            rows[f'speech:{i}']={k:x[k] for k in ['start','end','text']}
    return rows
def describe(path,ext,opt,info):
    rows={};generated={}
    info['kind']='image' if ext in IMAGES else 'media' if ext in AV else 'captions' if ext in ('srt','vtt') else 'document' if ext in TEXT else 'binary'
    try:
        if ext in IMAGES:rows=image_data(path,opt,info)
        elif ext in AV:rows=av_data(path,opt,info,generated)
        elif ext in ('srt','vtt'):rows=spans(read(path,4000000).decode('utf-8-sig'))
    except Exception as e:info['adapter_gap']=type(e).__name__
    return rows,generated
def pdf_text(path,opt):
    result={}
    for i in range(1,opt.get('pdf_pages',3)+1):
        try:b=command(['pdftoppm','-f',str(i),'-l',str(i),'-scale-to','1400','-singlefile','-png',str(path)])
        except subprocess.CalledProcessError:break
        if not b:break
        s=ocr(b,opt.get('language','eng'))
        if s:result[f'ocr-page:{i}']={'text':s}
    return result
