#!/usr/bin/env python3
"""Alp kar istasyonlarını tek küçük JSON'a toplar. Yalnız standart kütüphane.
Kullanım: topla.py CIKTI.json [ESKI.json]
Bir kaynak düşerse o kaynağın önceki kayıtları kendi ölçüm saatleriyle kalır (en çok 72 saat).
Kayıt: [kaynak, ad, enlem, boylam, kot m, kar cm, ölçüm zamanı UTC saniye]"""
import csv, gzip, io, json, math, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

NOW = time.time(); MAXAGE = 72 * 3600; ROMA = ZoneInfo('Europe/Rome')
UA = {'User-Agent': 'kar-istasyon-toplayici/1.0'}
SRC = {
 'vda': ('Centro Funzionale Valle d\'Aosta', 'CC BY 4.0', 'https://presidi2.regione.vda.it/str_dataview'),
 'pie': ('Arpa Piemonte', 'CC BY 4.0', 'https://www.arpa.piemonte.it'),
 'slf': ('WSL Institute for Snow and Avalanche Research SLF', 'CC BY 4.0', 'https://www.slf.ch'),
 'mf': ('Météo-France', 'Licence Ouverte 2.0', 'https://www.data.gouv.fr/datasets/archive-reseau-nivo-meteorologique'),
}

def get(u, data=None, hdr=None, tries=2):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, data=data, headers={**UA, **(hdr or {})}), timeout=60) as r:
                return r.read()
        except Exception:
            if k == tries - 1: raise
            time.sleep(5)

def ts(s, tz=timezone.utc):
    d = datetime.fromisoformat(s.replace('Z', '+00:00'))
    return (d if d.tzinfo else d.replace(tzinfo=tz)).timestamp()

def slf():
    st = {s['code']: s for s in json.loads(get('https://measurement-api.slf.ch/public/api/imis/stations'))}
    last = {}
    for m in json.loads(get('https://measurement-api.slf.ch/public/api/imis/measurements')):
        c = m['station_code']
        if m.get('HS') is not None and c in st and (c not in last or m['measure_date'] > last[c]['measure_date']): last[c] = m
    return [['slf', st[c]['label'], st[c]['lat'], st[c]['lon'], st[c]['elevation'], m['HS'], ts(m['measure_date'])] for c, m in last.items()]

def pie():
    B = 'https://utility.arpa.piemonte.it/api_realtime/'
    j = json.loads(get(B + 'pie_anag')); an = {s['station_code']: s for s in (j if isinstance(j, list) else j['data'])}
    d0 = (datetime.now(ROMA) - timedelta(hours=4)).strftime('%Y-%m-%dT%H:%M:%S'); last = {}; p = 1
    while p <= 40:
        q = json.loads(get(B + 'data_pie?' + urllib.parse.urlencode({'date_from': d0, 'page': p, 'page_size': 1000})))
        for m in q['data']:
            c = m['station_code']
            if m.get('snow_height') is not None and c in an and 'N' in (an[c].get('station_type') or '') and (c not in last or m['date'] > last[c]['date']): last[c] = m
        if p >= q['total_pages']: break
        p += 1
    return [['pie', an[c]['name'].title(), an[c]['lat'], an[c]['lng'], an[c]['quote'], m['snow_height'], ts(m['date'], ROMA)] for c, m in last.items()]

def pdf_text(b):
    import subprocess, tempfile
    with tempfile.NamedTemporaryFile(suffix='.pdf') as f:
        f.write(b); f.flush()
        return subprocess.run(['pdftotext', '-layout', f.name, '-'], capture_output=True, text=True, check=True).stdout

AY = {a: i + 1 for i, a in enumerate('gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre'.split())}

def vda_parse(txt):
    """Saatlik PDF tablosu: H(cm) sütunu başlığın yerinden bulunur, çünkü boş hücreler hiç yazılmaz."""
    out = {}
    m = re.search(r'(\d{1,2}) (\w+) (\d{4}) - (\d{2}):(\d{2})', txt)
    if not m: raise ValueError('PDF tarihi okunamadı')
    ref = datetime(int(m[3]), AY[m[2].lower()], int(m[1]), int(m[4]), int(m[5]), tzinfo=ROMA)
    for pg in txt.split('\f'):
        q = re.search(r'^\s*Quota:\s*(\d+)', pg, re.M); c = re.search(r'latitudine\s+([\d.]+?);?\s+longitudine\s+([\d.]+?)\.?\s*$', pg, re.M)
        L = pg.split('\n'); h = next((i for i, x in enumerate(L) if 'Giorno-Ora' in x and 'H(cm)' in x), None)
        if not q or not c or h is None: continue
        qi = next(i for i, x in enumerate(L) if re.match(r'\s*Quota:', x)); name = next(x.strip() for x in reversed(L[:qi]) if x.strip())
        cols = [(k.group(), k.end()) for k in re.finditer(r'\S+(?: ?C\))?', L[h])][1:]
        for x in L[h + 1:]:
            r = re.match(r'\s*(\d{1,2}) - (\d{2}):(\d{2})', x)
            if not r: continue
            for v in re.finditer(r'(?<!\S)-?\d+(?:\.\d+)?(?!\S)', x[r.end():]):
                if min(cols, key=lambda k: abs(k[1] - v.end() - r.end()))[0] != 'H(cm)': continue
                d = ref
                while d.day != int(r[1]):
                    d -= timedelta(days=1)
                    if (ref - d).days > 3: break
                else:
                    t = d.replace(hour=int(r[2]), minute=int(r[3])).timestamp()
                    if name not in out or t > out[name][6]: out[name] = ['vda', name, c[1], c[2], q[1], v.group(), t]
    return list(out.values())

def vda():
    out = {}
    for z in 'ABCD':
        for r in vda_parse(pdf_text(get(f'https://cf.regione.vda.it/allegati/bollettini/dettaglio/nivometri_Zona_{z}.pdf'))): out[r[1]] = r
    return list(out.values())

def mf():
    y = datetime.now(timezone.utc).year; last = {}
    for yy in ([y - 1, y] if datetime.now(timezone.utc).timetuple().tm_yday <= 3 else [y]):
        try: t = gzip.decompress(get(f'https://meteofrance.s3.sbg.io.cloud.ovh.net/data/OBS/NIVOSE/nivo_{yy}.csv.gz')).decode('utf-8', 'replace')
        except Exception:
            if yy == y and len(last): break
            raise
        for r in csv.DictReader(io.StringIO(t), delimiter=';'):
            if r.get('ht_neige') and (r['name'] not in last or r['validity_time'] > last[r['name']]['validity_time']): last[r['name']] = r
    return [['mf', r['name'].title(), float(r['lat']), float(r['lon']), float(r['Altitude']), float(r['ht_neige']) * 100, ts(r['validity_time'])] for r in last.values()]

def clean(rows):
    out = []
    for s, n, la, lo, z, h, t in rows:
        try: la, lo, z, h, t = float(la), float(lo), float(z), float(h), float(t)
        except (TypeError, ValueError): continue
        if not all(map(math.isfinite, (la, lo, z, h, t))): continue
        if not (43 <= la <= 49.5 and 3 <= lo <= 17 and 0 < z < 4900): continue
        if -2 <= h < 0: h = 0            # algılayıcı sıfır kayması
        if not 0 <= h <= 900 or t > NOW + 3600 or NOW - t > MAXAGE: continue
        out.append([s, ' '.join(str(n).split())[:48], round(la, 4), round(lo, 4), round(z), round(h), int(t)])
    return out

def main():
    try: old = json.load(open(sys.argv[2], encoding='utf-8'))
    except Exception: old = {}
    rows, info = [], {}
    for k, f in (('vda', vda), ('pie', pie), ('slf', slf), ('mf', mf)):
        a, l, w = SRC[k]; err = None
        try:
            r = clean(f())
            if not r: err = 'kayıt yok'
        except Exception as e: r = []; err = f'{type(e).__name__}: {e}'[:120]
        if err: r = clean(x for x in old.get('st', []) if x and x[0] == k)
        info[k] = {'ad': a, 'lisans': l, 'web': w, 'ok': err is None, 'n': len(r)}
        print(k, len(r), err or 'tamam', file=sys.stderr); rows += r
    if not rows: sys.exit('hiç kayıt yok, dosya yazılmadı')
    json.dump({'v': 1, 'at': int(NOW), 'src': info, 'st': rows}, open(sys.argv[1], 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))

if __name__ == '__main__': main()
