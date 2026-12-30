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

def tts(text,voice,out):
    import edge_tts
    retry(lambda:asyncio.run(edge_tts.Communicate(text,voice,rate="-5%").save(out)))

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

def clip(text,query,cfg,folder):
    key=hashlib.md5(json.dumps([text,query,cfg["voice"],cfg["format"],cfg["quality"],cfg["subs"],bool(cfg.get("cartoon")),5]).encode()).hexdigest()[:12]
    out=f"{folder}/{key}.mp4"
    note=f"{folder}/{key}.credit"
    if os.path.exists(out) and not os.path.exists(out+".retry"):   # resume: finished scenes are reused
        if os.path.exists(note): credits.append(open(note,encoding="utf-8").read())
        return out
    failures=len(missed)
    spoken=to_urdu(text) if cfg["voice"].startswith("ur") else text
    mp3,img,srt=f"{folder}/{key}.mp3",f"{folder}/{key}.img",f"{key}.srt"
    tts(spoken,cfg["voice"],mp3)
    d=float(sp.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",mp3]))+0.35
    before=len(credits)
    if cfg.get("cartoon"):     # AI drawing per scene; an error stops the part instead of mixing styles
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
    if cfg.get("cartoon") and not (os.environ.get("CF_ACCOUNT_ID") and os.environ.get("CF_API_TOKEN")):
        sys.exit("::error::Cartoon style needs repository secrets CF_ACCOUNT_ID and CF_API_TOKEN")
    cfg.setdefault("short",False);cfg.setdefault("combine",True);cfg.setdefault("topic",project.replace("-"," "))
    return base,cfg

def main(project):
    base,cfg=load(project)
    os.makedirs("cache",exist_ok=True);os.makedirs("out",exist_ok=True)
    parts=split_parts(open(base+"/script.txt",encoding="utf-8-sig").read(),cfg["short"])
    if not parts: sys.exit("Script is empty")
    done,failed=[],[]
    for n,p in enumerate(parts,1):
        try:
            raw=f"cache/part{n}.mp4"
            concat([clip(t,q,cfg,"cache") for t,q in scenes(p,cfg["topic"])],raw)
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
    load(sys.argv[1]) if "--check" in sys.argv else main(sys.argv[1])
