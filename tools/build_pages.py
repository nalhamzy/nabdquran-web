"""Builds the Arabic pages of the Noor Al-Quran site (GitHub Pages, repo root).

    python -X utf8 tools/build_pages.py

Reads the app's own knowledge base (the same topics, verse/hadith links and texts the app's
"Search the Quran & Sunnah" uses) and the app's Quran pages file, both in the studio monorepo.
Writes: topics/ (one page per topic + hub), search/ (+ data/search.json), khatma/ (3 pages),
sitemap.xml, robots.txt. Texts are copied exactly as stored; nothing is rewritten.
"""
import html
import json
import re
import shutil
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = Path(r'C:\Users\PC\Documents\GitHub\IdealIntelligenceMobileApps\apps\nabdquran')
DB = APP / 'tool' / 'kg' / 'build' / 'noor_kg.sqlite'
PAGES_JSON = APP / 'assets' / 'quran' / 'quran_pages.json'
ICON = APP / 'assets' / 'images' / 'app_icon.png'
sys.path.insert(0, str(APP / 'tool' / 'kg'))
from kgtext import fold  # noqa: E402  the app's own folding, so the web search matches the app

BASE = 'https://nalhamzy.github.io/nabdquran-web/'
PLAY = 'https://play.google.com/store/apps/details?id=com.idealai.nabdquran&referrer=utm_source%3Dnoor-site%26utm_medium%3Dweb%26utm_campaign%3D'
APPLE = 'https://apps.apple.com/app/id6797600362'
E = html.escape
MIN_TEXTS = 5
MAX_VERSES, MAX_HADITH = 40, 25

# Topics we do not publish as stand-alone pages: texts on war, penalties, apostasy, rulers,
# other faiths and sects read out of context too easily on a public page. They stay in the app.
EXCLUDE = {
    'الكفر', 'الجهاد', 'فضل الجهاد', 'آداب الجهاد', 'أقسام الجهاد', 'الشهادة في سبيل الله', 'الحروب والغزوات',
    'اليهود', 'النصارى', 'أهل الذمة', 'الردة', 'حد الردة', 'الولاء والبراء', 'الطاغوت', 'القتل', 'القصاص',
    'الخروج على الإمام', 'شروط الإمامة العظمى', 'السياسة الشرعية', 'طاعة ولي الأمر', 'حق الإمام على الرعية',
    'الرقيق', 'العتق', 'الاعتقاد في آل البيت', 'أقسام الحديث المردود', 'تفسير الآيات', 'حد الزنا', 'حد السرقة',
    'حد الخمر', 'حد القذف', 'الحدود', 'الجنايات', 'الديات', 'النساء', 'الفتنة بين المسلمين', 'دم المسلم',
    'الأعمال الصالحة عن الميت وإهداء الثواب له', 'التشبه', 'الغيرة', 'اللعان',
}

# Page names in the words people search (Keyword Planner 2026-12-08, apps/nabdquran/docs/aso/2026-12-08-topic-keywords.md).
SEARCHED_NAME = {
    'فضل العلم': 'العلم وفضله', 'رزق الله': 'الرزق', 'العفو': 'العفو والتسامح',
    'حجاب المرأة المسلمة': 'الحجاب', 'الصيام': 'الصيام ورمضان', 'بر الوالدين': 'بر الوالدين والأم',
}

NAV = [('topics/', 'الموضوعات'), ('search/', 'البحث'), ('khatma/jadwal-khatmat-ramadan/', 'جدول ختمة رمضان'),
       ('khatma/khatma-jamaiya/', 'ختمة جماعية'), ('khatma/dua-khatm-al-quran/', 'دعاء ختم القرآن')]


def n_ayat(n):
    return 'آية واحدة' if n == 1 else 'آيتان' if n == 2 else f'{n} آيات' if n <= 10 else f'{n} آية'


def n_hadith(n):
    return 'حديث واحد' if n == 1 else 'حديثان' if n == 2 else f'{n} أحاديث' if n <= 10 else f'{n} حديثًا'


def n_texts(n):
    return 'نص واحد' if n == 1 else 'نصان' if n == 2 else f'{n} نصوص' if n <= 10 else f'{n} نصًا'


def app_card(campaign, depth):
    return f'''<aside class="app" aria-label="تطبيق نور القرآن">
<img src="{depth}assets/noor-icon.png" alt="" width="56" height="56" loading="lazy">
<div><b>نور القرآن: ختمة جماعية</b><p>مصحف يعمل بلا إنترنت، وتلاوة، وبحث في القرآن والسنة بالموضوع، وختمة جماعية تدعو لها أهلك عبر واتساب. بلا إعلانات.</p>
<div class="row"><a class="btn" href="{E(PLAY + campaign)}">Google Play</a><a class="btn ghost" href="{APPLE}">App Store</a></div></div>
</aside>'''


def page(path, title, desc, body, campaign, ld=None, extra_head=''):
    """path like 'topics/sabr/' ('' never: the root index.html is the English landing page)."""
    depth = '../' * path.count('/')
    url = BASE + path
    nav = ''.join(f'<a href="{depth}{p}"{" aria-current=page" if path.startswith(p) else ""}>{t}</a>' for p, t in NAV)
    lds = ld if isinstance(ld, list) else [ld] if ld else []
    ldj = ''.join('<script type="application/ld+json">' + json.dumps(x, ensure_ascii=False).replace('<', '\\u003c') + '</script>' for x in lds)
    doc = f'''<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{E(desc)}">
<link rel="canonical" href="{url}">
<meta property="og:title" content="{E(title)}"><meta property="og:description" content="{E(desc)}">
<meta property="og:url" content="{url}"><meta property="og:image" content="{BASE}assets/noor-icon.png"><meta property="og:locale" content="ar_AR">
<meta name="theme-color" content="#14532d">
<link rel="icon" href="{depth}assets/noor-icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Amiri+Quran&family=Amiri:wght@400;700&family=IBM+Plex+Sans+Arabic:wght@400;600&display=swap">
<link rel="stylesheet" href="{depth}assets/site.css">
{extra_head}{ldj}
</head>
<body data-root="{depth}">
<header class="top"><a class="brand" href="{depth}topics/">نور القرآن</a><nav aria-label="الأقسام">{nav}</nav></header>
<main>
{body}
{app_card(campaign, depth)}
</main>
<footer>
<p>نص القرآن الكريم برواية حفص بالرسم العثماني كما في التطبيق (المصدر: Quran.com). التفسير الميسر من مجمع الملك فهد لطباعة المصحف الشريف، عن <a href="https://quranenc.com/">QuranEnc.com</a> دون تعديل. نصوص الحديث من صحيحي البخاري ومسلم كما هي، وأرقامها توافق <a href="https://sunnah.com/">sunnah.com</a>.</p>
<p>لا إعلانات ولا تسجيل ولا ملفات تتبّع. <a href="{depth}privacy.html">الخصوصية</a> · <a href="{depth}support.html">الدعم</a></p>
<p>© 2026 Ideal AI · <a href="{depth}">Noor Al-Quran</a></p>
</footer>
<script src="{depth}assets/site.js" defer></script>
</body>
</html>
'''
    out = ROOT / path / 'index.html'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(doc, encoding='utf-8', newline='\n')
    return url


def crumbs_ld(trail):
    return {'@context': 'https://schema.org', '@type': 'BreadcrumbList',
            'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'name': n, 'item': u} for i, (n, u) in enumerate(trail)]}


def hadith_order(h):
    m = re.match(r'h:(\w+):(\d+)(\w*)', h['id'])
    return ({'bukhari': 0, 'muslim': 1}.get(m.group(1), 2), int(m.group(2)), m.group(3)) if m else (9, 0, '')


def load():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    topics = {r['id']: dict(r) for r in c.execute("select id,label_ar,label_en,parent_id,aliases from entities where type='topic'")}
    links = defaultdict(set)    # topic -> texts
    text_topics = defaultdict(set)  # text -> topics
    for r in c.execute("""select e.src, e.dst from edges e join items i on i.id=e.src
                          where e.type='mentions' and e.review='accept' and (i.kind='verse' or (i.kind='hadith' and i.tier='A'))"""):
        links[r['dst']].add(r['src'])
        text_topics[r['src']].add(r['dst'])
    verses = {}
    for r in c.execute("select id,surah,ayah,text_ar,text_fold,meta from items where kind='verse'"):
        m = json.loads(r['meta'])
        verses[r['id']] = {'id': r['id'], 's': int(r['surah']), 'a': int(r['ayah']), 'text': r['text_ar'],
                           'fold': r['text_fold'], 'sname': m['surah_name_ar']}
    need = {t for ts in links.values() for t in ts if t.startswith('h:')}
    hadith = {}
    for r in c.execute(f"select id,ref,url,text_ar,collection from items where id in ({','.join('?' * len(need))})", list(need)):
        hadith[r['id']] = dict(r)
    tafsir = {}
    for r in c.execute("select surah,ayah_from,text_ar from items where source='muyassar'"):
        tafsir[f"q:{r['surah']}:{r['ayah_from']}"] = r['text_ar']
    return topics, links, text_topics, verses, hadith, tafsir


def build_topics(topics, links, text_topics, verses, hadith, tafsir):
    def ancestors(tid):
        out, seen = [], set()
        p = topics[tid]['parent_id']
        while p and p in topics and p not in seen:
            seen.add(p); out.append(p); p = topics[p]['parent_id']
        return out

    def excluded(tid):
        return any(topics[x]['label_ar'] in EXCLUDE for x in [tid] + ancestors(tid))

    published = {t for t, s in links.items() if t in topics and len(s) >= MIN_TEXTS and not excluded(t)}
    slug = {t: t.split(':', 1)[1] for t in topics}
    asma = {t for t in topics if 'c:asma-wa-sifat' in ancestors(t)}

    def name(t):
        lab = topics[t]['label_ar']
        if lab in SEARCHED_NAME:
            return SEARCHED_NAME[lab]
        if t in asma and lab.startswith('ال') and ' ' not in lab and lab != 'الله':
            return f'اسم الله {lab}'
        return lab

    children = defaultdict(list)
    for t, d in topics.items():
        if d['parent_id']:
            children[d['parent_id']].append(t)

    urls, index = [], []
    for t in sorted(published, key=lambda x: -len(links[x])):
        texts = links[t]
        vs = sorted((verses[x] for x in texts if x in verses), key=lambda v: (v['s'], v['a']))
        hs = sorted((hadith[x] for x in texts if x in hadith), key=hadith_order)
        nm = name(t)
        if vs and hs:
            h1, kind = f'آيات وأحاديث عن {nm}', 'آيات وأحاديث'
        elif vs:
            h1, kind = f'آيات عن {nm}', 'آيات'
        else:
            h1, kind = f'أحاديث عن {nm}', 'أحاديث'
        parts = ([n_ayat(len(vs))] if vs else []) + ([n_hadith(len(hs)) + ' من الصحيحين'] if hs else [])
        title = f'{h1} | نور القرآن'
        desc = (f'{" و".join(parts)} عن {nm}، ' + ('مع التفسير الميسر لكل آية، ' if vs else '') +
                'وموضوعات قريبة منه. نصوص كما هي، بلا إعلانات.')

        def chips(x):
            others = [o for o in text_topics[x] if o != t and o in published]
            others.sort(key=lambda o: -len(links[o]))
            if not others:
                return ''
            return '<ul class="chips" aria-label="موضوعات أخرى لهذا النص">' + ''.join(
                f'<li><a href="../{slug[o]}/">{E(name(o))}</a></li>' for o in others[:4]) + '</ul>'

        body = []
        anc = [a for a in reversed(ancestors(t)) if a in published]
        trail = [('الموضوعات', BASE + 'topics/')] + [(name(a), BASE + f'topics/{slug[a]}/') for a in anc] + [(nm, BASE + f'topics/{slug[t]}/')]
        body.append('<p class="crumbs"><a href="../">الموضوعات</a>' + ''.join(f' › <a href="../{slug[a]}/">{E(name(a))}</a>' for a in anc) + '</p>')
        body.append(f'<h1>{E(h1)}</h1>')
        body.append(f'<p class="lead">{E(" و".join(parts))} عن {E(nm)}، جمعناها من القرآن الكريم وصحيحي البخاري ومسلم.</p>')
        body.append('<p class="note">جمعنا هذه النصوص حسب الموضوع بمساعدة الحاسوب ثم راجعناها، فقد يفوتنا نص أو يأتي نص قريب من الموضوع لا عنه مباشرة. '
                    'هي نصوص للقراءة والتدبر، وليست فتوى.</p>')
        if vs:
            body.append(f'<h2>{"آيات" if len(vs) > 2 else "من القرآن الكريم"} عن {E(nm)}</h2><ol class="list">')
            for v in vs[:MAX_VERSES]:
                tf = tafsir.get(v['id'])
                body.append(f'''<li class="card"><p class="q">{E(v["text"])}</p>
<div class="ref"><b>{E(v["sname"])} {v["a"]}</b><a href="https://quran.com/{v["s"]}/{v["a"]}" rel="noopener">اقرأ في سياقها</a></div>
{f'<details><summary>التفسير الميسر</summary><p>{E(tf)}</p></details>' if tf else ''}{chips(v["id"])}</li>''')
            body.append('</ol>')
            if len(vs) > MAX_VERSES:
                body.append(f'<p class="more">وفي التطبيق {n_ayat(len(vs))} كلها عن هذا الموضوع.</p>')
        if hs:
            body.append(f'<h2>أحاديث صحيحة عن {E(nm)}</h2><ol class="list">')
            for h in hs[:MAX_HADITH]:
                body.append(f'''<li class="card"><p class="h">{E(h["text_ar"])}</p>
<div class="ref"><b>{E(h["ref"])}</b><a href="{E(h["url"])}" rel="noopener">المصدر</a></div>{chips(h["id"])}</li>''')
            body.append('</ol>')
            if len(hs) > MAX_HADITH:
                body.append(f'<p class="more">وفي التطبيق {n_hadith(len(hs))} كلها عن هذا الموضوع.</p>')
        # Related topics: parent, sub-topics, then topics that share the most texts with this one.
        rel = []
        par = topics[t]['parent_id']
        if par in published:
            rel.append((par, 'الموضوع الأعم'))
        for ch in sorted((x for x in children[t] if x in published), key=lambda x: -len(links[x])):
            rel.append((ch, 'موضوع فرعي'))
        shared = Counter(o for x in texts for o in text_topics[x] if o != t and o in published)
        for o, n in shared.most_common(30):
            if n >= 2 and all(o != r[0] for r in rel):
                rel.append((o, f'يشترك معه في {n_texts(n)}'))
        sib = [x for x in children.get(par, []) if x != t and x in published and all(x != r[0] for r in rel)] if par else []
        for x in sorted(sib, key=lambda x: -len(links[x])):
            rel.append((x, 'من الباب نفسه'))
        rel = rel[:12]
        if rel:
            body.append('<h2>موضوعات ذات صلة</h2><ul class="rel">' + ''.join(
                f'<li><a href="../{slug[o]}/"><b>{E(name(o))}</b><span>{n_texts(len(links[o]))}</span><small>{E(why)}</small></a></li>' for o, why in rel) + '</ul>')
        body.append(f'<p class="more">ابحث عن كلمة في القرآن أو عن موضوع آخر: <a href="../../search/?q={E(nm)}">البحث في القرآن والسنة</a></p>')
        ld = [crumbs_ld(trail), {'@context': 'https://schema.org', '@type': 'WebPage', 'name': h1, 'inLanguage': 'ar',
                                  'url': BASE + f'topics/{slug[t]}/', 'about': {'@type': 'Thing', 'name': nm},
                                  'isPartOf': {'@type': 'WebSite', 'name': 'نور القرآن', 'url': BASE}}]
        urls.append(page(f'topics/{slug[t]}/', title, desc, '\n'.join(body), 'topic-' + slug[t], ld))
        index.append((t, nm, len(vs), len(hs)))

    # Hub: grouped by the top topic of each tree.
    def top(t):
        a = ancestors(t)
        return a[-1] if a else t
    groups = defaultdict(list)
    for t, nm, nv, nh in index:
        groups[top(t)].append((t, nm, nv, nh))
    blocks = []
    for g, items in sorted(groups.items(), key=lambda kv: -sum(x[2] + x[3] for x in kv[1])):
        items.sort(key=lambda x: -(x[2] + x[3]))
        head = E(name(g)) if g not in published else f'<a href="{slug[g]}/">{E(name(g))}</a>'
        blocks.append(f'<section class="group"><h2>{head}</h2><ul class="chips">' + ''.join(
            f'<li><a href="{slug[t]}/">{E(nm)} <small>({nv + nh})</small></a></li>' for t, nm, nv, nh in items if t != g) + '</ul></section>')
    tries = ['الصبر', 'بر الوالدين', 'التوبة', 'الدعاء', 'الرزق', 'الجنة']
    body = f'''<h1>موضوعات القرآن والسنة</h1>
<p class="lead">{len(index)} موضوعًا، في كل موضوع آيات القرآن الكريم والأحاديث الصحيحة من البخاري ومسلم، مع التفسير الميسر وروابط إلى الموضوعات القريبة منه. هي الموضوعات نفسها التي يبحث فيها تطبيق نور القرآن.</p>
<form class="noprint" action="../search/" method="get" role="search"><input type="search" name="q" placeholder="ابحث عن موضوع أو كلمة في القرآن" aria-label="بحث"></form>
<p class="row noprint">{''.join(f'<a class="chip" href="../search/?q={E(x)}">{E(x)}</a>' for x in tries)}</p>
{''.join(blocks)}'''
    urls.insert(0, page('topics/', 'موضوعات القرآن الكريم والسنة: آيات وأحاديث صحيحة حسب الموضوع | نور القرآن',
                        f'{len(index)} موضوعًا من القرآن الكريم والسنة: آيات وأحاديث صحيحة من البخاري ومسلم لكل موضوع، مع التفسير الميسر. بلا إعلانات.',
                        body, 'topics-hub',
                        {'@context': 'https://schema.org', '@type': 'WebSite', 'name': 'نور القرآن', 'url': BASE, 'inLanguage': 'ar',
                         'potentialAction': {'@type': 'SearchAction', 'target': BASE + 'search/?q={search_term_string}',
                                             'query-input': 'required name=search_term_string'}}))
    return urls, published, slug, name, links


def build_search(verses, text_topics, published, slug, name, links, topics):
    order = sorted(published, key=lambda t: -len(links[t]))
    idx = {t: i for i, t in enumerate(order)}
    tlist = []
    for t in order:
        al = json.loads(topics[t]['aliases'] or '[]')
        tlist.append([slug[t], name(t), ' '.join(al + [topics[t]['label_ar']]), len(links[t])])
    vs = sorted(verses.values(), key=lambda v: (v['s'], v['a']))
    snames = [''] * 114
    for v in vs:
        snames[v['s'] - 1] = v['sname']
    vt = {}
    for v in vs:
        ids = sorted((idx[t] for t in text_topics.get(v['id'], ()) if t in idx), key=lambda i: -tlist[i][3])
        if ids:
            vt[f"{v['s']}:{v['a']}"] = ids[:5]
    data = {'v': [[v['s'], v['a'], v['text'], v['fold']] for v in vs], 's': snames,
            'sf': [re.sub(r'^ال', '', fold(s)) for s in snames], 't': tlist, 'vt': vt}
    (ROOT / 'data').mkdir(exist_ok=True)
    (ROOT / 'data' / 'search.json').write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    tries = ['الصبر', 'بر الوالدين', 'الرزق', '«إن مع العسر يسرا»', 'آية الكرسي', 'البقرة 255', 'التوكل', 'الاستغفار']
    body = f'''<h1>باحث قرآني: البحث في القرآن الكريم والسنة</h1>
<p class="lead">اكتب كلمة أو أكثر لتجد كل آية فيها هذه الكلمات، أو اسم موضوع لتجد آياته وأحاديثه الصحيحة. البحث يتجاهل التشكيل والهمزات، ويعمل في متصفحك دون إرسال شيء.</p>
<form role="search" class="noprint"><input id="q" type="search" name="q" placeholder="مثال: الصبر، أو: واصبر وما صبرك" aria-label="ابحث في القرآن والسنة" autocomplete="off"></form>
<p class="row noprint">{''.join(f'<button type="button" class="chip" data-try="{E(x.replace("آية الكرسي", "الله لا اله الا هو الحي القيوم"))}">{E(x)}</button>' for x in tries)}</p>
<div class="note">طرق البحث: كلمات متفرقة (تظهر الآيات التي فيها كل الكلمات)، أو عبارة بين «» لتطابق كما هي، أو رقم الآية مثل «2:255» أو «البقرة 255». في التطبيق بحث أوسع يشمل الأحاديث والتفسير وخريطة تربط النصوص ببعضها.</div>
<div id="hits" class="hits" aria-live="polite"></div>'''
    return page('search/', 'باحث قرآني: البحث في القرآن الكريم بالكلمة والموضوع | نور القرآن',
                'ابحث في آيات القرآن الكريم بالكلمة أو العبارة أو رقم الآية، وفي موضوعات القرآن والسنة مع الأحاديث الصحيحة. بلا تشكيل، بلا إعلانات.',
                body, 'search')


def build_khatma(verses, hadith_db):
    d = json.loads(PAGES_JSON.read_text(encoding='utf-8'))
    ptitles = [p['titleArabic'] for p in d['pages']]
    assert len(ptitles) == 604
    c = sqlite3.connect(DB)
    juz_start = [r[1] for r in c.execute("select cast(juz as int) j, min(cast(page as int)) from items where kind='verse' group by j order by j")]
    assert len(juz_start) == 30 and juz_start[0] == 1
    urls = []

    # 1) Ramadan khatma planner.
    pagedata = json.dumps({'t': ptitles, 'j': juz_start}, ensure_ascii=False)
    rows = ''.join(f'<tr><td>{j}</td><td>الجزء {j}<br><small>من ص {juz_start[j - 1]} ({E(ptitles[juz_start[j - 1] - 1])})</small></td>'
                   f'<td>{(juz_start[j] if j < 30 else 605) - juz_start[j - 1]}</td></tr>' for j in range(1, 31))
    body = f'''<h1>جدول ختمة رمضان</h1>
<p class="lead">اختر عدد الختمات وعدد الأيام، فيظهر لك ورد كل يوم بأرقام صفحات مصحف المدينة (604 صفحات)، ويمكن تقسيمه على الصلوات الخمس. اطبعه أو احفظه صورة.</p>
<div class="form noprint">
<div><label for="k">عدد الختمات</label><select id="k"><option>1</option><option>2</option><option>3</option><option>4</option><option>5</option></select></div>
<div><label for="days">عدد الأيام</label><select id="days"><option>30</option><option>29</option><option>20</option><option>15</option><option>10</option><option>7</option></select></div>
<div><label for="start">أول يوم (اختياري)</label><input id="start" type="date"></div>
<div><label class="check"><input id="split" type="checkbox" checked> قسّم الورد على الصلوات الخمس</label></div>
</div>
<p id="summary" class="note"></p>
<p class="noprint"><button id="print" type="button" class="btn ghost">اطبع الجدول</button></p>
<div id="plan"><table><thead><tr><th>اليوم</th><th>الورد</th><th>صفحات</th></tr></thead><tbody>{rows}</tbody></table></div>
<h2>كم صفحة أقرأ في اليوم لأختم في رمضان؟</h2>
<p>لختمة واحدة في 30 يومًا تقرأ جزءًا في اليوم، أي نحو 20 صفحة، وهي 4 صفحات بعد كل صلاة. لختمتين تقرأ جزأين في اليوم (نحو 40 صفحة، 8 بعد كل صلاة)، ولثلاث ختمات 3 أجزاء (نحو 60 صفحة).</p>
<p>وإن أردت أن تختم مع أهلك أو أصحابك فكل واحد يأخذ جزءًا أو أكثر: <a href="../khatma-jamaiya/">طريقة الختمة الجماعية</a>. وبعد الختم: <a href="../dua-khatm-al-quran/">ما يُدعى به عند ختم القرآن</a>.</p>
<script type="application/json" id="pagedata">{pagedata.replace("</", "<\\/")}</script>'''
    urls.append(page('khatma/jadwal-khatmat-ramadan/', 'جدول ختمة رمضان: ورد يومي بالصفحات لختمة أو أكثر | نور القرآن',
                     'جدول ختمة القرآن في رمضان: اختر عدد الختمات والأيام فيظهر ورد كل يوم بالصفحات والأجزاء، مقسمًا على الصلوات الخمس. للطباعة، بلا إعلانات.',
                     body, 'ramadan-plan'))

    # 2) Group khatma.
    body = '''<h1>الختمة الجماعية: كيف تختمون القرآن معًا</h1>
<p class="lead">الختمة الجماعية أن يقتسم الأهل أو الأصحاب أجزاء القرآن الثلاثين، فيقرأ كل واحد ما أخذه، حتى تُقرأ الأجزاء كلها. تصلح للعائلة في رمضان، ولحلقة المسجد، ولمجموعة العمل.</p>
<h2>وزّع الأجزاء على الأسماء</h2>
<p>اكتب الأسماء، كل اسم في سطر، فتُوزّع الأجزاء الثلاثون بينهم بالتساوي، وتظهر رسالة جاهزة لمجموعة واتساب.</p>
<div class="noprint"><label for="gtitle">اسم الختمة</label><input id="gtitle" type="text" placeholder="ختمة العائلة في رمضان">
<label for="names">الأسماء</label><textarea id="names" placeholder="أحمد&#10;فاطمة&#10;محمد&#10;مريم"></textarea></div>
<p class="share" id="gout" aria-live="polite"></p>
<p class="noprint"><a id="gwa" class="btn" hidden href="#" rel="noopener">أرسلها في واتساب</a></p>
<h2>تابعوا من أنهى جزءه</h2>
<p>في تطبيق نور القرآن تنشئ الختمة، وترسل رابط الدعوة في واتساب، فيختار كل واحد جزءه، ويرى الجميع ما قُرئ وما بقي حتى تكتمل الختمة، دون رسائل «تم» المتفرقة.</p>
<h2>ختمة ودعاء لمن توفي</h2>
<p>يجتمع كثير من الأهل على ختمة يدعون بعدها لقريب توفي. والدعاء للميت ينفعه باتفاق أهل العلم، فاجعلوا الختمة مناسبةً للدعاء له. أما إهداء ثواب القراءة نفسها للميت ففيه خلاف معروف بين العلماء، فاسأل من تثق بعلمه.</p>
<h2>تنبيه</h2>
<p>تقسيم الأجزاء ينظّم القراءة بين المجموعة، لكن كل قارئ له أجر ما قرأ هو، ولا يُعدّ وحده قد ختم القرآن. ومن أراد ختمة كاملة لنفسه فهذا <a href="../jadwal-khatmat-ramadan/">جدول ختمة رمضان</a>.</p>'''
    urls.append(page('khatma/khatma-jamaiya/', 'الختمة الجماعية: توزيع أجزاء القرآن على العائلة والأصحاب | نور القرآن',
                     'كيف تنظم ختمة جماعية للقرآن مع العائلة أو الأصحاب: وزّع الأجزاء الثلاثين على الأسماء، وأرسل الرسالة في واتساب، وتابعوا من أنهى جزءه.',
                     body, 'group-khatma',
                     {'@context': 'https://schema.org', '@type': 'HowTo', 'name': 'كيف تنظم ختمة جماعية للقرآن', 'inLanguage': 'ar',
                      'step': [{'@type': 'HowToStep', 'text': 'اكتب أسماء المشاركين، كل اسم في سطر.'},
                               {'@type': 'HowToStep', 'text': 'وزّع الأجزاء الثلاثين بينهم بالتساوي.'},
                               {'@type': 'HowToStep', 'text': 'أرسل التوزيع إلى مجموعة واتساب، ويكتب كل واحد «تم» إذا أنهى جزءه.'}]}))

    # 3) Dua at completing the Quran: only texts from the Quran and the two Sahihs, exactly as stored.
    quran_duas = ['2:127', '2:201', '2:286', '3:8', '3:193', '7:23', '14:40', '14:41', '17:24', '25:74', '46:15', '59:10']
    vmap = {f"{v['s']}:{v['a']}": v for v in verses.values()}
    qhtml = ''.join(f'<li class="card"><p class="dua">{E(vmap[k]["text"])}</p><div class="ref"><b>{E(vmap[k]["sname"])} {vmap[k]["a"]}</b></div></li>' for k in quran_duas)
    hd = []
    for hid in ['h:bukhari:6389', 'h:muslim:2721a', 'h:muslim:2720']:
        h = hadith_db[hid]
        m = re.search('\u200f\\s*"\u200f?\\s*(.+?)\\s*\u200f?"', h['text_ar'], re.S)
        words = m.group(1).strip() if m else h['text_ar']
        assert words in h['text_ar']
        hd.append(f'<li class="card"><p class="dua">{E(words)}</p><div class="ref"><b>{E(h["ref"])}</b><a href="{E(h["url"])}" rel="noopener">الحديث كاملًا</a></div></li>')
    body = f'''<h1>دعاء ختم القرآن</h1>
<p class="lead">لم يثبت عن النبي ﷺ دعاء مخصوص يقال عند ختم القرآن. وصحّ عن أنس بن مالك رضي الله عنه أنه كان إذا ختم القرآن جمع أهله ودعا لهم (رواه الدارمي، وصحّح إسناده النووي وابن حجر). فادعُ بما تحب، ومن أجمع الدعاء ما جاء في القرآن والسنة الصحيحة، وهذه منه:</p>
<h2>أدعية من القرآن الكريم</h2>
<ol class="list">{qhtml}</ol>
<h2>أدعية من السنة الصحيحة</h2>
<ol class="list">{''.join(hd)}</ol>
<h2>أما الدعاء المشهور «اللهم ارحمني بالقرآن...»</h2>
<p>الدعاء الطويل المتداول باسم «دعاء ختم القرآن» لا تصح نسبته إلى النبي ﷺ ولا إلى شيخ الإسلام ابن تيمية كما يُكتب في آخر بعض المصاحف، ولا حرج في الدعاء بما فيه من معانٍ حسنة دون اعتقاد أنه سنة. انظر <a href="https://islamqa.info/ar/answers/65581" rel="noopener">هل في السنة دعاء بعد ختم القرآن؟</a></p>
<h2>اختموا معًا</h2>
<p>اجمع أهلك على ختمة في رمضان، ثم اجتمعوا للدعاء كما كان يفعل أنس رضي الله عنه: <a href="../khatma-jamaiya/">الختمة الجماعية</a> · <a href="../jadwal-khatmat-ramadan/">جدول ختمة رمضان</a></p>'''
    urls.append(page('khatma/dua-khatm-al-quran/', 'دعاء ختم القرآن: ما ثبت فيه وأدعية من القرآن والسنة | نور القرآن',
                     'دعاء ختم القرآن الكريم: ما صح عن أنس رضي الله عنه عند الختم، وأدعية جامعة من القرآن وصحيحي البخاري ومسلم، وحكم الدعاء المشهور في آخر المصحف.',
                     body, 'dua-khatm'))
    return urls


def build():
    for d in ('topics', 'search', 'khatma', 'data'):
        if (ROOT / d).exists():
            shutil.rmtree(ROOT / d)
    (ROOT / 'assets').mkdir(exist_ok=True)
    shutil.copyfile(ROOT / 'src' / 'site.css', ROOT / 'assets' / 'site.css')
    shutil.copyfile(ROOT / 'src' / 'site.js', ROOT / 'assets' / 'site.js')
    from PIL import Image
    Image.open(ICON).convert('RGB').resize((192, 192), Image.LANCZOS).save(ROOT / 'assets' / 'noor-icon.png')
    (ROOT / '.nojekyll').write_text('')
    topics, links, text_topics, verses, hadith, tafsir = load()
    turls, published, slug, name, links = build_topics(topics, links, text_topics, verses, hadith, tafsir)
    surl = build_search(verses, text_topics, published, slug, name, links, topics)
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
    hdb = {r['id']: dict(r) for r in c.execute("select id,ref,url,text_ar from items where id in ('h:bukhari:6389','h:muslim:2721a','h:muslim:2720')")}
    kurls = build_khatma(verses, hdb)
    urls = [BASE] + kurls + [surl] + turls + [BASE + 'privacy.html', BASE + 'support.html']
    (ROOT / 'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                      + ''.join(f'<url><loc>{E(u)}</loc></url>\n' for u in urls) + '</urlset>\n', encoding='utf-8')
    (ROOT / 'robots.txt').write_text(f'User-agent: *\nAllow: /\nSitemap: {BASE}sitemap.xml\n', encoding='utf-8')
    return urls, verses, hadith


def check(urls, verses, hadith):
    """Every verse and hadith shown must be byte-identical to the stored text."""
    vt = {v['text'] for v in verses.values()}
    ht = {h['text_ar'] for h in hadith.values()}
    shown = 0
    for u in urls:
        if not u.endswith('/') or u == BASE:
            continue
        t = (ROOT / u[len(BASE):] / 'index.html').read_text(encoding='utf-8')
        assert t.count('<h1>') == 1 and 'utm_campaign' in t, u
        for m in re.finditer(r'<p class="q">(.*?)</p>', t, re.S):
            assert html.unescape(m.group(1)) in vt, u; shown += 1
        for m in re.finditer(r'<p class="h">(.*?)</p>', t, re.S):
            assert html.unescape(m.group(1)) in ht, u; shown += 1
    return shown


if __name__ == '__main__':
    made, verses, hadith = build()
    print(len(made), 'urls;', check(made, verses, hadith), 'texts checked against the knowledge base')
