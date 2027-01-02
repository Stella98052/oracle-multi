#!/usr/bin/env python3
"""八字核對：日柱對日本國立天文台、節氣對香港天文台、四柱另寫一套重算。用法：python3 tools/check_bazi.py <網頁輸出的 json>"""
import csv, datetime as D, glob, json, os, re, sys, zoneinfo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_db as B
RAW = os.path.join(B.ROOT, 'data/raw/bazi/')
J = json.load(open(sys.argv[1]))
S, Z = '甲乙丙丁戊己庚辛壬癸', '子丑寅卯辰巳午未申酉戌亥'
bad = 0
def ok(name, n, err, extra=''):
    global bad
    print('PASS' if n and not err else 'FAIL', name, f'{n} 筆，不符 {len(err)}', extra, err[:3] if err else '')
    bad += bool(err) or not n
# 1 日柱
day = {d: S[a] + Z[b] for d, (a, b) in J['day']}
off = {}
for f in sorted(glob.glob(RAW + 'nao_day_*.csv')):
    rows = list(csv.reader(open(f, encoding='cp932')))
    off.update({r[0].replace('/', '-'): r[5][:2] for r in rows[1:] if len(r) > 5})
ok('日柱 vs 日本國立天文台', len(off), [(d, g, day[d]) for d, g in off.items() if day[d] != g])
# 2 節氣時刻與日期
H = D.timedelta(hours=8); T0 = D.datetime(1970, 1, 1)
mine = [(T0 + D.timedelta(milliseconds=t) + H, l) for l, t in J['term']]
dif = []
for y in (2026, 2027):
    x = re.findall(r'<M>(\d+)</M><D>(\d+)</D><hm>(\d+):(\d+)', open(RAW + f'hko_24st_{y}.xml').read())
    for m, d, h, n in x:
        t = D.datetime(y, int(m), int(d), int(h), int(n)); dif.append(min(abs((a - t).total_seconds()) / 60 for a, _ in mine))
ok('節氣時刻 vs 香港天文台（容許 3 分鐘）', len(dif), [v for v in dif if v > 3], f'最大差 {max(dif):.1f} 分鐘')
N = '小寒 大寒 立春 雨水 驚蟄 春分 清明 穀雨 立夏 小滿 芒種 夏至 小暑 大暑 立秋 處暑 白露 秋分 寒露 霜降 立冬 小雪 大雪 冬至'.split()
have = {(a.date(), N[(l // 15 - 19) % 24]) for a, l in mine}; near = {(a.date(), N[(l // 15 - 19) % 24]): a for a, l in mine}
e, n, edge = [], 0, 0
for f in sorted(glob.glob(RAW + 'hko_T*c.txt')):
    for l in open(f, encoding='utf-8-sig'):
        m = re.match(r'(\d+)年(\d+)月(\d+)日', l); k = [t for t in N if m and t in l]
        if k:
            n += 1; d = D.date(*map(int, m.groups()))
            if (d, k[0]) not in have: e.append((str(d), k[0], [str(a) for (dd, kk), a in near.items() if kk == k[0] and abs((dd - d).days) < 2]))
ok('節氣日期 vs 香港天文台對照表', n, e)
# 3 四柱：直接用 JPL 原始檔、另一套寫法
sun = {t: v[0] for t, v in B.read_all('Sun', True, 'jpl_natal').items()}
def lon(t):
    a = D.datetime(t.year, t.month, t.day); z = a + D.timedelta(1)
    return (sun[a] + ((sun[z] - sun[a]) % 360) * ((t - a) / D.timedelta(1))) % 360
five = {c: '木火土金水'[i // 2] for i, c in enumerate(S)}; five.update(zip(Z, '水土木木土火火土金金土水'))
e, skip = [], 0
for d, h, tz, P, cnt, utc, und, notes, solar in J['o']:
    u = T0 + D.timedelta(milliseconds=utc); zi = zoneinfo.ZoneInfo(tz); y = int(d[:4])
    std = min(D.datetime(y, k, 1, tzinfo=zi).utcoffset() for k in (1, 7)); loc = u + std; L = lon(u)
    g = y + 0
    # 立春前屬前一年；以黃經由冬至 270 度後到 315 度之間、且月份在 1–2 月判斷
    g = u.year - 1 if u.month <= 2 and 270 <= L < 315 else u.year
    ys = S[(g - 1984) % 10]; yb = Z[(g - 1984) % 12]
    mb = '寅卯辰巳午未申酉戌亥子丑'[int(((L - 315) % 360) // 30)]
    first = {'甲': '丙', '己': '丙', '乙': '戊', '庚': '戊', '丙': '庚', '辛': '庚', '丁': '壬', '壬': '壬', '戊': '甲', '癸': '甲'}[ys]   # 五虎遁
    ms = S[(S.index(first) + '寅卯辰巳午未申酉戌亥子丑'.index(mb)) % 10]
    dd = (loc + D.timedelta(hours=1)).date(); k = (dd - D.date(2000, 1, 1)).days + [i for i in range(60) if S[i % 10] + Z[i % 12] == off['2000-01-01']][0]
    ds, db = S[k % 10], Z[k % 12]; hb = Z[((loc.hour + 1) % 24) // 2]
    zi0 = {'甲': '甲', '己': '甲', '乙': '丙', '庚': '丙', '丙': '戊', '辛': '戊', '丁': '庚', '壬': '庚', '戊': '壬', '癸': '壬'}[ds]   # 五鼠遁
    hs = S[(S.index(zi0) + Z.index(hb)) % 10]
    want = [ys + yb, ms + mb, ds + db, hs + hb]; got = [S[a] + Z[b] for a, b in P]
    if want != got or [sum(five[c] == x for c in ''.join(want)) for x in '木火土金水'] != cnt or und: e.append((d, h, tz, want, got, cnt))
ok('四柱與五行重算', len(J['o']), e)
# 4 十神：10 × 10 對照表（橫：日主；直：天干）
G = '比肩 劫財 食神 傷官 偏財 正財 七殺 正官 偏印 正印'.split()
yang = '比肩 劫財 食神 傷官 偏財 正財 七殺 正官 偏印 正印'.split(); yin = '劫財 比肩 傷官 食神 正財 偏財 正官 七殺 正印 偏印'.split()
ok('十神對照', 100, [(S[d], S[s]) for d in range(10) for s in range(10) if G[J['gods'][d][s]] != (yang if d % 2 == 0 else yin)[(s - d // 2 * 2) % 10]])
# 5 擴充（第二個參數）：合沖刑害用公式重算、流月對香港天文台、逐題對照用資料庫星等重算
if len(sys.argv) > 2:
    import sqlite3
    X = json.load(open(sys.argv[2])); rk = [k[0] for k in X['rk']]; Y = X['Y']
    def rel(p, q):
        (s1, b1), (s2, b2) = p, q; o = set(); d = (b1 - b2) % 12; u = {b1, b2}
        if (b1 + b2) % 12 == 1: o.add('he')
        if d in (4, 8): o.add('san')
        if d == 6: o.add('chong')
        if (b1 + b2) % 12 == 7: o.add('hai')
        if (b1 != b2 and (u <= {2, 5, 8} or u <= {1, 7, 10} or u == {0, 3})) or (b1 == b2 and b1 in (4, 6, 9, 11)): o.add('xing')
        if abs(s1 - s2) == 5: o.add('ganhe')
        if abs(s1 - s2) == 6 and max(s1, s2) >= 6 and min(s1, s2) < 4: o.add('ganchong')
        return o
    ok('合沖刑害重算', sum(len(o[0]) for o in X['o']), [(p, r) for o in X['o'] for p, r in zip(o[0], o[2]) if {rk[i] for i in r} != rel(p, Y)])
    terms = [(int(m), int(d), int(h), int(n)) for m, d, h, n in re.findall(r'<M>(\d+)</M><D>(\d+)</D><hm>(\d+):(\d+)', open(RAW + 'hko_24st_2027.xml').read())]
    jie = [D.datetime(2027, *v) for v in terms][::2]   # 每月第一個是「節」
    M = [(T0 + D.timedelta(milliseconds=m['a']) + H, m['p']) for m in X['M']]
    ok('流月起日 vs 香港天文台 12 個節（容許 3 分鐘）', len(jie), [(str(a), str(b)) for (a, _), b in zip(M[1:], jie) if abs((a - b).total_seconds()) > 180] + ([] if len(M) == 13 else [len(M)]))
    first = S.index('庚')   # 丙年：寅月起庚，子月庚、丑月辛；丁年寅月起壬
    ok('流月干支（五虎遁連續）', 13, [(i, p) for i, (_, p) in enumerate(M) if p != [(first + i) % 10, i % 12]])
    # 合看：八字點到的主題、各宮高低、最順與最慢的月份，全部用資料庫的每週星等重算
    c = sqlite3.connect(f'file:{B.ROOT}/data/oracle.db?mode=ro', uri=True); mon, raw, late = {}, {}, {}
    for wk, sg, r, n in c.execute('SELECT week, sign, raw, stars FROM week_score'):
        th = D.date.fromisocalendar(int(wk[:4]), int(wk[5:]), 4); m = 0 if th.year < 2027 else 11 if th.year > 2027 else th.month - 1
        mon.setdefault((sg, m), []).append(n); raw.setdefault((sg, m), []).append(3 + r)
        if th >= D.date(2027, 2, 4): late.setdefault(sg, []).append(3 + r)
    mean = lambda v: sum(v) / len(v)
    mon, raw, late = ({k: mean(v) for k, v in x.items()} for x in (mon, raw, late)); base = mean(list(late.values()))
    topic = [([1, 11], '比肩 劫財'), ([2, 8], '偏財 正財'), ([3, 5], '食神 傷官'), ([6, 10], '七殺 正官'), ([9], '偏印 正印'), ([7], None), ([4], ''), ([12], '')]
    e = []
    for P, ris, _, got, und in X['o']:
        d = P[2][0]; tg = lambda s: (yang if d % 2 == 0 else yin)[(s - d // 2 * 2) % 10]; gs = {tg(Y[0]), tg(S.index('己'))}
        for (hs, names_), g in zip(topic, got):
            sg = [(ris + h - 1) % 12 for h in hs]; lv = [(late[x] - base >= .25) - (late[x] - base <= -.25) for x in sg]
            why = {k for k in rel(P[2], Y) if not k.startswith('gan')} if names_ is None else {n for n in gs if n in names_.split()}
            gw = {rk[i] if names_ is None else G[i] for i in g[3]}; ms = range(1, 12); f = lambda m: mean([mon[x, m] for x in sg])
            v = {m: round(f(m), 9) for m in ms}; hi = [m for m in ms if v[m] == max(v.values())]; lo = [m for m in ms if v[m] == min(v.values())]
            if g[0] != lv or g[1] != hi or g[2] != lo or why != gw or g[4] != (f(hi[0]) - f(lo[0]) < .5): e.append((P[2], ris, hs, g, lv, hi, lo, why))
        if und: e.append('undefined')
    ok('八字 × 星盤合看重算（主題、高低、月份）', len(X['o']) * 8, e)
t = T0 + D.timedelta(milliseconds=J['Y']['t']) + H
print('2027 立春（台北）', t.strftime('%m/%d %H:%M'), S[J['Y']['p'][0]] + Z[J['Y']['p'][1]])
sys.exit(bool(bad))
