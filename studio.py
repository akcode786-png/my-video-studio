import base64,time,asyncio,glob,hashlib,json,os,re,subprocess as sp,sys,urllib.parse,urllib.request
UA={"User-Agent":"MyVideoStudio/1.0 (https://github.com/akcode786-png/my-video-studio)"}
def get(url):
    return retry(lambda:urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=40).read())
def retry(fn,n=4):
    for i in range(n):
        try: return fn()
        except Exception:
            if i==n-1: raise
            time.sleep(3*(i+1))
def run(*a,cwd=None): sp.run(a,check=True,cwd=cwd)

def split_parts(text,short):
    head=r"(?im)^\s*(?:part|حصہ)\s*[0-9۰-۹]+\s*[:\-–.]?[ \t]*"
    parts=[p.strip() for p in re.split(head,text) if p.strip()]
    if not short: return parts
    out=[]
    for p in parts:            # about 55 seconds per short
        cur,n=[],0
        for s in sentences(p):
            w=len(s.split())
            if cur and n+w>100: out.append(" ".join(cur));cur,n=[],0
            cur.append(s);n+=w
        if cur: out.append(" ".join(cur))
    return out
def sentences(p):
    return [s.strip() for s in re.split(r"(?<=[۔.!?؟])\s+|\n+",p) if s.strip()]

def scenes(part,topic):
    res,query,buf=[],topic,""
    for s in sentences(part):
        m=re.search(r"\[visual:\s*(.*?)\]",s,re.I)
        if m:
            if buf: res.append((buf,query));buf=""
            query=m.group(1);s=re.sub(r"\[visual:.*?\]","",s,flags=re.I).strip()
        if buf and len(buf)+len(s)>200: res.append((buf,query));buf=""
        buf=(buf+" "+s).strip()
    if buf: res.append((buf,query))
    return res

def to_urdu(t):
    if re.search(r"[\u0600-\u06FF]",t): return t
    q=urllib.parse.urlencode({"text":t,"itc":"ur-t-i0-und","num":1})
    r=json.loads(get("https://inputtools.google.com/request?"+q))
    if r[0]!="SUCCESS": raise RuntimeError("Roman Urdu conversion failed")
    return " ".join(x[1][0] for x in r[1])

def tts(text,voice,out,pitch="+0Hz"):
    import edge_tts
    retry(lambda:asyncio.run(edge_tts.Communicate(text,voice,rate="-5%",pitch=pitch).save(out)))

missed=[]
def translate(text,src,to):
    g=urllib.parse.urlencode({"client":"gtx","sl":src,"tl":to,"dt":"t","q":text})
    m=urllib.parse.urlencode({"q":text[:500],"langpair":src+"|"+to})
    def google(): return "".join(x[0] for x in json.loads(get("https://translate.googleapis.com/translate_a/single?"+g))[0])
    def memory():
        r=json.loads(get("https://api.mymemory.translated.net/get?"+m))
        if int(r["responseStatus"])!=200: raise RuntimeError(r.get("responseDetails"))
        return r["responseData"]["translatedText"]
    for fn in (google,memory):
        try: return fn()
        except Exception as e: print("::warning::Translator",fn.__name__,"failed:",str(e)[:150])
    missed.append(1);os.makedirs("out",exist_ok=True)
    open("out/WARNING-subtitles-not-translated.txt","w").write("Free translators were busy. Some subtitles are in the voice language. Generate again later.")
    return text

def openverse(query):
    q=urllib.parse.urlencode({"q":query,"page_size":20})
    r=json.loads(get("https://api.openverse.org/v1/images/?"+q))["results"]
    return [{"url":i["url"],"mime":"image/jpeg","descriptionurl":i.get("foreign_landing_url"),
      "extmetadata":{"Artist":{"value":i.get("creator") or "?"},"LicenseShortName":{"value":i.get("license","?")}}} for i in r]

found={};used=set();credits=[]
def wiki(host,params):
    q=urllib.parse.urlencode(dict(params,action="query",format="json",prop="imageinfo",iiprop="url|extmetadata|mime|size",iiurlwidth=1920))
    r=json.loads(get(f"https://{host}/w/api.php?{q}"))
    if "query" not in r: raise RuntimeError("no results "+json.dumps(r)[:200])
    return [p["imageinfo"][0] for p in r["query"]["pages"].values() if p.get("imageinfo")]
SOURCES=[
    ("Wikipedia",lambda q:wiki("en.wikipedia.org",{"titles":q,"redirects":1,"generator":"images","gimlimit":100})),
    ("Commons",lambda q:wiki("commons.wikimedia.org",{"generator":"search","gsrsearch":q,"gsrnamespace":6,"gsrlimit":40})),
    ("Openverse",lambda q:openverse(q))]
def footage(query,out):
    try:
        if ("video",query) not in found:
            found["video",query]=wiki("commons.wikimedia.org",{"generator":"search","gsrsearch":query+" filetype:video","gsrnamespace":6,"gsrlimit":20})
        ok=[i for i in found["video",query] if i.get("size",10**9)<60_000_000 and i.get("width",0)>=640 and i["url"] not in used]
        if not ok: return False
        i=ok[0];used.add(i["url"])
        open(out,"wb").write(get(i["url"]))
        m=i.get("extmetadata",{})
        credits.append("%s | %s | %s"%(i.get("descriptionurl"),re.sub("<.*?>","",m.get("Artist",{}).get("value","?")),m.get("LicenseShortName",{}).get("value","?")))
        return True
    except Exception as e:
        print("::warning::No video clip for",query,"-",str(e)[:150]);return False

def picture(query,out):
    for name,source in SOURCES:
        try:
            if (name,query) not in found: found[name,query]=source(query)
        except Exception as e:
            print("::warning::",name,"search failed:",str(e)[:200]);continue
        ok=[i for i in found[name,query] if i.get("mime") in("image/jpeg","image/png") and i.get("width",1000)>=500]
        for i in ([i for i in ok if i["url"] not in used] or ok)[:4]:
            used.add(i["url"])
            try: open(out,"wb").write(get(i.get("thumburl",i["url"])))
            except Exception as e:
                print("::warning:: picture download failed:",str(e)[:150]);continue
            m=i.get("extmetadata",{})
            credits.append("%s | %s | %s"%(i.get("descriptionurl"),re.sub("<.*?>","",m.get("Artist",{}).get("value","?")),m.get("LicenseShortName",{}).get("value","?")))
            return
    print("::warning::No picture for",query,"- plain background used")
    missed.append(1);os.makedirs("out",exist_ok=True)
    open("out/WARNING-pictures-missing.txt","w").write("Picture services were busy. Some scenes have a plain background. Generate again later.")
    run("ffmpeg","-y","-v","error","-f","lavfi","-i","color=0x16213e:s=1920x1080","-frames:v","1","-c:v","png","-f","image2","-update","1",out)

def cartoon(scene,topic,out):
    url=f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CF_ACCOUNT_ID']}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    prompt=f"3D animated cartoon illustration, colorful, friendly, centered subject, no text. Topic: {topic}. Scene: {scene}"[:2000]
    req=urllib.request.Request(url,json.dumps({"prompt":prompt,"steps":6}).encode(),
        {"Authorization":"Bearer "+os.environ["CF_API_TOKEN"],"Content-Type":"application/json"})
    r=json.loads(retry(lambda:urllib.request.urlopen(req,timeout=120).read()))
    open(out,"wb").write(base64.b64decode(r["result"]["image"]))

def stamp(t): return "00:%02d:%06.3f"%(t//60,t%60)

def clip(text,query,cfg,folder,who=""):
    ai=bool(chosen(cfg) or cfg.get("style") in STYLES)
    key=hashlib.md5(json.dumps([text,query,cfg["voice"],cfg["format"],cfg["quality"],cfg["subs"],bool(cfg.get("cartoon")),5]+([chosen(cfg),cfg.get("style"),who] if ai else [])).encode()).hexdigest()[:12]
    out=f"{folder}/{key}.mp4"
    note=f"{folder}/{key}.credit"
    if os.path.exists(out) and not os.path.exists(out+".retry"):   # resume: finished scenes are reused
        if os.path.exists(note): credits.append(open(note,encoding="utf-8").read())
        return out
    failures=len(missed)
    spoken=to_urdu(text) if cfg["voice"].startswith("ur") else text
    mp3,img,srt=f"{folder}/{key}.mp3",f"{folder}/{key}.img",f"{key}.srt"
    tts(spoken,voice_for(who,cfg),mp3)
    d=float(sp.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",mp3]))+0.35
    before=len(credits)
    if ai:     # chosen characters or style need AI pictures
        video=False;style=style_of(cfg);names=people(cfg)
        refs=[character(n,PEOPLE[n],folder,style) for n in names]
        who_is=" ".join(f"Image {i} shows {PEOPLE[n]}; keep the same face and clothes." for i,n in enumerate(names))
        en=to_english(spoken,cfg)
        flux(f"{style} {who_is} Topic: {query}. Scene: {en}",img,*((576,1024) if cfg["format"]=="vertical" else (1024,576)),refs)
    elif cfg.get("cartoon"):     # AI drawing per scene; an error stops the part instead of mixing styles
        video=False;cartoon(spoken if cfg["voice"].startswith("en") else translate(spoken,"ur","en"),query,img)
    else:
        video=footage(query,img)
        if not video: picture(query,img)
    if len(credits)>before: open(note,"w",encoding="utf-8").write(credits[-1])
    a,b=(1280,720) if cfg["quality"]=="720" else (1920,1080)
    W,H=(b,a) if cfg["format"]=="vertical" else (a,b)
    n=int(d*25)+1
    vf=(f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=25,setsar=1" if video else
        f"scale={W*3//2}:{H*3//2}:force_original_aspect_ratio=increase,crop={W*3//2}:{H*3//2},"
        f"zoompan=z='1+0.12*on/{n}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={n}:s={W}x{H}:fps=25")
    if cfg["subs"]!="none":
        lang=cfg["voice"][:2]
        def tr(to):
            if to==lang: return spoken
            return translate(spoken,lang,to)
        sub="\n".join(tr(x) for x in (["en","ur"] if cfg["subs"]=="both" else [cfg["subs"]]))
        open(f"{folder}/{srt}","w",encoding="utf-8").write(f"1\n{stamp(0)} --> {stamp(d)}\n{sub}\n".replace(".",",",2))
        size,margin=(11,60) if H>W else (17,20)
        vf+=f",subtitles={srt}:force_style='FontSize={size},MarginV={margin},Outline=1'"
    vf+=f",fade=in:d=0.3,fade=out:st={d-0.3:.2f}:d=0.3,format=yuv420p"
    tmp=key+".tmp.mp4"
    run("ffmpeg","-y","-v","error",*(["-stream_loop","-1"] if video else []),"-i",os.path.basename(img),"-i",os.path.basename(mp3),
        "-filter_complex",f"[0:v]{vf}[v];[1:a]apad[a]","-map","[v]","-map","[a]","-t",f"{d:.2f}",
        "-c:v","libx264","-preset","veryfast","-crf","23","-c:a","aac","-ar","44100","-ac","2",tmp,cwd=folder)
    os.replace(f"{folder}/{tmp}",out)
    if len(missed)>failures: open(out+".retry","w").close()
    elif os.path.exists(out+".retry"): os.remove(out+".retry")
    return out

# ---- cartoon story mode: fixed characters, title banner, short subtitles, one voice per character ----
CAST={"bandar":"a small brown monkey with big round eyes, a red vest, standing upright",
      "sher":"a big golden lion with a fluffy dark orange mane and a small golden crown, standing upright"}
ALIAS={"monkey":"bandar","lion":"sher","بندر":"bandar","شیر":"sher"}
NARRATOR=("narrator","راوی")

# ---- one character system for every video type ----
PEOPLE={"boy":"a young boy with short dark hair and a blue shirt","girl":"a young girl with long brown hair and a pink dress"}
ALIAS.update({"larka":"boy","larki":"girl","لڑکا":"boy","لڑکی":"girl"})
ANIMALS=("saanp","snake","سانپ","sher","bandar")
STYLES={"3d":"High quality 3D animated movie character and scenery, soft cinematic lighting.","realistic":"Photorealistic video frame, real people, natural light.","cinematic":"Cinematic film still, dramatic lighting, shallow depth of field.",
 "story":"Warm storybook illustration.","funny":"Funny comedy cartoon, exaggerated expressions.","educational":"Clean bright educational illustration."}
def chosen(cfg): c=cfg.get("character");return c if c in("boy","girl","both") else ""
def style_of(cfg):
    s=STYLES.get(cfg.get("style"));return s+" Absolutely no text, no letters, no captions." if s else STYLE
def people(cfg): return ["boy","girl"] if chosen(cfg)=="both" else [chosen(cfg)] if chosen(cfg) else []
def voice_for(who,cfg):
    g=who if who in PEOPLE else chosen(cfg) if chosen(cfg)!="both" else ""
    if not g: return cfg["voice"]
    ur=cfg["voice"].startswith("ur")
    return {"boy":("en-US-GuyNeural","ur-PK-AsadNeural"),"girl":("en-US-JennyNeural","ur-PK-UzmaNeural")}[g][ur]
def cast_lines(scenes,cfg):
    """Gives human speakers the chosen Boy/Girl role. Animals stay as written."""
    mode=chosen(cfg)
    if not mode: return scenes
    named={w for sc in scenes for w,_ in sc["lines"] if w}; role={}; n=0
    for w in (w for sc in scenes for w,_ in sc["lines"] if w and w not in ANIMALS):
        if w not in role: role[w]=mode if mode!="both" else w if w in PEOPLE else ("boy","girl")[len([x for x in role if x not in PEOPLE])%2]
    for sc in scenes:
        new=[]
        for w,l in sc["lines"]:
            if mode=="both" and not named: w=("boy","girl")[n%2];n+=1
            new.append((role.get(w,w),l))
        sc["lines"]=new
    return scenes

def story(text):
    """Script -> scenes of (speaker, line). Headings and speaker names are never spoken."""
    cast,res,scene,who=dict(CAST),[],None,""
    for line in text.splitlines():
        line=re.sub(r"^\s*[*•]\s+","",line).strip()
        d=re.match(r"(?i)^character\s+([^:]{1,30}):\s*(.+)$",line)
        if d: cast[ALIAS.get(d[1].strip().lower(),d[1].strip().lower())]=d[2];continue
        if not line: who="";continue
        h=re.match(r"(?i)^(?:scene|part|منظر|حصہ)\s*[0-9۰-۹]+\s*[:\-–—.]?\s*(.*)$",line)
        if h: scene={"title":h[1],"lines":[]};res.append(scene);who="";continue
        if re.match(r"(?i)^the end\b",line): line="The End"; who=""
        n=re.match(r"^([^:\"“”.!?]{1,20}):\s*(.*)$",line)
        if n and len(n[1].split())<=2:
            who=ALIAS.get(n[1].strip().lower(),n[1].strip().lower());line=n[2]
        line=re.sub(r"\[visual:.*?\]|[\"“”]|[\U0001F000-\U0001FAFF\u2600-\u27BF]","",line).strip()
        if not line: continue
        if scene is None or len(scene["lines"])>=8: scene={"title":"","lines":[]};res.append(scene)
        scene["lines"].append(("" if who in NARRATOR else who,line))
    return [x for x in res if x["lines"]],cast

def story_parts(scenes,short):
    if not short: return [scenes]
    out,cur,n=[],[],0
    for sc in scenes:
        w=sum(len(l.split()) for _,l in sc["lines"])
        if cur and n+w>110: out.append(cur);cur,n=[],0
        cur.append(sc);n+=w
    if cur: out.append(cur)
    return out

def flux(prompt,out,W,H,refs=()):
    """FLUX.2 klein 4B (free daily allowance). refs = character pictures, each smaller than 512x512."""
    mark="----studio"+hashlib.md5(prompt.encode()).hexdigest()
    body=b""
    for k,v in (("prompt",prompt[:2000]),("width",str(W)),("height",str(H))):
        body+=f'--{mark}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    for i,path in enumerate(refs[:4]):
        body+=f'--{mark}\r\nContent-Disposition: form-data; name="input_image_{i}"; filename="ref{i}.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'.encode()
        body+=open(path,"rb").read()+b"\r\n"
    body+=f"--{mark}--\r\n".encode()
    url=f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CF_ACCOUNT_ID']}/ai/run/@cf/black-forest-labs/flux-2-klein-4b"
    req=urllib.request.Request(url,body,{"Authorization":"Bearer "+os.environ["CF_API_TOKEN"],"Content-Type":"multipart/form-data; boundary="+mark})
    r=json.loads(retry(lambda:urllib.request.urlopen(req,timeout=180).read()))
    open(out+".tmp","wb").write(base64.b64decode(r["result"]["image"]));os.replace(out+".tmp",out)

STYLE="High quality 3D animated movie still, cinematic lighting, expressive faces. Absolutely no text, no letters, no captions, no speech bubbles."

def character(name,desc,folder,style=STYLE):
    out=f"{folder}/char-{hashlib.md5((name+desc+(style if style!=STYLE else '')).encode()).hexdigest()[:10]}.jpg"
    if not os.path.exists(out): flux(f"Character design of {desc}. Full body, front view, plain light background. {style}",out,448,448)
    return out

def mmss(t): return "%d:%02d:%05.2f"%(t//3600,t%3600//60,t%60)

def chunks(text,n=6):
    w=text.split()
    return [" ".join(w[i:i+n]) for i in range(0,len(w),n)] or [""]

def to_english(text,cfg): return text if cfg["voice"].startswith("en") else translate(text,"ur","en")

def cartoon_part(scenes,cast,cfg,folder,number):
    a,b=(1280,720) if cfg["quality"]=="720" else (1920,1080)
    W,H=(b,a) if cfg["format"]=="vertical" else (a,b)
    iw,ih=(576,1024) if H>W else (1024,576)
    title=re.sub(r"[{}\\\n]"," ",cfg["topic"]).strip().upper()
    title=" ".join(title.split()[:6])
    others=[];clips=[];srt=[];clock=0.0
    for sc in scenes:
        lines=[(w,l,to_urdu(l) if cfg["voice"].startswith("ur") else l) for w,l in sc["lines"]]
        for w,_,_ in lines:
            if w and w not in others: others.append(w)
        everything=(sc["title"]+" "+" ".join(w+" "+l for w,l,_ in lines)).lower()
        names=[n for n in cast if n in everything or any(k in everything for k,v in ALIAS.items() if v==n)]
        names+=[w for w,_,_ in lines if w and w not in names]
        if chosen(cfg): names=people(cfg)+[w for w,_,_ in lines if w and w not in PEOPLE]
        names=list(dict.fromkeys(names))[:4]
        desc=[cast.get(n) or PEOPLE.get(n) or f"a friendly cartoon character called {n}" for n in names]
        refs=[character(n,d,folder,style_of(cfg)) for n,d in zip(names,desc)]
        action=" ".join([sc["title"]]+[s for w,_,s in lines if not w]).strip()
        action=to_english(to_urdu(action) if cfg["voice"].startswith("ur") else action,cfg) if action else "the characters talking with each other"
        who=" ".join(f"Image {i} shows {d}; keep exactly the same face, colors and clothes." for i,d in enumerate(desc))
        prompt=f"{style_of(cfg)} {who}{' The boy and the girl are two different people interacting.' if chosen(cfg)=='both' else ''} Scene: {action}. Setting: {to_english(to_urdu(cfg['topic']) if cfg['voice'].startswith('ur') else cfg['topic'],cfg)}. Keep faces in the middle, leave calm space at top and bottom."
        img=f"{folder}/scene-{hashlib.md5(json.dumps([prompt,iw,ih]).encode()).hexdigest()[:12]}.jpg"
        if not os.path.exists(img): flux(prompt,img,iw,ih,refs)
        for w,line,spoken in lines:
            voice,pitch=voice_for(w,cfg),"+0Hz"
            if w and w not in PEOPLE and not chosen(cfg):
                i=others.index(w)
                if voice.startswith("ur"): voice=("ur-PK-AsadNeural","ur-PK-UzmaNeural")[i//3%2]
                pitch={"sher":"-22Hz","bandar":"+30Hz"}.get(w) or ("+15Hz","-12Hz","+45Hz")[i%3]
            english="" if cfg["subs"]=="none" else to_english(spoken,cfg)
            key=hashlib.md5(json.dumps([spoken,voice,pitch,img,title,cfg["subs"],W,H,english]).encode()).hexdigest()[:12]
            mp3,ass,out=f"{folder}/{key}.mp3",f"{key}.ass",f"{folder}/{key}.mp4"
            tts(spoken,voice,mp3,pitch)
            d=float(sp.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",mp3]))+0.3
            low=40 if H<=W else 190
            styles=[("Title",64 if H>W else 54,"&H0000E5FF",8,90 if H>W else 24),("Sub",40,"&H00FFFFFF",2,low)]
            head=(f"[Script Info]\nScriptType: v4.00+\nPlayResX: {720 if H>W else 1280}\nPlayResY: {1280 if H>W else 720}\nWrapStyle: 0\n\n[V4+ Styles]\n"
              "Format: Name,Fontname,Fontsize,PrimaryColour,OutlineColour,BackColour,Bold,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV\n"
              +"".join(f"Style: {n},Noto Sans,{z},{c},&H00000000,&H64000000,-1,1,4,1,{al},40,40,{mv}\n" for n,z,c,al,mv in styles)
              +"\n[Events]\nFormat: Layer,Start,End,Style,Text\n")
            events=f"Dialogue: 0,{mmss(0)},{mmss(d)},Title,{title}\n"
            if cfg["subs"]!="none":
                shown=spoken if cfg["subs"]=="ur" else english
                pieces=chunks(shown);total=sum(map(len,pieces)) or 1;t=0.0
                for piece in pieces:
                    e=t+d*len(piece)/total
                    piece=re.sub(r"[{}\\]","",piece)
                    both=piece+(r"\N"+spoken if cfg["subs"]=="both" and t==0 else "")
                    events+=f"Dialogue: 0,{mmss(t)},{mmss(e)},Sub,{both}\n"
                    srt.append((clock+t,clock+e,piece));t=e
            open(f"{folder}/{ass}","w",encoding="utf-8").write(head+events)
            n=int(d*25)+1
            vf=(f"scale={W*3//2}:{H*3//2}:force_original_aspect_ratio=increase,crop={W*3//2}:{H*3//2},"
                f"zoompan=z='1+0.08*on/{n}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={n}:s={W}x{H}:fps=25,subtitles={ass},format=yuv420p")
            run("ffmpeg","-y","-v","error","-i",os.path.basename(img),"-i",os.path.basename(mp3),
                "-filter_complex",f"[0:v]{vf}[v];[1:a]apad[a]","-map","[v]","-map","[a]","-t",f"{d:.2f}",
                "-c:v","libx264","-preset","veryfast","-crf","23","-c:a","aac","-ar","44100","-ac","2",os.path.basename(out),cwd=folder)
            clips.append(out);clock+=float("%.2f"%d)
    if srt:
        def st(t): return "%02d:%02d:%06.3f"%(t//3600,t%3600//60,t%60)
        open(f"out/part-{number:02d}.srt","w",encoding="utf-8").write("".join(
            f"{i}\n{st(x).replace('.',',')} --> {st(y).replace('.',',')}\n{z}\n\n" for i,(x,y,z) in enumerate(srt,1)))
    return clips

def concat(files,out):
    lst=out+".txt"
    open(lst,"w").write("".join(f"file '{os.path.abspath(f)}'\n" for f in files))
    run("ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",lst,"-c","copy",out)
    os.remove(lst)

def load(project):
    base=f"projects/{project}"
    for f in ("settings.json","script.txt"):
        if not os.path.isfile(f"{base}/{f}"): sys.exit(f"::error::Missing {base}/{f}. Open the app and press Generate.")
    try: cfg=json.load(open(base+"/settings.json",encoding="utf-8-sig"))
    except ValueError as e: sys.exit(f"::error::settings.json is not valid JSON: {e}")
    ok={"format":("wide","vertical"),"subs":("en","ur","both","none"),"quality":("720","1080"),"voice":("ur-PK-AsadNeural","ur-PK-UzmaNeural","en-US-GuyNeural")}
    for k,v in ok.items():
        if cfg.get(k) not in v: sys.exit(f"::error::settings.json: '{k}' must be one of {v}")
    if not open(base+"/script.txt",encoding="utf-8-sig").read().strip(): sys.exit("::error::Script is empty")
    if (cfg.get("cartoon") or (not cfg.get("animate") and chosen(cfg)) or cfg.get("style") in STYLES) and not (os.environ.get("CF_ACCOUNT_ID") and os.environ.get("CF_API_TOKEN")):
        sys.exit("::error::Cartoon, Boy/Girl/Both and Style need repository secrets CF_ACCOUNT_ID and CF_API_TOKEN")
    cfg.setdefault("short",False);cfg.setdefault("combine",True);cfg.setdefault("topic",project.replace("-"," "))
    return base,cfg

def main(project):
    base,cfg=load(project)
    os.makedirs("cache",exist_ok=True);os.makedirs("out",exist_ok=True)
    parts=split_parts(open(base+"/script.txt",encoding="utf-8-sig").read(),cfg["short"])
    if cfg.get("cartoon") or cfg.get("animate"):
        scenes_,cast=story(open(base+"/script.txt",encoding="utf-8-sig").read())
        cast_lines(scenes_,cfg);cfg["cast"]=cast
        parts=story_parts(scenes_,cfg["short"])
    if not parts: sys.exit("Script is empty")
    done,failed=[],[]
    for n,p in enumerate(parts,1):
        try:
            raw=f"cache/part{n}.mp4"
            concat(__import__("puppet").part(p,cfg,"cache",n) if cfg.get("animate") else
                   cartoon_part(p,cast,cfg,"cache",n) if cfg.get("cartoon") else
                   [clip(t,q,cfg,"cache",("boy","girl")[i%2] if chosen(cfg)=="both" else chosen(cfg)) for i,(t,q) in enumerate(scenes(p,cfg["topic"]))],raw)
            final=f"out/part-{n:02d}.mp4"
            music=base+"/music.mp3"
            if cfg.get("music") and not os.path.exists(music):   # built-in soft ambient tone
                music="cache/ambient.wav"
                run("ffmpeg","-y","-v","error","-f","lavfi","-i","aevalsrc=(0.3*sin(2*PI*110*t)+0.2*sin(2*PI*164.81*t)+0.15*sin(2*PI*220*t))*(0.7+0.3*sin(2*PI*0.125*t)):d=64",music)
            if os.path.exists(music):
                run("ffmpeg","-y","-v","error","-i",raw,"-stream_loop","-1","-i",music,"-filter_complex",
                  "[1:a]volume=0.10[m];[0:a][m]amix=inputs=2:duration=first:normalize=0[a]",
                  "-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-ar","44100",final)
            else: os.replace(raw,final)
            done.append(final);print("Finished part",n,"of",len(parts),flush=True)
        except Exception as e:
            print("::error::Part",n,"failed:",type(e).__name__,str(e).replace(chr(10)," ")[:500],flush=True);failed.append(n)
    if cfg["combine"] and len(done)>1 and not failed: concat(done,"out/complete.mp4")
    if credits: open("out/image-credits.txt","w",encoding="utf-8").write("\n".join(credits))
    if failed: sys.exit(f"Failed parts {failed}. Press Generate again to retry them.")
if __name__=="__main__":
    sys.modules["studio"]=sys.modules[__name__]
    load(sys.argv[1]) if "--check" in sys.argv else main(sys.argv[1])
