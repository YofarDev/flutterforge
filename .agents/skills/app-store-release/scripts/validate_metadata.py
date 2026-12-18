"""Validate App Store listing metadata in asc canonical layout.

Usage: uv run python -I validate_metadata.py <app_repo> (--first-release | --update) [--version X.Y.Z] [--subscription]
           [--categories "Photo & Video,Graphics & Design"]
Reads <repo>/metadata/app-info/<loc>.json and metadata/version/<ver>/<loc>.json.
Checks limits, keyword rules (separators, dups, filler, overlap/plurals with
name+subtitle and with the category words given), other-platform mentions,
legal links, renewal terms (the 24-hour cancellation sentence), whatsNew.
Warns (non-blocking) on keyword fields over 100 UTF-8 bytes and on subtitle
words that repeat a name word. Category words (English App Store names) are
checked in the en-* locales only; other storefronts show localized category
names, which this script does not know.
Exit 1 on any violation.
"""
import argparse,json,glob,os,re,sys

parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument("app_repo")
release = parser.add_mutually_exclusive_group(required=True)
release.add_argument("--first-release", action="store_true")
release.add_argument("--update", action="store_true")
parser.add_argument("--version", help="Target metadata version (required when multiple versions exist)")
parser.add_argument("--categories", default="")
parser.add_argument("--subscription", action="store_true")
args = parser.parse_args()
CATS = args.categories
repo=os.path.abspath(args.app_repo); app=os.path.basename(repo)
vers=sorted(glob.glob(repo+'/metadata/version/*/'))
if args.version is not None:
    vers = [v for v in vers if os.path.basename(os.path.normpath(v)) == args.version]
    if not vers:
        sys.exit(f"missing metadata/version/{args.version}/")
if len(vers) != 1:
    sys.exit(f"select one metadata/version/<ver>/ folder with --version, found {vers}")
print("VERSION", os.path.basename(os.path.normpath(vers[0])))
locs=sorted(os.path.basename(f)[:-5] for f in glob.glob(repo+'/metadata/app-info/*.json'))
if not locs:
    sys.exit('no locales found in metadata/app-info/')
APPS={app:{'repo':repo,'version':os.path.basename(vers[0].rstrip('/')),'loc':locs,'kind':'sub' if args.subscription else 'iap','privacy':None}}
FILL={'app','apps','free','gratis','gratuit','kostenlos','gratuito','ücretsiz','бесплатно','免费','無料','무료','مجاني','ฟรี','miễn phí','mới','अप','ऐप','앱','アプリ','应用','приложение','uygulama','aplikasi'}
CJK=re.compile(r'[぀-ヿ㐀-鿿가-힯฀-๿]')
def toks(s): return [t for t in re.split(r'[\s:：,，、&・\-–—.!?|/()]+',s.lower()) if t]
CAT=set(toks(CATS.replace(',',' ')))-{'and','et','und','y','e'}
# "24" followed by an hours word: the renewal sentence, not "24 languages".
RENEW=re.compile(r'24\s*-?\s*(h\b|hours?|hrs?\b|heures?|stunden|horas?|ore\b|uur|timer|timmar|tuntia|tunnin|godzin|'
                 r'saat|час|годин|ساع|घंटे|jam\b|giờ|ชั่วโมง|時間|小时|小時|시간|óra|ώρ|שעות|hodin|ur\b)',re.I)
tot=0;bad=0
def v(msg):
    global bad; bad+=1; print('VIOLATION',msg)
for app,c in APPS.items():
    m=c['repo']+'/metadata'; vd=f"{m}/version/{c['version']}"
    ai=sorted(glob.glob(m+'/app-info/*.json')); vs=sorted(glob.glob(vd+'/*.json'))
    exp=set(c['loc'])
    if {os.path.basename(f)[:-5] for f in ai}!=exp or {os.path.basename(f)[:-5] for f in vs}!=exp: v(f'{app} locale set mismatch')
    for loc in c['loc']:
        try:
            a=json.load(open(f'{m}/app-info/{loc}.json')); b=json.load(open(f'{vd}/{loc}.json'))
        except Exception as e: v(f'{app} {loc} json {e}'); continue
        tot+=1; t=f'{app}/{loc}'
        invalid = [key for obj, keys in (
            (a, ('name', 'subtitle', 'privacyPolicyUrl')),
            (b, ('keywords', 'promotionalText', 'description', 'supportUrl')))
            for key in keys if not isinstance(obj, dict) or not isinstance(obj.get(key), str)]
        if invalid:
            v(f'{t} missing or invalid fields: {", ".join(invalid)}')
            continue
        lim=[(a['name'],30,'name'),(a['subtitle'],30,'subtitle'),(b['keywords'],100,'keywords'),(b['promotionalText'],170,'promo'),(b['description'],4000,'description')]
        if args.first_release and 'whatsNew' in b:
            v(f'{t} whatsNew forbidden on first release')
        if args.update:
            if isinstance(b.get('whatsNew'), str):
                lim.append((b['whatsNew'], 4000, 'whatsNew'))
            else:
                v(f'{t} whatsNew required for updates')
        for s,l,n in lim:
            if len(s)>l: v(f'{t} {n} {len(s)}>{l}')
            if not s.strip(): v(f'{t} {n} empty')
        for u in ('privacyPolicyUrl',):
            if not a[u].startswith('https://'): v(f'{t} {u}')
        if not b['supportUrl'].startswith('https://'): v(f'{t} supportUrl')
        kw=b['keywords']
        if len(kw.encode('utf-8'))>100: print(f'WARN {t} keywords {len(kw.encode("utf-8"))} UTF-8 bytes >100 (bytes-vs-chars limit UNVERIFIED; ASC enforces on push)')
        if ', ' in kw or ' ,' in kw or kw.startswith(',') or kw.endswith(',') or ',,' in kw: v(f'{t} keyword separators')
        ks=kw.split(',')
        if len(set(k.lower() for k in ks))!=len(ks): v(f'{t} dup keyword')
        nt=set(toks(a['name']+' '+a['subtitle'])); ntext=(a['name']+a['subtitle']).lower()
        rep_=sorted(w for w in set(toks(a['subtitle']))&set(toks(a['name'])) if len(w)>2 or CJK.search(w))
        if rep_: print(f'WARN {t} subtitle repeats name word(s) {",".join(rep_)}')
        for k in ks:
            if len(k.strip()) <= 2: v(f'{t} keyword "{k}" must exceed two characters')
            kl=k.lower()
            if kl in FILL: v(f'{t} filler {k}')
            for w in toks(kl):
                if w in nt: v(f'{t} keyword "{k}" overlaps name/subtitle')
                if loc.startswith('en') and (w in CAT or any(w==c+'s' or c==w+'s' for c in CAT)): v(f'{t} keyword "{k}" repeats category word')
            if CJK.search(kl) and len(kl)>=2 and kl in ntext: v(f'{t} CJK keyword "{k}" inside name/subtitle')
            if not CJK.search(kl):
                for k2 in ks:
                    if k2!=k and (k2.lower()==kl+'s' or k2.lower()==kl+'es'): v(f'{t} plural pair {k}/{k2}')
                for w in nt:
                    if w!=kl and (w==kl+'s' or kl==w+'s' or kl==w+'es' or w==kl+'es'): v(f'{t} keyword "{k}" plural of name/sub word "{w}"')
        for bw in ['android','google play','play store','play games']:
            for s,n in [(b['description'],'desc'),(b['promotionalText'],'promo'),(a['name'],'name'),(a['subtitle'],'sub'),(kw,'kw')]:
                if bw in s.lower(): v(f'{t} {n} mentions {bw}')
        if 'stdeula' not in b['description'] or a['privacyPolicyUrl'] not in b['description']: v(f'{t} missing legal links')
        if c['kind']=='sub' and not RENEW.search(b['description']): v(f'{t} no renewal terms (24-hour cancellation sentence)')
        print(f"{t:28} name{len(a['name']):3} sub{len(a['subtitle']):3} kw{len(kw):4} promo{len(b['promotionalText']):4} desc{len(b['description']):5}")
print(f'\nSUMMARY: {tot} locales checked, {bad} violations')
sys.exit(1 if bad else 0)
