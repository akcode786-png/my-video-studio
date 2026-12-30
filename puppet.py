"""Free 2D puppet animation: rigged characters, loudness-driven mouth, blink, gestures, walking, emotions."""
import array,hashlib,json,math,os,re,subprocess as sp
from PIL import Image,ImageDraw
import studio as S

K=(25,25,35)
LOOK={"saanp":((80,185,70),(35,35,40)),"sher":((240,175,50),(190,60,40)),"bandar":((140,90,55),(200,40,40)),
      "boy":((240,195,155),(50,110,200)),"girl":((240,195,155),(215,70,140))}
NAMES={"snake":"saanp","سانپ":"saanp","lion":"sher","شیر":"sher","monkey":"bandar","بندر":"bandar","لڑکا":"boy","لڑکی":"girl","larka":"boy","larki":"girl"}
MOODS=[("laugh",r"ہاہا|ہا ہا|ہنس|قہقہ"),("angry",r"غصہ|غصے|خبردار|بدتمیز"),("sad",r"افسوس|رو |رونے|دکھ|اداس|معاف"),
       ("surprised",r"اچانک|حیران|ارے|کیا!|\?!|ڈر"),("happy",r"خوش|واہ|شکریہ|دوست|مزہ|!")]
def mood(t): return next((m for m,p in MOODS if re.search(p,t)),"calm")
def kind(name,main):
    n=NAMES.get(name,name)
    if n in LOOK: return n
    if not n: return main
    return ("boy","girl","bandar","sher")[int(hashlib.md5(n.encode()).hexdigest(),16)%4]

def draw(k,t,mouth,m,talking,walking):
    """One character on a 600x800 transparent layer (feet at y=780)."""
    skin,cloth=LOOK[k]; im=Image.new("RGBA",(600,800)); d=ImageDraw.Draw(im)
    def oval(x,y,rx,ry,c,w=6): d.ellipse((x-rx,y-ry,x+rx,y+ry),fill=c,outline=K,width=w)
    def limb(pts,c,w):
        for col,wd in ((K,w+10),(c,w)):
            d.line(pts,fill=col,width=wd,joint="curve")
            for x,y in (pts[0],pts[-1]): d.ellipse((x-wd/2,y-wd/2,x+wd/2,y+wd/2),fill=col)
    step=math.sin(t*9) if walking else 0
    if k=="saanp":
        for i,(w,y) in enumerate(((190,730),(155,675),(115,625))): oval(300+12*math.sin(t*3+i),y,w,48,skin)
        limb([(470,735),(540,700+30*math.sin(t*4)),(565,650+40*math.sin(t*4))],skin,30)
    else:
        for s in (-1,1): limb([(300+s*55,610),(300+s*65+s*step*35,755-max(0,s*step)*45)],cloth if k in("boy","girl") else skin,48)
    oval(300,520,115,145,cloth)
    wave=math.sin(t*7)*35 if talking else math.sin(t*2)*6
    for s in (-1,1):
        up=talking and (int(t/1.6)%2==(s>0) or m in("laugh","surprised"))
        hand=(300+s*(195+wave*.4),390+wave) if up else (300+s*165,600+wave*.3)
        if m=="sad": hand=(300+s*130,620)
        limb([(300+s*85,455),(300+s*160,530),hand],cloth,38); oval(*hand,30,30,skin)
    if k=="saanp": d.arc((230,400,370,530),20,160,fill=(245,200,40),width=14)
    hx=300+(math.sin(t*3.1)*12 if talking else math.sin(t*1.3)*5)
    hy=260+math.sin(t*2.2)*6+(abs(math.sin(t*12))*-18 if m=="laugh" else 0)+(18 if m=="sad" else 0)
    if k=="sher": oval(hx,hy,205,200,(185,95,30))
    if k=="girl": oval(hx,hy+25,170,185,(60,35,30))
    if k in("bandar","sher","boy"):
        for s in (-1,1): oval(hx+s*(150 if k!="sher" else 125),hy-(0 if k!="sher" else 115),45,48,skin)
    oval(hx,hy,150,145,skin)
    if k=="boy": d.pieslice((hx-152,hy-158,hx+152,hy+40),195,345,fill=(55,35,25))
    if k=="girl": d.pieslice((hx-150,hy-155,hx+150,hy+30),190,350,fill=(60,35,30))
    if k in("bandar","sher"): oval(hx,hy+60,100,72,(250,220,170),4)
    blink=(t+.3*len(k))%3.4<.13
    for s in (-1,1):
        x,y=hx+s*58,hy-30
        if blink or m=="laugh": d.arc((x-30,y-18,x+30,y+22),200,340,fill=K,width=9)
        else:
            big=1.2 if m=="surprised" else 1
            oval(x,y,32*big,38*big,"white",5); oval(x+6*math.sin(t*.9),y+4,14,17,K,1); oval(x+3,y-3,5,5,"white",1)
        tilt={"angry":22,"sad":-18}.get(m,0); lift=20 if m=="surprised" else 0
        d.line([(x-s*32,y-52+tilt-lift),(x+s*32,y-52-tilt/3-lift)],fill=K,width=10)
    y=hy+68
    if mouth>.08:
        ry=12+44*mouth; rx=36+22*mouth*(1.3 if m in("happy","laugh") else 1)
        oval(hx,y,rx,ry,(110,20,35)); oval(hx,y+ry*.55,rx*.55,ry*.3,(235,100,115),1)
        if k=="saanp" and mouth>.6: d.line([(hx,y+ry-6),(hx,y+ry+35),(hx-14,y+ry+52),(hx,y+ry+35),(hx+14,y+ry+52)],fill=(220,30,60),width=7)
    elif m in("sad","angry"): d.arc((hx-45,y,hx+45,y+60),200,340,fill=K,width=8)
    else: d.arc((hx-50,y-45,hx+50,y+18),25,155,fill=K,width=8)
    return im

def cutout(path):
    """Removes the green screen and stands the character on the 600x800 layer."""
    im=Image.open(path).convert("RGBA")
    im.putdata([(r,g,b,0) if g>90 and g>r*1.3 and g>b*1.3 else (r,g,b,a) for r,g,b,a in im.getdata()])
    box=im.getbbox()
    if not box: raise RuntimeError("Character picture is empty. Generate again.")
    im=im.crop(box); r=min(600/im.width,760/im.height)
    im=im.resize((int(im.width*r),int(im.height*r)),Image.LANCZOS)
    layer=Image.new("RGBA",(600,800)); layer.paste(im,((600-im.width)//2,780-im.height)); return layer

POSES={"stand":"standing, mouth closed","talk":"standing, mouth wide open while speaking",
       "step1":"walking, left leg stepping forward, mouth closed","step2":"walking, right leg stepping forward, mouth closed"}
made={}
def sprites(name,cfg,folder):
    """Four poses of one AI character; the first one is the reference for the others."""
    desc=cfg.get("cast",{}).get(name) or S.PEOPLE.get(name) or f"a friendly cartoon {name}"
    style=S.style_of(cfg); key=hashlib.md5((desc+style).encode()).hexdigest()[:10]
    if key not in made:
        out,ref={},f"{folder}/pose-{key}-stand.jpg"
        for pose,how in POSES.items():
            path=f"{folder}/pose-{key}-{pose}.jpg"
            if not os.path.exists(path):
                same="" if pose=="stand" else "Image 0 is the character; keep exactly the same face, hair, clothes, size and camera. "
                S.flux(f"{style} {same}{desc}, {how}. Full body from head to shoes, three quarter front view, one character only, plain solid bright green screen background, no shadow.",path,384,496,[] if pose=="stand" else [ref])
            out[pose]=cutout(path)
        made[key]=out
    return made[key]

def levels(mp3,n):
    a=array.array("h",sp.check_output(["ffmpeg","-v","error","-i",mp3,"-ac","1","-ar","8000","-f","s16le","-"]))
    v=[math.sqrt(sum(x*x for x in a[i*320:(i+1)*320])/320) for i in range(n)]
    top=sorted(v)[int(len(v)*.92)] or 1
    return [0 if x<top*.12 else min(1,x/top) for x in v]

def background(sc,cfg,folder,W,H):
    words=" ".join([sc["title"]]+[l for w,l in sc["lines"] if not w])[:500]
    out=f"{folder}/bg-{hashlib.md5(json.dumps([words,cfg['topic'],W]).encode()).hexdigest()[:12]}.jpg"
    if not os.path.exists(out):
        try:
            en=S.translate(S.to_urdu(words),"ur","en") if words else ""
            S.flux(f"3D cartoon background scenery only, empty, no people, no animals, no text. Story: {cfg['topic']}. {en}",out,*((576,1024) if H>W else (1024,576)))
        except Exception as e:
            print("::warning::AI background unavailable, using drawn background:",str(e)[:150])
            im=Image.new("RGB",(W,H),(135,206,245)); d=ImageDraw.Draw(im)
            d.ellipse((-W*.4,H*.62,W*.8,H*1.3),fill=(95,175,80)); d.ellipse((W*.3,H*.66,W*1.5,H*1.4),fill=(75,155,70))
            d.rectangle((0,H*.82,W,H),fill=(90,160,70)); d.ellipse((W*.75,H*.08,W*.9,H*.08+W*.15),fill=(255,225,90))
            return im
    im=Image.open(out).convert("RGB"); r=max(W/im.width,H/im.height)
    im=im.resize((math.ceil(im.width*r),math.ceil(im.height*r)))
    x,y=(im.width-W)//2,(im.height-H)//2
    return im.crop((x,y,x+W,y+H))

def part(scenes,cfg,folder,number):
    a,b=(1280,720) if cfg["quality"]=="720" else (1920,1080)
    W,H=(b,a) if cfg["format"]=="vertical" else (a,b)
    main=cfg.get("character")
    main={"auto":"saanp","both":"boy",None:"saanp","":"saanp"}.get(main,main); u=min(W,H)/720
    size={"small":34,"large":54}.get(cfg.get("subsize"),44)
    color={"yellow":"&H0000E5FF","green":"&H0080FF80"}.get(cfg.get("subcolor"),"&H00FFFFFF")
    align={"top":8,"middle":5}.get(cfg.get("subpos"),2)
    title=" ".join(re.sub(r"[{}\\\n]"," ",cfg["topic"]).split()[:6]).upper()
    clips,srt,clock,seen=[],[],0.0,set()
    for sc in scenes:
        bg=background(sc,cfg,folder,W,H)
        cast=list(dict.fromkeys(kind(w,main) for w,_ in sc["lines"] if w)) or [main]
        cast=list(dict.fromkeys(S.people(cfg)+cast))[:3]
        for w,line in sc["lines"]:
            who=kind(w,main); who=who if who in cast else cast[0]
            spoken=S.to_urdu(line) if cfg["voice"].startswith("ur") else line
            voice,pitch=S.voice_for(who if w else "",cfg),"+0Hz"
            if w:
                pitch={"sher":"-20Hz","bandar":"+28Hz","saanp":"+8Hz","boy":"+18Hz"}.get(who,"+0Hz")
            i=len(clips); mp3=f"{folder}/a{number}-{i}.mp3"; out=f"{folder}/v{number}-{i}.mp4"; ass=f"v{number}-{i}.ass"
            S.tts(spoken,voice,mp3,pitch)
            sec=float(sp.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",mp3]))+.3
            n=math.ceil(sec*25); d=n/25; lv=levels(mp3,n); m=mood(spoken)
            ev=f"Dialogue: 0,{S.mmss(0)},{S.mmss(d)},T,{title}\n"
            if cfg["subs"]!="none":
                text=spoken if cfg["subs"]=="ur" else S.to_english(spoken,cfg)
                pieces=S.chunks(text); total=sum(map(len,pieces)) or 1; t=0.0
                for j,piece in enumerate(pieces):
                    e=t+(sec-.3)*len(piece)/total; piece=re.sub(r"[{}\\]","",piece)
                    extra=r"\N"+spoken if cfg["subs"]=="both" and j==0 else ""
                    ev+=f"Dialogue: 0,{S.mmss(t)},{S.mmss(e)},S,{piece}{extra}\n"; srt.append((clock+t,clock+e,piece)); t=e
            pw,ph=(720,1280) if H>W else (1280,720)
            styles="".join(f"Style: {nm},Noto Sans,{z},{c},&H00000000,&H64000000,-1,1,4,1,{al},40,40,{mv}\n"
                for nm,z,c,al,mv in (("T",46,"&H0000E5FF",8,40),("S",size,color,align,130 if align==8 else 50)))
            open(f"{folder}/{ass}","w",encoding="utf-8").write(
                f"[Script Info]\nScriptType: v4.00+\nPlayResX: {pw}\nPlayResY: {ph}\nWrapStyle: 0\n\n[V4+ Styles]\n"
                "Format: Name,Fontname,Fontsize,PrimaryColour,OutlineColour,BackColour,Bold,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV\n"
                +styles+"\n[Events]\nFormat: Layer,Start,End,Style,Text\n"+ev)
            p=sp.Popen(["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r","25","-i","-",
                "-i",os.path.basename(mp3),"-filter_complex",f"[0:v]subtitles={ass},format=yuv420p[v];[1:a]apad[a]","-map","[v]","-map","[a]",
                "-t",f"{d:.2f}","-c:v","libx264","-preset","veryfast","-crf","23","-c:a","aac","-ar","44100","-ac","2",os.path.basename(out)],stdin=sp.PIPE,cwd=folder)
            enter=[c for c in cast if c not in seen]; seen.update(cast)
            real=cfg.get("style") in S.STYLES
            art={c:sprites(c,cfg,folder) for c in cast} if real else {}
            scale=min(W/len(cast)/520,H*(.55 if H>W else .72)/800); cw,ch=int(600*scale),int(800*scale)
            for f in range(n):
                t=f/25; frame=bg.copy()
                for pos,c in enumerate(cast):
                    come=min(2.0 if real else 1.2,d); walk=c in enter and t<come
                    x=W*(pos+.5)/len(cast)
                    if walk: x+=(1 if x>W/2 else -1)*W*.6*(1-t/come)
                    talk=c==who and lv[f]>0
                    if real:
                        pose=("step1","step2")[int(t/.25)%2] if walk else "talk" if c==who and lv[f]>.3 and f//3%2==0 else "stand"
                        layer=art[c][pose]
                    else: layer=draw(c,clock+t+pos,lv[f] if c==who else 0,m if c==who else ("happy" if m=="laugh" else "calm"),talk,walk)
                    layer=layer.resize((cw,ch),Image.LANCZOS)
                    bounce=int(abs(math.sin(t*9))*18*u) if walk else 0
                    frame.paste(layer,(int(x-cw/2),int(H*.88-ch*780/800)-bounce),layer)
                p.stdin.write(frame.tobytes())
            p.stdin.close()
            if p.wait(): raise RuntimeError("ffmpeg failed while animating")
            clips.append(out); clock+=d
    if srt:
        def st(t): return ("%02d:%02d:%06.3f"%(t//3600,t%3600//60,t%60)).replace(".",",")
        open(f"out/part-{number:02d}.srt","w",encoding="utf-8").write("".join(f"{i}\n{st(x)} --> {st(y)}\n{z}\n\n" for i,(x,y,z) in enumerate(srt,1)))
    return clips
