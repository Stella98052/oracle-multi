#!/usr/bin/env python3
"""重建占星資料庫與網頁 JSON。
主題：oracle-multi 的資料來源  結構：原始檔 → data/oracle.db → data/*.json  目標：每筆資料一個座標、可回查來源
用法：python3 tools/build_db.py          （只用 data/raw 與 data/seed，不連網）
換年份：先補抓 data/raw/jpl（Horizons，quantity 31，UTC 每日），再改 WEEK_FROM / WEEK_TO。
"""
import csv, datetime as D, io, json, os, re, sqlite3, zipfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW, OUT = os.path.join(ROOT, 'data/raw'), os.path.join(ROOT, 'data')
WEEK_FROM, WEEK_TO = D.date(2026, 12, 28), D.date(2027, 12, 27)      # 週一；2027/1/1 落在 12/28 那一週
BODIES = ['Sun', 'Venus', 'Mercury', 'Mars', 'Jupiter', 'Saturn', 'Uranus', 'Neptune', 'Pluto']  # 順序＝網頁 planetIndex
JPL = 'https://ssd.jpl.nasa.gov/api/horizons.api'
GEO = 'https://download.geonames.org/export/dump/cities15000.zip'
MIN_POP = 300000                                                     # 台灣城市全收，其他國家收 30 萬人以上


def read_jpl(name):
    rows = []
    for line in open(os.path.join(RAW, 'jpl', name + '.txt'), encoding='utf-8'):
        if re.match(r' \d{4}-[A-Z][a-z]{2}-\d\d ', line):
            p = [x.strip() for x in line.split(',')]
            lon = float(p[3])
            if not 0 <= lon < 360:
                raise ValueError(f'{name} 黃經超出範圍：{line}')
            when = D.datetime.strptime(p[0], '%Y-%b-%d %H:%M')
            if when.date() >= WEEK_FROM:
                rows.append((when, lon))
    if not rows:
        raise ValueError(f'{name} 沒有資料')
    return rows


ASPECTS = [0, 60, 90, 120, 180]
TPE = D.timedelta(hours=8)


def read_all(name, lat=False, folder='jpl'):
    """整份 JPL 檔（含 WEEK_FROM 之前），供內插用；lat=True 時回傳 (黃經, 黃緯)。"""
    out = {}
    for line in open(os.path.join(RAW, folder, name + '.txt'), encoding='utf-8'):
        if re.match(r' \d{4}-[A-Z][a-z]{2}-\d\d ', line):
            p = [x.strip() for x in line.split(',')]
            out[D.datetime.strptime(p[0], '%Y-%b-%d %H:%M')] = (float(p[3]), float(p[4])) if lat else float(p[3])
    return out


def is_big5(s):
    try:
        s.encode('big5')
        return True
    except UnicodeEncodeError:
        return False


def seed(name):
    return list(csv.DictReader(open(os.path.join(OUT, 'seed', name + '.csv'), encoding='utf-8-sig')))


def chart_tables(db, text):
    """星體、星座、宮位、相位、標籤、設定、文案入庫；回傳 chart.json，並把行星 × 宮位（經過）文字補回 text。"""
    put = lambda t, rows: db.executemany(f"INSERT INTO {t} VALUES({','.join('?' * len(rows[0]))})", rows)
    signs, aspects, setting, items = seed('zodiac_sign'), seed('aspect'), seed('setting'), seed('interpretation')
    bodies = seed('celestial_body')
    put('celestial_body', [tuple(r.values()) for r in bodies])
    put('zodiac_sign', [(*r.values(), text['SIGNS_ZH'][i], text['SIGNS_EN'][i]) for i, r in enumerate(signs)])
    put('house', [(*r.values(), *(f"{text['AREAS_' + g][i]}｜{text['YR_SHORT_' + g][i]}" for g in ('ZH', 'EN'))) for i, r in enumerate(seed('house'))])
    put('aspect', [tuple(v if v != '' else None for v in r.values()) for r in aspects])
    put('tag', [tuple(r.values()) for r in seed('tag')])
    put('setting', [tuple(r.values()) for r in setting])
    put('interpretation', [tuple(r.values()) for r in items])
    web = {b['code']: int(b['web_index']) for b in bodies}
    say = lambda r: r['summary'] + (('；' if r['lang'] == 'zh' else '; ') + r['advice'] if r['advice'] else '')
    for g in ('ZH', 'EN'):
        text['HOUSE_FX_' + g] = [[None] * 12 for _ in range(10)]
    chart = {'orb': float(next(r['value'] for r in setting if r['key'] == 'natal_orb')), 'torb': float(next(r['value'] for r in setting if r['key'] == 'transit_orb')), 'code': [c for c, _ in sorted(web.items(), key=lambda x: x[1])],
             'sign': [[['fire', 'earth', 'air', 'water'].index(r['element']), web[r['ruler_traditional']], web[r['ruler_modern']]] for r in signs],
             'signCode': [r['code'] for r in signs],
             'rule': [[BODIES.index(r['planet']), r['aspect'], float(r['points'])] for r in seed('score_rule')], 'zh': {}, 'en': {}}
    for r in items:
        if r['content_type'] == 'transit_house':
            b, h = r['combo_key'].split('_H')
            text['HOUSE_FX_' + r['lang'].upper()][web[b]][int(h) - 1] = say(r)
        else:
            chart[r['lang']][r['combo_key']] = say(r)
    if any(x is None for g in ('ZH', 'EN') for row in text['HOUSE_FX_' + g] for x in row):
        raise ValueError('行星 × 宮位（經過）文字有缺')
    return chart


def wrap(x):
    return (x + 180) % 360 - 180


def lon_at(series, t):
    """每日 00:00 UTC 的黃經，四點 Lagrange 內插到任意時刻。"""
    d0 = D.datetime.combine(t.date(), D.time())
    if d0 + D.timedelta(2) not in series:                          # 資料尾端：四個點往前移一天
        d0 -= D.timedelta(1)
    u = (t - d0) / D.timedelta(1)
    base = series[d0]
    y = [wrap(series[d0 + D.timedelta(k)] - base) for k in (-1, 0, 1, 2)]
    c = (-u * (u - 1) * (u - 2) / 6, (u + 1) * (u - 1) * (u - 2) / 2, -(u + 1) * u * (u - 2) / 2, (u + 1) * u * (u - 1) / 6)
    return (base + sum(a * b for a, b in zip(c, y))) % 360


def sky_events(series, t0, t1, moves_only=False):
    """t0～t1（UTC）之間：月相、月亮相位、行星順逆行轉換、換座。回傳 (utc, kind, planetIndex, value)。"""
    ev, H = [], D.timedelta(hours=1)
    n = int((t1 - t0) / H)
    grid = {b: [lon_at(series[b], t0 + H * i) for i in range(n + 1)] for b in series}
    for i, b in enumerate(BODIES):
        for k in range(n):
            e0, e1 = grid['Moon'][k] - grid[b][k], grid['Moon'][k + 1] - grid[b][k + 1]
            for ang in () if moves_only else range(0, 360, 30):
                sep = min(ang, 360 - ang)
                if sep not in ASPECTS:
                    continue
                a, z = wrap(e0 - ang), wrap(e1 - ang)
                if a <= 0 < z and z - a < 5:
                    t = t0 + H * (k - a / (z - a))
                    if b == 'Sun' and ang % 90 == 0:
                        ev.append((t, 'phase', 0, ang // 90))
                    else:
                        ev.append((t, 'aspect', i, sep))
            a, z = grid[b][k], grid[b][k + 1]
            if int(a // 30) != int(z // 30):
                ev.append((t0 + H * k + H / 2, 'ingress', i, int(z // 30)))
        for j, c in () if moves_only else enumerate(BODIES[i + 1:], i + 1):                   # 行星互相位（目前只存資料庫）
            for k in range(n):
                e0, e1 = grid[b][k] - grid[c][k], grid[b][k + 1] - grid[c][k + 1]
                for ang in (0, 60, 90, 120, 180, 240, 270, 300):
                    a, z = wrap(e0 - ang), wrap(e1 - ang)
                    if (a <= 0 < z or z <= 0 < a) and abs(z - a) < 5:
                        ev.append((t0 + H * (k + a / (a - z)), 'mutual', i, min(ang, 360 - ang), j))
        if b == 'Sun':
            continue
        days = sorted(series[b])
        for p, q, r in zip(days, days[1:], days[2:]):
            v0, v1 = wrap(series[b][q] - series[b][p]), wrap(series[b][r] - series[b][q])
            if v0 * v1 < 0:
                t = p + D.timedelta(0.5 + v0 / (v0 - v1))
                if t0 <= t < t1:
                    ev.append((t, 'station', i, 0 if v1 < 0 else 1))   # 0 開始逆行、1 恢復順行
    return sorted(ev)


def periods(series):
    """逆行期間與停留星座期間：(kind, planetIndex, sign, 起, 迄)；超出星曆範圍的一端為 None。"""
    first, last = D.datetime(2025, 12, 30), D.datetime(2028, 1, 1)
    ev, out = sky_events(series, first, last, True), []
    for i, b in enumerate(BODIES):
        st = [(t, v) for t, k, p, v, *_ in ev if p == i and k == 'station']
        if st and st[0][1] == 1:
            st.insert(0, (None, 0))
        for n, (t, v) in enumerate(st):
            if v == 0:
                out.append(('retro', i, int(lon_at(series[b], t or first) // 30), t, st[n + 1][0] if n + 1 < len(st) else None))
        ing = [(None, int(lon_at(series[b], first) // 30))] + [(t, v) for t, k, p, v, *_ in ev if p == i and k == 'ingress']
        for n, (t, v) in enumerate(ing):
            out.append(('sign', i, v, t, ing[n + 1][0] if n + 1 < len(ing) else None))
    lo, hi = (D.datetime.combine(x, D.time()) - TPE for x in (WEEK_FROM, WEEK_TO + D.timedelta(7)))
    return [p for p in out if (p[3] is None or p[3] < hi) and (p[4] is None or p[4] > lo)]


def eclipses(phases, series):
    """官方清單的日期，配上本案朔望時刻與星座。"""
    out = []
    sol = json.load(open(os.path.join(RAW, 'eclipse/solar_usno_2027.json')))['eclipses_in_year']
    lst = [('solar', r['event'].split(' Solar')[0], D.date(r['year'], r['month'], r['day']), 'USNO') for r in sol]
    txt = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', open(os.path.join(RAW, 'eclipse/lunar_gsfc_2021-2030.html'), encoding='latin1').read()))
    lst += [('lunar', m[2], D.datetime.strptime(m[1], '%Y %b %d').date(), 'GSFC') for m in re.finditer(r'(2027 \w{3} \d\d) [\d:]{8} (\w+)', txt)]
    for kind, typ, d, src in lst:
        t = [e[0] for e in phases if e[3] == (0 if kind == 'solar' else 2) and abs(e[0] - D.datetime.combine(d, D.time(12))) < D.timedelta(hours=20)]
        if len(t) != 1:
            raise ValueError(f'{kind} {d} 找不到對應的朔望')
        out.append((kind, typ, t[0], int(lon_at(series['Sun' if kind == 'solar' else 'Moon'], t[0]) // 30), src, d))
    return sorted(out, key=lambda e: e[2])


def pick(evs, noon):
    """一天選一件：月相 > 順逆行轉換 > 換座 > 最接近台北中午的月亮相位。"""
    for kind in ('phase', 'station', 'ingress', 'aspect'):
        c = [e for e in evs if e[1] == kind]
        if c:
            return min(c, key=lambda e: abs(e[0] - noon))
    return None


def main():
    path = os.path.join(OUT, 'oracle.db')
    tmp = path + '.new'
    if os.path.exists(tmp):
        os.replace(tmp, tmp + '.old')
    db = sqlite3.connect(tmp)
    db.executescript('''
    CREATE TABLE source(source_id TEXT PRIMARY KEY, org TEXT, url TEXT, version TEXT, retrieved TEXT, raw_path TEXT, note TEXT);
    CREATE TABLE data_dictionary(tbl TEXT, col TEXT, definition TEXT, unit TEXT, source_id TEXT, formula TEXT, PRIMARY KEY(tbl, col));
    CREATE TABLE official_check(utc TEXT, name TEXT, source_id TEXT, PRIMARY KEY(utc, name));
    CREATE TABLE position(body TEXT, utc TEXT, lon REAL, lat REAL, source_id TEXT, PRIMARY KEY(body, utc));
    CREATE TABLE ingress(body TEXT, utc TEXT, from_sign INT, to_sign INT, PRIMARY KEY(body, utc));
    CREATE TABLE week_sign(week TEXT, monday TEXT, body TEXT, sign INT, PRIMARY KEY(week, body));
    CREATE TABLE moon_day(date TEXT PRIMARY KEY, sign INT);
    CREATE TABLE sky_event(utc TEXT, date_taipei TEXT, kind TEXT, body TEXT, body2 TEXT, value INT, picked INT, PRIMARY KEY(utc, kind, body, body2, value));
    CREATE TABLE score_rule(planet TEXT, aspect TEXT, points REAL, note TEXT, PRIMARY KEY(planet, aspect));
    CREATE TABLE week_score(week TEXT, sign INT, raw REAL, stars INT, PRIMARY KEY(week, sign));
    CREATE TABLE week_score_part(week TEXT, sign INT, planet TEXT, aspect TEXT, days INT, points REAL, PRIMARY KEY(week, sign, planet, aspect));
    CREATE TABLE natal_position(body TEXT, utc TEXT, lon REAL, lat REAL, source_id TEXT, PRIMARY KEY(body, utc)) WITHOUT ROWID;
    CREATE TABLE sky_period(kind TEXT, body TEXT, sign INT, start_utc TEXT, end_utc TEXT);
    CREATE TABLE eclipse(kind TEXT, type TEXT, official_date TEXT, utc TEXT, sign INT, source_id TEXT, PRIMARY KEY(kind, official_date));
    CREATE TABLE schema_change(version INT PRIMARY KEY, date TEXT, change TEXT);
    CREATE TABLE city(city_id INT PRIMARY KEY, name TEXT, name_zh TEXT, country TEXT, lat REAL, lon REAL, tzid TEXT, population INT);
    CREATE TABLE celestial_body(body_id INT PRIMARY KEY, code TEXT UNIQUE, name_zh TEXT, name_en TEXT, category TEXT, web_index INT);
    CREATE TABLE zodiac_sign(sign_id INT PRIMARY KEY, code TEXT UNIQUE, element TEXT, modality TEXT, polarity TEXT, ruler_traditional TEXT, ruler_modern TEXT, name_zh TEXT, name_en TEXT);
    CREATE TABLE house(house INT PRIMARY KEY, natural_sign TEXT, house_class TEXT, keywords_zh TEXT, keywords_en TEXT);
    CREATE TABLE aspect(angle INT PRIMARY KEY, code TEXT UNIQUE, name_zh TEXT, name_en TEXT, level TEXT, nature TEXT, orb REAL, shown INT);
    CREATE TABLE tag(code TEXT PRIMARY KEY, name_zh TEXT, name_en TEXT, kind TEXT);
    CREATE TABLE setting(key TEXT PRIMARY KEY, value TEXT, note TEXT);
    CREATE TABLE interpretation(combo_key TEXT, lang TEXT, content_type TEXT, summary TEXT, advice TEXT, tags TEXT, source_id TEXT, version INT, PRIMARY KEY(combo_key, lang, content_type));
    CREATE TABLE heavenly_stem(stem_id INT PRIMARY KEY, name_zh TEXT, name_en TEXT, element_id INT, yang INT);
    CREATE TABLE earthly_branch(branch_id INT PRIMARY KEY, name_zh TEXT, name_en TEXT, element_id INT, hidden_stems TEXT, animal_zh TEXT, animal_en TEXT);
    CREATE TABLE bazi_relation(kind TEXT, name_zh TEXT, name_en TEXT, direction INT, a INT, b INT, source_id TEXT, PRIMARY KEY(kind, a, b));
    CREATE TABLE ten_god(god_id INT PRIMARY KEY, name_zh TEXT, direction INT, reason TEXT, source_id TEXT);
    CREATE TABLE cross_topic(topic_id INT PRIMARY KEY, name_zh TEXT, name_en TEXT, houses TEXT, bazi TEXT, reason TEXT, source_id TEXT);
    CREATE TABLE text_item(tbl TEXT, path TEXT, value TEXT, PRIMARY KEY(tbl, path));
    ''')
    head = open(os.path.join(RAW, 'jpl/Sun.txt'), encoding='utf-8').read(3000)
    api, eph = re.search(r'API VERSION: (\S+)', head)[1], re.search(r'source: (\w+)', head)[1]
    got = D.datetime.strptime(re.search(r'API_USER \w+ (\w+ +\d+ [\d:]+ \d{4})', head)[1], '%b %d %H:%M:%S %Y').date().isoformat()
    with zipfile.ZipFile(os.path.join(RAW, 'geonames/cities15000.zip')) as z:
        geo_day = D.date(*z.getinfo('cities15000.txt').date_time[:3]).isoformat()
    phases, seasons = (json.load(open(os.path.join(RAW, 'usno', f + '_2027.json'))) for f in ('moon_phases', 'seasons'))
    db.executemany('INSERT INTO source VALUES(?,?,?,?,?,?,?)', [
        ('JPL', 'NASA JPL Horizons', JPL, f'API {api}；星曆 {eph}', got, 'data/raw/jpl/', '地心視黃經黃緯，當日黃道（quantity 31）；UTC'),
        ('GEONAMES', 'GeoNames', GEO, 'cities15000 每日匯出檔', geo_day, 'data/raw/geonames/', 'CC BY 4.0；日期＝壓縮檔內的檔案日期'),
        ('USNO', '美國海軍天文台', 'https://aa.usno.navy.mil/data/api', 'API ' + phases['apiversion'], '2027-01-01', 'data/raw/usno/', '只用來核對，不進網頁'),
        ('GSFC', 'NASA GSFC 月食清單', 'https://eclipse.gsfc.nasa.gov/LEdecade/LEdecade2021.html', '2021–2030 清單', '2027-01-01', 'data/raw/eclipse/', '月食日期與類型'),
        ('RULE', 'oracle-multi 自訂規則', 'https://github.com/Stella98052/oracle-multi', '2027', '2027-01-01', 'data/seed/score_rule.csv', '不是官方資料'),
        ('TEXT', 'oracle-multi 解讀文字', 'https://github.com/Stella98052/oracle-multi', '2027', '2027-01-01', 'data/seed/text_item.csv', '原 index.html 文字，加上每日天象文字'),
        ('NTEXT', 'oracle-multi 解讀文字（行星 × 星座／宮位／相位）', 'https://github.com/Stella98052/oracle-multi', '1', '2027-01-02', 'data/seed/interpretation.csv', '本案自寫的占星解讀，不是官方資料'),
        ('HKO', '香港天文台', 'https://www.hko.gov.hk/tc/gts/astronomy/Solar_Term.htm', '2026–2028 節氣時刻；公曆與農曆對照表', '2027-01-02', 'data/raw/bazi/', '八字節氣，只用來核對'),
        ('NAOJ', '日本國立天文台 暦計算室', 'https://eco.mtk.nao.ac.jp/cgi-bin/koyomi/caldb.cgi', '日本の暦日データベース ver.1.2a', '2027-01-02', 'data/raw/bazi/', '日干支，只用來核對'),
        ('BZREF', '天干地支通行對照', 'https://eco.mtk.nao.ac.jp/koyomi/wiki/B4B3BBD9.html', '暦Wiki 2022-07-25', '2027-01-02', 'data/raw/bazi/nao_kanshi.html', '月干支表見暦Wiki；五行與藏干為命理通行版本，不是官方資料'),
        ('ZHW_BRANCH', '維基百科 地支', 'https://zh.wikipedia.org/wiki/地支', 'revid 94685149', '2027-01-02', 'data/raw/reference/zhwiki_地支.json', '六合、三合、沖、刑、害；CC BY-SA；命理通行說法'),
        ('ZHW_STEM', '維基百科 天干', 'https://zh.wikipedia.org/wiki/天干', 'revid 94918284', '2027-01-02', 'data/raw/reference/zhwiki_天干.json', '天干化合、相沖；CC BY-SA；命理通行說法'),
        ('GJTS625', '欽定古今圖書集成 藝術典 第625卷（維基文庫）', 'https://zh.wikisource.org/wiki/欽定古今圖書集成/博物彙編/藝術典/第625卷', 'revid 1942588', '2027-01-02', 'data/raw/reference/zhwikisource_圖書集成_藝術典_625_text.json', '官印財食為吉、煞傷梟敗為凶；古籍說法，不是科學結論'),
        ('REF', 'Wikipedia（占星慣例參考）', 'https://en.wikipedia.org/wiki/Astrological_sign', 'revid 1368239448、1392965519、1386430854、1361119177', '2027-01-02', 'data/raw/reference/', '星座、相位、宮位、守護星四頁；CC BY-SA；只用來核對屬性')])
    db.executemany('INSERT INTO data_dictionary VALUES(?,?,?,?,?,?)', [
        tuple(r.values()) for r in csv.DictReader(open(os.path.join(OUT, 'seed/data_dictionary.csv'), encoding='utf-8-sig'))])
    db.executemany('INSERT INTO official_check VALUES(?,?,?)', [
        ('%04d-%02d-%02dT%sZ' % (r['year'], r['month'], r['day'], r['time']), r.get('phase') or r['phenom'], 'USNO') for r in phases['phasedata'] + seasons['data']])
    pos = {b: read_jpl(b) for b in BODIES}
    pos['Moon'] = read_jpl('Moon_0400UT')
    for name in BODIES + ['Moon', 'Moon_0400UT']:                       # 原始檔全部收錄（2025-12-29 起），不只收網頁用到的
        db.executemany('INSERT INTO position VALUES(?,?,?,?,?)', [
            (name.split('_')[0], t.strftime('%Y-%m-%dT%H:%MZ'), x, y, 'JPL') for t, (x, y) in read_all(name, True).items()])
    # 換座時刻：相鄰兩日線性內插（精度約數十分鐘，網頁只顯示日期）
    ing = {b: [] for b in BODIES}
    for b in BODIES:
        for (t0, a), (t1, z) in zip(pos[b], pos[b][1:]):
            s0, s1 = int(a // 30), int(z // 30)
            if s0 == s1:
                continue
            step = (z - a + 180) % 360 - 180
            edge = (30 * s1 if step > 0 else 30 * s0)
            f = ((edge - a + 180) % 360 - 180) / step
            if not 0 <= f <= 1:
                raise ValueError(f'{b} {t0} 換座內插異常')
            ing[b].append((t0 + (t1 - t0) * f, s0, s1))
        db.executemany('INSERT INTO ingress VALUES(?,?,?,?)', [(b, t.strftime('%Y-%m-%dT%H:%MZ'), x, y) for t, x, y in ing[b]])
    moon = {t.date(): int(x // 30) for t, x in pos['Moon']}
    db.executemany('INSERT INTO moon_day VALUES(?,?)', [(d.isoformat(), s) for d, s in moon.items()])
    # 天象與評分（規則：data/seed/score_rule.csv）
    series = {b: {t: x for t, x in read_all(b).items() if t.hour == 0} for b in BODIES + ['Moon']}
    t0 = D.datetime.combine(WEEK_FROM, D.time()) - TPE
    evs = sky_events(series, t0, D.datetime.combine(WEEK_TO + D.timedelta(7), D.time()) - TPE)
    by_day, picked = {}, {}
    for e in evs:
        by_day.setdefault((e[0] + TPE).date(), []).append(e)
    for i in range((WEEK_TO - WEEK_FROM).days + 7):
        d = WEEK_FROM + D.timedelta(i)
        picked[d] = pick(by_day.get(d, []), D.datetime.combine(d, D.time(4)))
    db.executemany('INSERT INTO sky_event VALUES(?,?,?,?,?,?,?)', [
        (e[0].strftime('%Y-%m-%dT%H:%MZ'), (e[0] + TPE).date().isoformat(), e[1], 'Moon' if e[1] in ('phase', 'aspect') else BODIES[e[2]],
         'Sun' if e[1] == 'phase' else BODIES[e[2]] if e[1] == 'aspect' else BODIES[e[4]] if e[1] == 'mutual' else '', e[3],
         int(picked[(e[0] + TPE).date()] is e)) for e in evs])
    P2 = periods(series)
    db.executemany('INSERT INTO sky_period VALUES(?,?,?,?,?)', [(k, BODIES[i], s, *(t and t.strftime('%Y-%m-%dT%H:%MZ') for t in (a, z))) for k, i, s, a, z in P2])
    ecl = eclipses([e for e in evs if e[1] == 'phase'], series)
    db.executemany('INSERT INTO eclipse VALUES(?,?,?,?,?,?)', [(k, ty, d.isoformat(), t.strftime('%Y-%m-%dT%H:%MZ'), s, src) for k, ty, t, s, src, d in ecl])
    tpe = lambda t: t and (t + TPE).date().isoformat()
    year = {'periods': [[k, i, s, tpe(a), tpe(z)] for k, i, s, a, z in P2], 'eclipses': [[k, ty, tpe(t), s] for k, ty, t, s, _, _ in ecl]}
    # 木星～冥王星彼此的準確相位（今年頁的整合用）：[行星, 行星, 角度, 台北日期]
    year['mutual'] = [[e[2], e[4], e[3], tpe(e[0])] for e in evs if e[1] == 'mutual' and e[2] >= 4]
    # 月相角（台北中午，月亮減太陽，度）：畫月相圖用
    phase_deg = {}
    for i in range((WEEK_TO - WEEK_FROM).days + 7):
        t = D.datetime.combine(WEEK_FROM + D.timedelta(i), D.time(4))
        phase_deg[WEEK_FROM + D.timedelta(i)] = round((lon_at(series['Moon'], t) - lon_at(series['Sun'], t)) % 360)
    # 本命星曆：每十年一檔，黃經 × 1000 取整數，前後各多留 3 格供內插
    log = list(csv.DictReader(open(os.path.join(OUT, 'seed/changelog.csv'), encoding='utf-8-sig')))
    db.executemany('INSERT INTO schema_change VALUES(?,?,?)', [(int(r['version']), r['date'], r['change']) for r in log])
    db.execute(f"PRAGMA user_version={int(log[-1]['version'])}")
    os.makedirs(os.path.join(OUT, 'natal'), exist_ok=True)
    natal = {b: read_all(b, True, 'jpl_natal') for b in BODIES + ['Moon', 'Chiron']}
    for b, rows in natal.items():
        db.executemany('INSERT INTO natal_position VALUES(?,?,?,?,?)', [(b, t.strftime('%Y-%m-%dT%H:%MZ'), x, y, 'JPL') for t, (x, y) in rows.items()])
    for y in range(1920, 2030, 10):
        dec = {}
        for b, rows in natal.items():
            ts = sorted(rows)
            step = (ts[1] - ts[0]).days
            if any((q - p).days != step for p, q in zip(ts, ts[1:])):
                raise ValueError(f'{b} 本命星曆日期不連續')
            use = [t for t in ts if D.datetime(y, 1, 1) - D.timedelta(3 * step) <= t <= D.datetime(y + 10, 1, 1) + D.timedelta(3 * step)]
            dec[b] = [(use[0] - D.datetime(1970, 1, 1)).days, step, [round(rows[t][0] * 1000) % 360000 for t in use]]
        with open(os.path.join(OUT, f'natal/{y}.json'), 'w') as f:
            json.dump(dec, f, separators=(',', ':'))
    rules = {(r['planet'], r['aspect']): float(r['points']) for r in csv.DictReader(open(os.path.join(OUT, 'seed/score_rule.csv'), encoding='utf-8-sig'))}
    db.executemany('INSERT INTO score_rule VALUES(?,?,?,?)', [(r['planet'], r['aspect'], float(r['points']), r['note']) for r in csv.DictReader(open(os.path.join(OUT, 'seed/score_rule.csv'), encoding='utf-8-sig'))])

    def week_score(key, m):
        res = []
        for sign in range(12):
            part = {}
            for i in range(7):
                noon = D.datetime.combine(m + D.timedelta(i), D.time(4))
                for b in BODIES:
                    x = lon_at(series[b], noon)
                    gap = abs(int(x // 30) - sign)
                    asp = str(min(gap, 12 - gap) * 30)
                    if (b, asp + 'R') in rules and wrap(lon_at(series[b], noon + D.timedelta(hours=12)) - lon_at(series[b], noon - D.timedelta(hours=12))) < 0:
                        asp += 'R'
                    if (b, asp) in rules:
                        part[(b, asp)] = part.get((b, asp), 0) + 1
            raw = sum(rules[k] * n / 7 for k, n in part.items())
            star = max(1, min(5, int(3 + raw + 0.5)))                 # 3 顆為基準，四捨五入，限 1～5
            db.execute('INSERT INTO week_score VALUES(?,?,?,?)', (key, sign, round(raw, 4), star))
            db.executemany('INSERT INTO week_score_part VALUES(?,?,?,?,?,?)', [(key, sign, b, a, n, round(rules[b, a] * n / 7, 4)) for (b, a), n in part.items()])
            res.append([star, round(raw, 2), [[BODIES.index(b), a, round(rules[b, a] * n / 7, 2)] for (b, a), n in part.items()]])
        return res
    weeks, day = {}, {b: {t.date(): x for t, x in pos[b]} for b in BODIES}
    m = WEEK_FROM
    while m <= WEEK_TO:
        y, w, _ = m.isocalendar()
        key, start = f'{y}-{w:02d}', D.datetime.combine(m, D.time())
        planets = []
        for i, b in enumerate(BODIES):
            s = int(day[b][m] // 30)
            db.execute('INSERT INTO week_sign VALUES(?,?,?,?)', (key, m.isoformat(), b, s))
            p = {'planetIndex': i, 'planetEn': b, 'signIndex': s}
            ch = [{'utc': t.strftime('%Y-%m-%dT%H:%MZ'), 'signIndex': z} for t, _, z in ing[b] if start < t < start + D.timedelta(7)]
            if ch:
                p['ingress'] = ch
            planets.append(p)
        weeks[key] = {'monday': m.isoformat(), 'planets': planets, 'moon': [moon[m + D.timedelta(i)] for i in range(7)],
                      'sky': [list(e[1:]) if e else None for e in (picked[m + D.timedelta(i)] for i in range(7))], 'score': week_score(key, m), 'ph': [phase_deg[m + D.timedelta(i)] for i in range(7)]}
        m += D.timedelta(7)
    # 城市
    cities = []
    with zipfile.ZipFile(os.path.join(RAW, 'geonames/cities15000.zip')) as z:
        for r in csv.reader(io.TextIOWrapper(z.open('cities15000.txt'), 'utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE):
            if r[8] == 'TW' or int(r[14]) >= MIN_POP:
                zh = sorted((n for n in r[3].split(',') if re.fullmatch(r'[\u4e00-\u9fff]{2,7}', n)), key=lambda n: not is_big5(n))  # 正體寫法排前面當顯示名
                cities.append((int(r[0]), r[2] or r[1], '/'.join(dict.fromkeys(zh)), r[8], round(float(r[4]), 4), round(float(r[5]), 4), r[17], int(r[14])))
    cities.sort(key=lambda c: -c[7])
    db.executemany('INSERT INTO city VALUES(?,?,?,?,?,?,?,?)', cities)
    text = {}
    for r in csv.DictReader(open(os.path.join(OUT, 'seed/text_item.csv'), encoding='utf-8-sig')):
        db.execute('INSERT INTO text_item VALUES(?,?,?)', (r['table'], r['path'], r['value']))
        node, idx = text.setdefault(r['table'], []), [int(x) for x in r['path'].split('.')]
        for i in idx[:-1]:
            while len(node) <= i:
                node.append([])
            node = node[i]
        if len(node) != idx[-1]:
            raise ValueError(f"文字表順序不連續：{r['table']} {r['path']}")
        node.append(r['value'])
    chart = chart_tables(db, text)
    # 八字對照表：天干 [中, 英, 五行, 陽]；地支 [中, 英, 五行, 藏干編號, 生肖中, 生肖英]
    sb = [list(csv.reader(open(os.path.join(OUT, 'seed', f + '.csv'), encoding='utf-8-sig')))[1:] for f in ('heavenly_stem', 'earthly_branch')]
    db.executemany('INSERT INTO heavenly_stem VALUES(?,?,?,?,?)', sb[0])
    db.executemany('INSERT INTO earthly_branch VALUES(?,?,?,?,?,?,?)', sb[1])
    names = ''.join(r[1] for r in sb[0])
    chart['bz'] = {'st': [[r[1], r[2], int(r[3]), int(r[4])] for r in sb[0]], 'br': [[r[1], r[2], int(r[3]), [names.index(c) for c in r[4]], r[5], r[6]] for r in sb[1]]}
    # 八字擴充：合沖刑害、十神方向、與星盤的主題對照
    bx = [list(csv.reader(open(os.path.join(OUT, 'seed', f + '.csv'), encoding='utf-8-sig')))[1:] for f in ('bazi_relation', 'ten_god', 'cross_topic')]
    for t, rows in zip(('bazi_relation', 'ten_god', 'cross_topic'), bx):
        db.executemany(f"INSERT INTO {t} VALUES({','.join('?' * len(rows[0]))})", rows)
    if db.execute("SELECT COUNT(*) FROM (SELECT source_id FROM bazi_relation UNION SELECT source_id FROM ten_god UNION SELECT source_id FROM cross_topic) WHERE source_id NOT IN (SELECT source_id FROM source)").fetchone()[0]:
        raise ValueError('八字表有未登記的來源')
    kinds = list(dict.fromkeys(r[0] for r in bx[0]))
    chart['bz'].update(rk=[next([k, r[1], r[2], int(r[3])] for r in bx[0] if r[0] == k) for k in kinds], rel=[[kinds.index(r[0]), int(r[4]), int(r[5])] for r in bx[0]],
                       tp=[[r[1], r[2], [int(x) for x in r[3].split()], [int(x) for x in r[4][4:].split()] if r[4].startswith('god:') else r[4]] for r in bx[2]],
                       band=float(db.execute("SELECT value FROM setting WHERE key='cross_band'").fetchone()[0]),
                       ver=int(db.execute("SELECT value FROM setting WHERE key='rule_version'").fetchone()[0]))
    db.commit()
    if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
        raise RuntimeError('資料庫檢查不通過')
    counts = {t: db.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in
              ('source', 'data_dictionary', 'official_check', 'position', 'ingress', 'week_sign', 'moon_day', 'sky_event', 'week_score', 'natal_position', 'sky_period', 'eclipse', 'city', 'text_item', 'interpretation')}
    db.close()
    os.replace(tmp, path)
    for name, obj in (('weeks', weeks), ('cities', [c[1:7] for c in cities]), ('text', text), ('year', year), ('chart', chart)):
        with open(os.path.join(OUT, name + '.json'), 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
    print(counts, '週', len(weeks), min(weeks), max(weeks))


if __name__ == '__main__':
    main()
