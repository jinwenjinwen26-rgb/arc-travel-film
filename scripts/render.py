#!/usr/bin/env python3
"""Render an original arc-match-cut storyboard. Python 3.10+, FFmpeg/ffprobe."""
import argparse, json, math, platform, subprocess, sys, wave
from pathlib import Path
sys.dont_write_bytecode=True
try:
    import cv2 as cv
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
except ImportError:
    sys.exit('Use a project venv with numpy, pillow, and opencv-python-headless.')
cv.setNumThreads(2)
LINE=.505
def working_plate(pic,size,s):
    W,H=size
    pw,ph=pic.size
    center=s.get('anchor')
    if center is None:
        box_w=min(pw,ph*W/H); box_h=box_w*H/W
        px,py=pw*.5,ph*.5
        ox,oy=px-box_w*.5,py-box_h*.5
        mode='center crop'
    else:
        if len(center)!=2 or not all(.02<float(z)<.98 for z in center):
            raise ValueError('Anchor must be [x, y] inside the source.')
        px,py=pw*center[0],ph*center[1]
        scale=max(W*.5/px,W*.5/(pw-px),H*LINE/py,H*(1-LINE)/(ph-py))
        box_w,box_h=W/scale,H/scale
        ox,oy=px-box_w*.5,py-box_h*LINE
        mode='manually selected crop anchor'
    rect=(max(0.,ox),max(0.,oy),min(pw,ox+box_w),min(ph,oy+box_h))
    if box_w/pw<.52 or box_h/ph<.52:
        raise ValueError('Crop discards over 48% of a dimension; pick a better frame.')
    enlarged=box_w+1<W or box_h+1<H
    frame=pic.resize((W,H),Image.Resampling.LANCZOS,box=rect)
    if enlarged:
        frame=frame.filter(ImageFilter.UnsharpMask(radius=1.15,percent=42,threshold=4))
    return frame,mode,rect,enlarged

def font(config,n,serif=False):
    if config.get('font'):
        return ImageFont.truetype(config['font'],n,index=config.get('font_index',0))
    desc='PingFang SC:style=Regular' if platform.system()=='Darwin' else 'Noto Sans CJK SC:style=Regular'
    try:
        match=subprocess.check_output(['fc-match','-f','%{file}|%{index}|%{family}',desc],text=True,stderr=subprocess.DEVNULL)
        file,idx,family=match.split('|',2)
        if any(x in family for x in ('PingFang SC','Noto Sans CJK SC','Source Han Sans SC','Source Han Sans CN','思源黑体')):
            return ImageFont.truetype(file,n,index=int(idx or 0))
    except (OSError,subprocess.SubprocessError,ValueError):
        pass
    system_fonts=Path('/System/Library/AssetsV2/com_apple_MobileAsset_Font8')
    options=[('/System/Library/Fonts/STHeiti Light.ttc',0),
        ('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',2),
        ('C:/Windows/Fonts/msyh.ttc',0)]
    options=[(str(f),3) for f in system_fonts.glob('*/AssetData/PingFang.ttc')]+options
    for file,i in options:
        if Path(file).exists():
            f=ImageFont.truetype(file,n,index=i)
            if 'PingFang' in file and 'SC' not in f.getname()[0]:continue
            return f
    raise ValueError('Choose a CJK sans font in plan.font, or install Noto Sans CJK SC.')

def caption(frame,text,face,y=.425,tone='auto'):
    W,H=frame.size
    if not .22<=float(y)<=.74:
        raise ValueError('caption_y must be within .22–.74.')
    if tone not in ('auto','light','dark'):
        raise ValueError('caption_color must be auto, light or dark.')
    draw=ImageDraw.Draw(frame)
    cx,cy=round(W*.5),round(H*y)
    # Moderate tracking on compact CJK labels, not on Latin words.
    chars=list(text) if text and all('\u3400'<=ch<='\u9fff' for ch in text) else [text]
    widths=[draw.textlength(ch,font=face) for ch in chars]
    gap=face.size*.10
    full=sum(widths)+gap*(len(chars)-1)
    if full>W*.84:raise ValueError('Shorten the caption or reduce type size.')
    x=cx-full/2
    box=(max(0,round(x)),max(0,cy-face.size//2),min(W,round(x+full+1)),min(H,cy+face.size//2+1))
    # Select one legible polarity per shot, not per frame, to prevent flicker.
    if tone=='auto':
        luma=float(np.median(np.asarray(frame.crop(box).convert('L').resize((32,12)))))
        tone='dark' if luma>=155 else 'light'
    fg,bg=((25,25,21),(227,222,209)) if tone=='dark' else ((247,243,230),(40,37,30))
    for ch,w in zip(chars,widths):
        draw.text((round(x),cy),ch,font=face,anchor='lm',fill=fg,stroke_width=max(1,round(H*.00062)),stroke_fill=bg)
        x+=w+gap
    return tone

def video_info(path):
    p=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_streams','-of','json',str(path)]))
    if not p.get('streams'):raise ValueError(f'No video stream: {path.name}')
    v=p['streams'][0];w,h=v['width'],v['height']
    if v.get('disposition',{}).get('attached_pic'):raise ValueError('Attached cover art is not a motion clip.')
    if any(x.get('rotation',0) for x in v.get('side_data_list',[])) or v.get('sample_aspect_ratio') not in (None,'N/A','0:1','1:1'):
        raise ValueError('Normalize rotation and pixel aspect to a square-pixel video before editing.')
    if w*h>3840*2160:raise ValueError('Prepare a local edit proxy at 4K or below.')
    return w,h

def video_frames(path,size,fps,n,start=0):
    if not math.isfinite(start) or start<0:raise ValueError('video_start must be a finite nonnegative number of seconds.')
    w,h=size;nb=w*h*3
    proc=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-ss',str(start),'-noautorotate','-i',str(path),'-map','0:v:0','-an','-sn','-vf',f'fps={fps}','-frames:v',str(n),'-threads','1','-pix_fmt','rgb24','-f','rawvideo','pipe:1'],stdout=subprocess.PIPE)
    try:
        for _ in range(n):
            raw=proc.stdout.read(nb)
            if len(raw)!=nb:raise ValueError(f'{path.name} is shorter than the selected frame range; choose a new trim.')
            yield Image.frombytes('RGB',size,raw)
        if proc.wait():raise RuntimeError(f'Decoding failed: {path.name}')
    finally:
        proc.stdout.close()
        if proc.poll() is None:proc.kill()
        proc.wait()

def enforce_profile(cfg,rows,counts,fps):
    if cfg.get('profile')!='motion-travel':return
    text_count=sum(bool(str(s.get('label','')).strip()) for s in rows[:-1])
    if text_count<math.ceil((len(rows)-1)*.70):
        raise ValueError('motion-travel requires short center labels on at least 70% of pre-title shots.')
    moves=[n for s,n in zip(rows,counts) if s.get('video')]
    if len(moves)<2 or sum(moves)/fps<cfg['seconds']*.175:
        raise ValueError('motion-travel requires at least two moving clips totaling 17.5% of the edit. Deliver a clearly labelled static/2.5D draft if clips are unavailable.')

def out_frame(im,m,size,u,motion,fx,index):
    W,H=size;x0,y0=W*.5,H*LINE
    val=max(0,min(1,u));ease=val*val*(3-2*val)
    z=1+abs(motion)*(ease if motion>=0 else 1-ease)
    scale=m['scale']*z;ox=x0+(m['off'][0]-x0)*z;oy=y0+(m['off'][1]-y0)*z
    if fx in {'water','flag','mist'}:
        xx,yy=motion_grid(size);amp={'water':2.6,'flag':4.2,'mist':1.2}[fx]*(H/1080)
        a=np.maximum(0,(yy/H-.59)/.41) if fx=='water' else np.maximum(0,1-abs(yy/H-.71)*5)
        # Preserve the central hard-cut registration zone.
        a*=np.minimum(1,np.abs(yy/H-LINE)*10)
        dy=amp*a*np.sin(xx/W*18+yy/H*12-index*.18)
        dx=amp*.52*a*np.sin(yy/H*27-index*.16)
        out=cv.remap(im,(xx+dx-ox)/scale,(yy+dy-oy)/scale,cv.INTER_CUBIC,borderMode=cv.BORDER_REPLICATE)
    else:
        out=cv.warpAffine(im,np.array([[scale,0,ox],[0,scale,oy]]),(W,H),flags=cv.INTER_CUBIC,borderMode=cv.BORDER_REPLICATE)
    return Image.fromarray(out)
GRIDS={}
def motion_grid(size):
    if size not in GRIDS:
        x,y=np.meshgrid(np.arange(size[0],dtype=np.float32),np.arange(size[1],dtype=np.float32));GRIDS[size]=x,y
    return GRIDS[size]
def synth(out,secs,cuts):
    sr=48000;n=round(sr*secs);t=np.arange(n)/sr;rng=np.random.default_rng(613)
    raw=np.zeros(n);noise=rng.standard_normal(n)
    raw+=.008*np.interp(t,np.arange(0,n,48)/sr,noise[::48])*(.6+.3*np.sin(t*5)**2)
    def add(at,x):
        i=round(at*sr);l=max(0,min(len(x),n-i));raw[i:i+l]+=x[:l]
    notes=[220,261.626,293.66,329.63,392,440,392,329.63,293.66,261.626]
    for k,sec in enumerate(np.arange(0,max(.1,secs-1.7),.5)):
        x=np.arange(round(.53*sr))/sr;f=notes[k%len(notes)]
        env=np.minimum(1,x/.012)*np.exp(-8*x)
        add(float(sec),(.052*np.sin(2*np.pi*f*x)+.021*np.sin(2*np.pi*f*2.004*x))*env)
    for k,sec in enumerate(cuts):
        x=np.arange(round(.21*sr))/sr
        add(sec,(.10*np.sin(2*np.pi*(80*x-36*x*x))+.013*rng.standard_normal(len(x)))*np.minimum(1,x/.009)*np.exp(-23*x))
    x=np.arange(round(1.4*sr))/sr
    add(max(0,secs-1.65),(.04*np.sin(2*np.pi*220*x)+.025*np.sin(2*np.pi*329.63*x))*np.minimum(1,x/.04)*np.exp(-3*x))
    raw*=np.minimum(1,t/.024)*np.minimum(1,(secs-t)/.28)
    pcm=np.clip(np.column_stack((raw,.88*raw+.12*np.roll(raw,101)))*32767,-32767,32767).astype('<i2')
    with wave.open(str(out),'wb') as w:w.setnchannels(2);w.setsampwidth(2);w.setframerate(sr);w.writeframes(pcm.tobytes())
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('plan',type=Path);p.add_argument('out',type=Path);p.add_argument('--sheet-only',action='store_true');p.add_argument('--encoder',choices=['auto','libx264','h264_videotoolbox'],default='auto');args=p.parse_args()
    cfg=json.loads(args.plan.read_text());out=args.out
    out.mkdir(parents=True,exist_ok=True)
    W,H=cfg.get('size',[3840,2160]);fps=cfg.get('fps',24);goal=cfg['seconds']
    if not(0<fps<=60 and 0<W<=3840 and 0<H<=3840 and W*H<=3840*2160 and W%2==H%2==0):raise ValueError('Invalid video dimensions or rate')
    rows=cfg['shots'];nn=[int(s['frames']) for s in rows]
    if not rows or min(nn)<=0 or sum(nn)!=round(fps*goal):raise ValueError('Timeline must match declared frame count.')
    if (out/'film.mp4').exists() and not args.sheet_only:raise FileExistsError('Use a new output directory; not overwriting film.mp4.')
    roots=args.plan.resolve().parent
    if cfg.get('font'):cfg['font']=str(roots/Path(cfg['font']).expanduser())
    if not args.sheet_only:enforce_profile(cfg,rows,nn,fps)
    film=out/'film.mp4'
    rendering=out/'film-in-progress.mp4'
    if rendering.exists() and not args.sheet_only:raise FileExistsError('Choose a clean output folder for rendering.')
    plate_dir=out/'plates-working'
    plate_dir.mkdir(exist_ok=True)
    encoder=args.encoder
    if encoder=='auto':
        # Codec capability probing requires no external tools or network.
        candidates=subprocess.check_output(['ffmpeg','-hide_banner','-encoders'],text=True)
        encoder='h264_videotoolbox' if platform.system()=='Darwin' and 'h264_videotoolbox' in candidates else 'libx264'
    enc=['-c:v',encoder]
    enc+=['-b:v','12M','-allow_sw','1'] if encoder=='h264_videotoolbox' else ['-preset','fast','-crf','18']
    cuts=[0.,*(np.cumsum(nn)[:-1]/fps)]
    audio=Path(cfg['audio']).expanduser() if cfg.get('audio') else None
    if audio and not audio.is_absolute():audio=roots/audio
    if not audio and not args.sheet_only:audio=out/'score.wav';synth(audio,goal,cuts)
    thumbw=320;thumbh=round(320*H/W);cols=4
    sheet=Image.new('RGB',(cols*thumbw,math.ceil(len(rows)/cols)*(thumbh+22)),'#122021')
    label_font=font(cfg,round(H*.035));title_font=font(cfg,round(H*.059));tag_font=font(cfg,round(H*.022))
    rep=[];idx=0
    worker=None
    if not args.sheet_only:
        worker=subprocess.Popen(['ffmpeg','-hide_banner','-loglevel','error','-n','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(fps),'-i','-','-i',str(audio),'-map','0:v','-map','1:a','-af','apad','-t',f'{goal:.6f}',*enc,'-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-movflags','+faststart',str(rendering)],stdin=subprocess.PIPE)
    try:
        for i,(s,n) in enumerate(zip(rows,nn)):
            vid=s.get('video')
            if bool(vid)==bool(s.get('image')):
                raise ValueError('Each shot needs exactly one image or video input.')
            file=vid or s['image']
            if vid:
                if s.get('video_origin') not in ('original_footage','generated_video','original_animation'):
                    raise ValueError('Provide video_origin for each original motion shot.')
                if any(s.get(k) for k in ('fx','motion','zoom')):
                    raise ValueError('Do not add still-photo motion effects to the video layer.')
                src_size=video_info(roots/file)
                vstart=float(s.get('video_start',0))
                samples=video_frames(roots/file,src_size,fps,1,vstart+n//2/fps) if args.sheet_only else video_frames(roots/file,src_size,fps,n,vstart)
                pic=next(samples)
            else:
                pic=ImageOps.exif_transpose(Image.open(roots/file)).convert('RGB')
                src_size=pic.size
            def plate(pic):
                if s.get('crop'):pic=pic.crop(tuple(s['crop']))
                return working_plate(pic,(W,H),s)
            work,mode,rect,enlarged=plate(pic)
            workfile=plate_dir/f'{i+1:02d}.jpg'
            work.save(workfile,quality=96,subsampling=0)
            if enlarged: quality='upscaled'
            elif s.get('source_kind')=='generated_native': quality='native-size generated input'
            else: quality='size sufficient, provenance not asserted'
            zoom=float(s.get('zoom',1))
            if not 1<=zoom<=1.6:raise ValueError('Use a better asset rather than extreme zoom.')
            cx,cy=W*.5,H*LINE
            m=dict(scale=zoom,off=(cx*(1-zoom),cy*(1-zoom)))
            shot_record=dict(index=i+1,file=file,label=s.get('label'),frame_in=idx,frames=n,mode=mode,
                original_size=src_size,crop=rect,working_file=str(workfile.relative_to(out)),working_size=[W,H],detail_status=quality,
                input_kind='motion_clip' if vid else 'procedural_still' if s.get('motion',.035) or s.get('fx') else 'still')
            rep.append(shot_record)
            if vid:shot_record.update(video_origin=s['video_origin'],video_start=vstart,action=s.get('action'))
            im=np.asarray(work) if not vid else None
            label_y=float(s.get('caption_y',cfg.get('caption_y',.425)))
            polarity=s.get('caption_color','auto')
            last=i==len(rows)-1 and cfg.get('title')
            if (last or s.get('label')):
                overlay_text=cfg['title'] if last else s['label']
                polarity=caption(work.copy(),overlay_text,title_font if last else label_font,label_y,polarity)
            difference=0.;last_thumb=None;reference_thumb=None
            sample_step=max(1,round(fps*.24))
            for j in ([n//2] if args.sheet_only else range(n)):
                if vid:
                    f=work.copy() if j==0 or args.sheet_only else plate(next(samples))[0]
                    th=np.asarray(f.resize((192,108),Image.Resampling.BILINEAR).convert('L'),dtype=np.int16)
                    if last_thumb is not None:difference=max(difference,float((np.abs(th-last_thumb)>8).mean()))
                    if reference_thumb is not None:difference=max(difference,float((np.abs(th-reference_thumb)>8).mean()))
                    if j%sample_step==0:reference_thumb=th
                    last_thumb=th
                else:
                    f=out_frame(im,m,(W,H),j/max(1,n-1),s.get('motion',.035),s.get('fx'),idx+j)
                if last:
                    delay=round(float(cfg.get('title_delay',0))*fps)
                    if not 0<=delay<n:raise ValueError('title_delay must leave room for the final title.')
                    if j>=delay:caption(f,cfg['title'],title_font,label_y,polarity)
                    tag=cfg.get('subtitle','AI 生成 · 非实拍')
                    if tag:
                        ImageDraw.Draw(f).text((W*.958,H*.95),tag,font=tag_font,anchor='rm',fill=(244,239,224),stroke_width=max(1,round(H*.0008)),stroke_fill=(30,28,25))
                elif s.get('label'):
                    caption(f,s['label'],label_font,label_y,polarity)
                if j==n//2:
                    y=i//cols*(thumbh+22);x=i%cols*thumbw
                    thumbs=f.resize((thumbw,thumbh),Image.Resampling.LANCZOS);sheet.paste(thumbs,(x,y))
                    ImageDraw.Draw(sheet).text((x+5,y+thumbh+4),f'{i+1:02} / frame {idx}',fill='white')
                if worker:worker.stdin.write(f.tobytes())
            if vid:
                next(samples,None)
                if not args.sheet_only:
                    shot_record['max_frame_change_fraction']=round(difference,5)
                    if difference<.0008:
                        raise ValueError(f'{file} shows no visible frame change; replace it or use a still input.')
            print(f'{i+1:02} {file}: {mode}; {n} frames',flush=True)
            idx+=n
    finally:
        active_error=sys.exc_info()[0] is not None
        if worker:
            worker.stdin.close()
            rc=worker.wait()
            if active_error or rc:rendering.unlink(missing_ok=True)
    media=None
    if worker:
        if rc:raise RuntimeError('FFmpeg failed: '+str(rc))
        probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-show_entries','format=duration:stream=codec_type,nb_read_frames,width,height,r_frame_rate','-of','json',str(rendering)]))
        v=next(s for s in probe['streams'] if s['codec_type']=='video')
        if (v['width'],v['height'],int(v['nb_read_frames']))!=(W,H,idx) or all(s['codec_type']!='audio' for s in probe['streams']) or abs(float(probe['format']['duration'])-goal)>1/fps:raise RuntimeError('Decoded media did not match the plan.')
        rendering.rename(film)
        media=probe
    sheet.save(out/'review.jpg',quality=90)
    (out/'arc-audit.json').write_text(json.dumps(dict(workflow='standalone',screen_anchor_if_selected=[.5,LINE],size=[W,H],seconds=goal,frames=idx,caption_font=label_font.getname(),caption_y_default=cfg.get('caption_y',.425),motion_clip_seconds=sum(x['frames'] for x in rep if x['input_kind']=='motion_clip')/fps,shots=rep,media=media),indent=2,ensure_ascii=False))
if __name__=='__main__':main()
