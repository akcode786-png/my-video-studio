import asyncio,glob,hashlib,json,os,re,subprocess as sp,sys,urllib.parse,urllib.request
UA={"User-Agent":"MyVideoStudio/1.0 (personal project)"}
def get(url):
    return urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=40).read()
def run(*a,cwd=None): sp.run(a,check=True,cwd=cwd)

def split_parts(text,short):
    head=r"(?im)^\s*(?:part|حصہ)\s*[0-9۰-۹]+\s*[:\-–.]?.*$"
    parts=[p.strip() for p in re.split(head,text) if p.strip()]
    if not short: return parts
    out=[]
    for p in parts:            # about 55 seconds per short
        cur,n=[],0
        for s in sentences(p):
            w=len(s.split())
            if cur and n+w>120: out.append(" ".join(cur));cur,n=[],0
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
    for i in range(3):
        try: return asyncio.run(edge_tts.Communicate(text,voice,rate="-5%").save(out))
        except Exception as e:
            err=e
    print("::warning::edge-tts failed:",type(err).__name__,str(err)[:300],"- using backup Google voice",flush=True)
    sp.run([sys.executable,"-m","pip","install","-q","gTTS"],check=True)
    from gtts import gTTS
    gTTS(text,lang=voice.split("-")[0]).save(out)

found={};used=set();credits=[]
def picture(query,out):
    try:
        if query not in found:
            q=urllib.parse.urlencode({"action":"query","format":"json","generator":"search",
              "gsrsearch":query+" filetype:bitmap","gsrnamespace":6,"gsrlimit":40,
              "prop":"imageinfo","iiprop":"url|extmetadata|mime","iiurlwidth":1920})
            pages=json.loads(get("https://commons.wikimedia.org/w/api.php?"+q))["query"]["pages"]
            found[query]=[p["imageinfo"][0] for p in sorted(pages.values(),key=lambda p:p["index"])]
        ok=[i for i in found[query] if i.get("mime") in("image/jpeg","image/png")]
        fresh=[i for i in ok if i["url"] not in used] or ok
        i=fresh[0];used.add(i["url"])
        open(out,"wb").write(get(i.get("thumburl",i["url"])))
        m=i.get("extmetadata",{})
        credits.append("%s | %s | %s"%(i.get("descriptionurl"),
          re.sub("<.*?>","",m.get("Artist",{}).get("value","?")),m.get("LicenseShortName",{}).get("value","?")))
    except Exception as e:
        print("No image for",query,e)
        run("ffmpeg","-y","-v","error","-f","lavfi","-i","color=0x16213e:s=1920x1080","-frames:v","1","-c:v","png","-f","image2","-update","1",out)

def stamp(t): return "00:%02d:%06.3f"%(t//60,t%60)

def clip(text,query,cfg,folder):
    key=hashlib.md5(json.dumps([text,query,cfg["voice"],cfg["format"],cfg["quality"],cfg["subs"]]).encode()).hexdigest()[:12]
    out=f"{folder}/{key}.mp4"
    if os.path.exists(out): return out          # resume: finished scenes are reused
    spoken=to_urdu(text) if cfg["voice"].startswith("ur") else text
    mp3,img,srt=f"{folder}/{key}.mp3",f"{folder}/{key}.img",f"{key}.srt"
    tts(spoken,cfg["voice"],mp3)
    d=float(sp.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",mp3]))+0.35
    picture(query,img)
    a,b=(1280,720) if cfg["quality"]=="720" else (1920,1080)
    W,H=(b,a) if cfg["format"]=="vertical" else (a,b)
    n=int(d*25)+1
    vf=(f"scale={W*3//2}:{H*3//2}:force_original_aspect_ratio=increase,crop={W*3//2}:{H*3//2},"
        f"zoompan=z='1+0.12*on/{n}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={n}:s={W}x{H}:fps=25")
    if cfg["subs"]!="none":
        sub=spoken
        if cfg["subs"]=="en" and cfg["voice"].startswith("ur"):
            try:
                from deep_translator import GoogleTranslator
                sub=GoogleTranslator(source="ur",target="en").translate(spoken)
            except Exception as e: print("Translation failed, using Urdu",e)
        open(f"{folder}/{srt}","w",encoding="utf-8").write(f"1\n{stamp(0)} --> {stamp(d)}\n{sub}\n".replace(".",",",2))
        size,margin=(11,60) if H>W else (17,20)
        vf+=f",subtitles={srt}:force_style='FontSize={size},MarginV={margin},Outline=1'"
    vf+=f",fade=in:d=0.3,fade=out:st={d-0.3:.2f}:d=0.3,format=yuv420p"
    tmp=key+".tmp.mp4"
    run("ffmpeg","-y","-v","error","-i",os.path.basename(img),"-i",os.path.basename(mp3),
        "-filter_complex",f"[0:v]{vf}[v];[1:a]apad[a]","-map","[v]","-map","[a]","-t",f"{d:.2f}",
        "-c:v","libx264","-preset","veryfast","-crf","23","-c:a","aac","-ar","44100","-ac","2",tmp,cwd=folder)
    os.replace(f"{folder}/{tmp}",out)
    return out

def concat(files,out):
    lst=out+".txt"
    open(lst,"w").write("".join(f"file '{os.path.abspath(f)}'\n" for f in files))
    run("ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",lst,"-c","copy",out)

def main(project):
    base=f"projects/{project}"
    cfg=json.load(open(base+"/settings.json",encoding="utf-8"))
    os.makedirs("cache",exist_ok=True);os.makedirs("out",exist_ok=True)
    parts=split_parts(open(base+"/script.txt",encoding="utf-8").read(),cfg["short"])
    if not parts: sys.exit("Script is empty")
    done,failed=[],[]
    for n,p in enumerate(parts,1):
        try:
            raw=f"cache/part{n}.mp4"
            concat([clip(t,q,cfg,"cache") for t,q in scenes(p,cfg["topic"])],raw)
            final=f"out/part-{n:02d}.mp4"
            music=base+"/music.mp3"
            if os.path.exists(music):
                run("ffmpeg","-y","-v","error","-i",raw,"-stream_loop","-1","-i",music,"-filter_complex",
                  "[1:a]volume=0.10[m];[0:a][m]amix=inputs=2:duration=first:normalize=0[a]",
                  "-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-ar","44100",final)
            else: os.replace(raw,final)
            done.append(final);print("Finished part",n,"of",len(parts),flush=True)
        except Exception as e:
            print("::error::Part",n,"failed:",type(e).__name__,str(e).replace(chr(10)," ")[:500],flush=True);failed.append(n)
    if cfg["combine"] and len(done)>1 and not failed: concat(done,"out/complete.mp4")
    open("out/image-credits.txt","w",encoding="utf-8").write("\n".join(credits))
    if failed: sys.exit(f"Failed parts {failed}. Press Generate again to retry them.")
if __name__=="__main__": main(sys.argv[1])
