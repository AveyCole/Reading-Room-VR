"""Local ebook conversion and incremental Quest transfers."""
from pathlib import Path
from tools.library import build_library as lib
import hashlib,io,json,os,posixpath,shutil,struct,subprocess,sys,tempfile,zipfile,zlib
from urllib.parse import unquote
from xml.etree import ElementTree as ET
from PIL import Image,ImageOps

HOME=Path.home()
DATA=HOME/('Library/Application Support/Reading Room Companion' if sys.platform=='darwin' else 'Reading Room Companion')
PKG='com.aveycole.readingroom'
BASE='/sdcard/Android/data/'+PKG+'/files'
FILES=('texts.bin','covers.bin','catalog.bin')
FLAGS=getattr(subprocess,'CREATE_NO_WINDOW',0)
def run(*args,timeout=60):
    r=subprocess.run(args,capture_output=True,text=True,errors='replace',timeout=timeout,creationflags=FLAGS)
    if r.returncode:raise RuntimeError((r.stderr or r.stdout or 'Command failed').strip()[-500:])
    return r.stdout

def adb_path():
    exe='adb.exe' if os.name=='nt' else 'adb'
    dirs=[HOME/'AppData/Local/Android/Sdk/platform-tools',HOME/'Library/Android/sdk/platform-tools',HOME/'Downloads/platform-tools','/opt/homebrew/bin','/usr/local/bin']
    cfg=DATA/'adb-path'
    candidates=[Path(cfg.read_text())] if cfg.exists() else []
    if shutil.which(exe):candidates.append(Path(shutil.which(exe)))
    return next((p for p in candidates+[Path(d)/exe for d in dirs] if p.is_file()),None)

def detect():
    adb=adb_path()
    if not adb:return None,'Locate Android Platform Tools'
    rows=[l.split() for l in run(adb,'devices',timeout=12).splitlines()[1:] if l.strip()]
    if not rows:return None,'Connect Quest by USB'
    if len(rows)!=1:return None,'Connect only one device'
    serial,state=rows[0][:2]
    if state!='device':return None,'Allow USB debugging inside Quest'
    if 'package:' not in run(adb,'-s',serial,'shell','pm','path',PKG):return None,'Install Reading Room VR on Quest'
    return serial,'Quest connected'

def epub(path):
    with zipfile.ZipFile(path) as z:
        budget=96*1024*1024
        def read(name):
            nonlocal budget
            size=z.getinfo(name).file_size
            budget-=size
            if size>24*1024*1024 or budget<0:raise ValueError('EPUB too large for direct import')
            return z.read(name)
        opf=ET.fromstring(read('META-INF/container.xml')).find('.//{*}rootfile').attrib['full-path']
        root=ET.fromstring(read(opf))
        def member(item):
            return posixpath.normpath(posixpath.join(posixpath.dirname(opf),unquote(item.get('href').split('#')[0])))
        manifest={e.get('id'):e for e in root.findall('.//{*}manifest/{*}item')}
        coverid=next((m.get('content') for m in root.findall('.//{*}meta') if m.get('name')=='cover'),None)
        cover=None
        for key,item in manifest.items():
            if key==coverid or 'cover-image' in item.get('properties',''):
                try:cover=read(member(item))
                except KeyError:pass
                break
        chunks=[]
        def walk(e):
            tag=e.tag.split('}')[-1]
            if tag in ('script','style','svg','head','nav'):return
            if e.text:chunks.append(e.text)
            for child in e:
                walk(child)
                if child.tail:chunks.append(child.tail)
            if tag in ('p','div','br','li','h1','h2','h3','h4','blockquote','section'):chunks.append('\n\n')
        for ref in root.findall('.//{*}spine/{*}itemref'):
            item=manifest[ref.get('idref')]
            if item.get('media-type') not in ('application/xhtml+xml','text/html'):continue
            walk(ET.fromstring(read(member(item))))
            chunks.append('\n\n')
        return root.findtext('.//{*}metadata/{*}title') or path.stem,root.findtext('.//{*}metadata/{*}creator') or 'Unknown',''.join(chunks),cover

def calibre(path):
    base=Path(os.environ.get('CALIBRE_DIR','/Applications/calibre.app/Contents/MacOS' if sys.platform=='darwin' else r'C:\Program Files\Calibre2'))
    def tool(name):
        p=base/(name+'.exe' if os.name=='nt' else name)
        if not p.exists():raise ValueError('Install Calibre for this format or complex EPUB')
        return p
    with tempfile.TemporaryDirectory() as d:
        cover=Path(d)/'cover.jpg'
        txt=Path(d)/'body.txt'
        info=run(tool('ebook-meta'),path,'--get-cover',cover)
        meta={k.strip():v.strip() for k,_,v in (line.partition(':') for line in info.splitlines())}
        run(tool('ebook-convert'),path,txt,'--txt-output-encoding=utf-8','--newline=unix','--txt-output-formatting=plain',timeout=900)
        return meta.get('Title',path.stem),meta.get('Author(s)','Unknown'),txt.read_text(encoding='utf-8'),cover.read_bytes() if cover.exists() else None

def convert(path,genre):
    if lib.has_drm(str(path)):raise ValueError('Protected or damaged ebook')
    try:
        if path.suffix.lower()!='.epub':raise KeyError()
        title,author,raw,cover=epub(path)
    except (KeyError,ET.ParseError,AttributeError,ValueError):
        title,author,raw,cover=calibre(path)
    text=lib.encode_text(raw)
    if len(text)<100:raise ValueError('No readable text')
    image=None
    packed=b''
    if cover:
        try:
            with Image.open(io.BytesIO(cover)) as src:
                image=ImageOps.fit(src.convert('RGB'),(160,240))
            packed=zlib.compress(b''.join(struct.pack('<H',(r>>3)<<11|(g>>2)<<5|(b>>3)) for r,g,b in image.getdata()))
        except (OSError,ValueError,Image.DecompressionBombError):image=None
    return dict(title=title,author=author,genre=genre or 'My books',image=image,cover=packed,
                data=zlib.compress(text),size=len(text),uid=hashlib.sha256(text).digest()[:8])

def merge(old,new,books):
    def string(s):
        raw=lib.short(s,255)
        return bytes([len(raw)])+raw
    catalog=old/'catalog.bin'
    genres=[];seen=set();ids=set();rows=[];texts=bytearray();covers=bytearray()
    if catalog.exists():
        cat=catalog.read_bytes()
        magic,v,ng,nb=struct.unpack_from('<4sIII',cat)
        if magic!=b'GFLB' or v!=1 or ng>64:raise ValueError('Unknown library format')
        texts.extend((old/'texts.bin').read_bytes())
        if (old/'covers.bin').exists():covers.extend((old/'covers.bin').read_bytes())
        pos=16
        def readstr():
            nonlocal pos
            start=pos;pos+=cat[pos]+1
            return cat[start:pos]
        genres=[readstr() for _ in range(ng)]
        for _ in range(nb):
            start=pos
            if struct.unpack_from('<H',cat,pos)[0]>=ng:raise ValueError('Invalid genre')
            pos+=2
            seen.add((readstr().lower(),readstr().lower()))
            _,to,ts,co,cs,_,uid=struct.unpack_from('<6I8s',cat,pos)
            if to+ts>len(texts) or (cs and co+cs>len(covers)):raise ValueError('Incomplete headset library')
            ids.add(uid);pos+=32;rows.append(cat[start:pos])
        if pos!=len(cat):raise ValueError('Unexpected catalog data')
    before=len(rows)
    for b in books:
        title,author=string(b['title']),string(b['author'])
        key=(title.lower(),author.lower())
        if key in seen or b['uid'] in ids:continue
        ids.add(b['uid']);seen.add(key)
        g=string(b['genre'][:60])
        if g not in genres:genres.append(g)
        if len(genres)>64:raise ValueError('Maximum of 64 genres reached')
        rows.append(struct.pack('<H',genres.index(g))+title+author+struct.pack('<6I8s',b['size'],len(texts),len(b['data']),
                    len(covers) if b['cover'] else 0xffffffff,len(b['cover']),int(lib.PALETTE[b['uid'][0]%10],16),b['uid']))
        texts.extend(b['data']);covers.extend(b['cover'])
    if len(rows)==before:return 0
    rows.sort(key=lambda row:struct.unpack_from('<H',row)[0])
    (new/'texts.bin').write_bytes(texts);(new/'covers.bin').write_bytes(covers)
    (new/'catalog.bin').write_bytes(struct.pack('<4sIII',b'GFLB',1,len(genres),len(rows))+b''.join(genres+rows))
    return len(rows)-before

def sync(serial,books,report):
    if not serial or detect()[0]!=serial:raise RuntimeError('Reconnect the same headset')
    def adb(*args):return run(adb_path(),'-s',serial,*args,timeout=600)
    def shell(*args):return adb('shell',*args)
    def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
    report('Backing up your library…')
    shell('am','force-stop',PKG)
    dest=BASE+'/library/'
    shell('mkdir','-p',dest)
    names=shell('ls','-1',dest).splitlines()
    if any(f in names for f in FILES) and not all(f in names for f in ('texts.bin','catalog.bin')):
        raise RuntimeError('Incomplete library on device. Restore a backup before adding books.')
    backups=DATA/'Backups';backups.mkdir(parents=True,exist_ok=True)
    import datetime
    old=Path(tempfile.mkdtemp(prefix=datetime.datetime.now().strftime('%Y-%m-%d_%H%M%S-'),dir=backups))
    for f in FILES+('progress.bin',):
        if f in names:
            adb('pull',dest+f,old/f)
            if digest(old/f)!=shell('sha256sum',dest+f).split()[0]:raise RuntimeError('Backup verification failed')
    with tempfile.TemporaryDirectory() as d:
        new=Path(d)
        added=merge(old,new,books)
        if not added:return 'Already on Quest. No changes made.'
        report('Verifying transfer…')
        for f in FILES:
            adb('push',new/f,dest+f+'.rrnew')
            if digest(new/f)!=shell('sha256sum',dest+f+'.rrnew').split()[0]:raise RuntimeError('Transfer verification failed')
        # Keep a rollback copy on the device until the catalog is committed.
        for f in FILES:
            if f in names:shell('cp',dest+f,dest+f+'.rrbak')
        commands=' && '.join('mv '+f+'.rrnew '+f for f in FILES)
        rollback='; '.join('mv '+f+'.rrbak '+f if f in names else 'rm -f '+f for f in FILES)
        shell('cd '+dest+' || exit 1; '+commands+' || { '+rollback+'; exit 1; }; rm -f '+' '.join(f+'.rrbak' for f in FILES))
    return f'Added {added} to your library. Reopen Reading Room VR.'
