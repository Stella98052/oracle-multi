#!/usr/bin/env python3
"""天象核對：月相對美國海軍天文台、內插對 JPL 04:00 UTC 月亮、每日事件與星等完整性。用法：python3 tools/check_sky.py"""
import collections, datetime as D, json, os, sqlite3, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_db as B
P = lambda *a: os.path.join(B.ROOT, *a)
db = sqlite3.connect(P('data/oracle.db')); q = lambda s: db.execute(s).fetchall()
fail = []
def ok(name, cond, info):
    print('PASS' if cond else 'FAIL', name, info)
    if not cond: fail.append(name)
N = ['New Moon', 'First Quarter', 'Full Moon', 'Last Quarter']
mine = [(D.datetime.strptime(a, '%Y-%m-%dT%H:%MZ'), v) for a, v in q("select utc,value from sky_event where kind='phase'")]
dif = []
for p in json.load(open(P('data/raw/usno/moon_phases_2027.json')))['phasedata']:
    if p['year'] == 2027:
        t = D.datetime(2027, p['month'], p['day'], *map(int, p['time'].split(':')))
        dif.append(min(abs((a - t).total_seconds() / 60) for a, v in mine if N[v] == p['phase']))
ok('月相 vs 美國海軍天文台', dif and max(dif) <= 3, f'{len(dif)} 次，最大差 {max(dif):.0f} 分鐘')
m = {t: x for t, x in B.read_all('Moon').items()}
e = [abs(B.wrap(B.lon_at(m, t) - x)) for t, x in B.read_jpl('Moon_0400UT') if t.date() < B.WEEK_TO + D.timedelta(7)]
ok('月亮內插 vs JPL 原值', max(e) < 0.02, f'{len(e)} 天，最大差 {max(e):.4f} 度')
W = json.load(open(P('data/weeks.json')))
sky = [x for w in W.values() for x in w['sky']]
ok('每日天象天數', len(sky) == 7 * len(W), f'{len(sky)} 天；沒有主要天象的有 {sum(x is None for x in sky)} 天；{dict(collections.Counter(x[0] for x in sky if x))}')
st = collections.Counter(s[0] for w in W.values() for s in w['score'])
ok('星等', all(len(w['score']) == 12 for w in W.values()) and set(st) <= {1, 2, 3, 4, 5}, dict(sorted(st.items())))
bad = q('select count(*) from week_score s where abs(raw-(select coalesce(sum(points),0) from week_score_part p where p.week=s.week and p.sign=s.sign))>0.002')[0][0]
ok('星等可由分項加總重算', bad == 0, f'不符 {bad}')
# 官方二分二至 vs 太陽換座
sun = {b: D.datetime.strptime(a, '%Y-%m-%dT%H:%MZ') for a, b in q("select utc,to_sign from ingress where body='Sun' and utc like '2027%'")}
off = [D.datetime.strptime(a, '%Y-%m-%dT%H:%MZ') for a, in q("select utc from official_check where name in ('Equinox','Solstice') order by utc")]
gap = [abs((sun[s] - t).total_seconds()) / 60 for s, t in zip((0, 3, 6, 9), off)]
ok('太陽換座 vs 官方二分二至', len(gap) == 4 and max(gap) < 10, f'4 次，最大差 {max(gap):.0f} 分鐘')
# 另寫一套算法重算星等：直接用台北中午位置，不經過 build_db 的評分函式
import csv
rule = {(r['planet'], r['aspect']): float(r['points']) for r in csv.DictReader(open(P('data/seed/score_rule.csv'), encoding='utf-8-sig'))}
pos = {(b, u): x for b, u, x in q("select body,utc,lon from position where utc like '%T00:00Z'")}
def at(b, d):
    a, z = pos[b, f'{d}T00:00Z'], pos[b, f'{d + D.timedelta(1)}T00:00Z']
    mv = (z - a + 540) % 360 - 180
    return (a + mv / 6) % 360, mv < 0
bad = 0
for w in W.values():
    m = D.date.fromisoformat(w['monday'])
    for sign in range(12):
        t = 0
        for i in range(7):
            for b in B.BODIES:
                x, retro = at(b, m + D.timedelta(i))
                k = (sign - int(x // 30)) % 12
                asp = str({0: 0, 2: 60, 10: 60, 3: 90, 9: 90, 4: 120, 8: 120, 6: 180}.get(k, -1))
                if b == 'Mercury' and k == 0 and retro: asp = '0R'
                t += rule.get((b, asp), 0) / 7
        if abs(t - w['score'][sign][1]) > 0.15: bad += 1; print('  差異', w['monday'], sign, round(t, 2), w['score'][sign])
ok('星等另法重算', bad == 0, f'{12 * len(W)} 格，不符 {bad}')
# 完整性：每張表都有定義、來源都有版本與取得日、中英文筆數相同
cols = {t for t, in q("select name from sqlite_master where type='table'")} - {'data_dictionary'}
ok('每張表都有欄位定義', cols <= {t for t, in q('select tbl from data_dictionary')}, sorted(cols - {t for t, in q('select tbl from data_dictionary')}))
ok('來源欄位完整', not q("select 1 from source where coalesce(org,'')='' or coalesce(url,'')='' or coalesce(version,'')='' or coalesce(retrieved,'')=''"), f"{q('select count(*) from source')[0][0]} 個來源")
zh = {(t[:-3], p) for t, p in q("select tbl,path from text_item where tbl like '%ZH'")}; en = {(t[:-3], p) for t, p in q("select tbl,path from text_item where tbl like '%EN'")}
ok('中英文逐項對應', zh == en, f'{len(zh)} 對')
# 本命解讀：組合要齊（天文上不會出現的相位除外）、每筆有標籤、屬性符合循環規則
it = q('select combo_key,lang,content_type,summary,tags from interpretation')
kz, ke = ({(k, t) for k, l, t, _, _ in it if l == g} for g in ('zh', 'en'))
BC = [c for c, in q("select code from celestial_body where body_id<=10 order by body_id")]; SC = [c for c, in q('select code from zodiac_sign order by sign_id')]
need = {(f'{b}_{s}', 'natal_sign') for b in BC + ['ASC'] for s in SC} | {(f'{b}_H{h}', t) for b in BC for h in range(1, 13) for t in ('natal_house', 'transit_house')}
LON = {b: dict(q(f"select utc,lon from natal_position where body='{b.capitalize()}'")) for b in BC}
for i, a in enumerate(BC):
    for b in BC[i + 1:]:
        g = [abs((LON[a][u] - LON[b][u] + 180) % 360 - 180) for u in LON[a].keys() & LON[b].keys()]
        for k, A in (('CONJUNCTION', [0]), ('HARMONIOUS', [60, 120]), ('CHALLENGING', [90, 180])):
            if any(abs(x - y) <= 6 for x in g for y in A): need.add((f'{a}_{b}_{k}', 'natal_aspect'))
extra = {k for k in kz - need}
ok('解讀組合齊全', not need - kz and kz == ke, f'應有 {len(need)}，中文 {len(kz)}、英文 {len(ke)}；多備的（1920–2027 未出現）：{sorted(k for k, _ in extra)}')
tg = {c for c, in q('select code from tag')}
ok('解讀文字與標籤', all(s and t and set(t.split('|')) <= tg for *_, s, t in it), f'{len(it)} 筆')
ok('星座宮位屬性', all((e, m) == (['fire', 'earth', 'air', 'water'][i % 4], ['cardinal', 'fixed', 'mutable'][i % 3]) for i, e, m in q('select sign_id,element,modality from zodiac_sign')) and q('select count(*) from aspect')[0][0] == 9, '12 星座、12 宮、9 種相位')
print('缺口：沒有中文名的城市', q("select count(*) from city where name_zh=''")[0][0], '個（GeoNames 沒有漢字別名；其中台灣：', [r[0] for r in q("select name from city where name_zh='' and country='TW'")], '）')
print('順逆行轉換', q("select date_taipei,body,case value when 0 then '逆行' else '順行' end from sky_event where kind='station'"))
sys.exit(bool(fail))
