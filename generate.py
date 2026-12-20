from pathlib import Path
from datetime import date, timedelta
from html import escape
from collections import Counter
import json
import os
import urllib.request
import math
import random
import sys
import textwrap
from PIL import Image, ImageOps

ROOT = Path(__file__).parent
ASSETS = ROOT / 'assets'
ASSETS.mkdir(exist_ok=True)
W = 900
FONT = 'ui-monospace, SFMono-Regular, Consolas, Liberation Mono, monospace'
GLYPHS = {
    'P':['11110','10001','10001','11110','10000','10000','10000'],
    'A':['01110','10001','10001','11111','10001','10001','10001'],
    'S':['01111','10000','10000','01110','00001','00001','11110'],
    'I':['11111','00100','00100','00100','00100','00100','11111'],
    'N':['10001','11001','10101','10011','10001','10001','10001'],
    'D':['11110','10001','10001','10001','10001','10001','11110'],
    'U':['10001','10001','10001','10001','10001','10001','01110'],
}
LEVELS = '00000000000000000000000000000000000000000000000000000000000000000000000000000000000021000000000000000000000000000000000011110021010020001200313142011100200022100000002232011000000000022210210000000000000000000013323233123231332213343233333224431122343124432231332302122324211131401001210322011322111324211320100042000000000000113210203232000000000000221241211100000'
START = date(2025,12,21)
TOTAL = 1274
COMMITS = None
METRICS = {'repos':16,'followers':8,'following':2,'starred':21}
LANGUAGES = {'JavaScript':6,'Dart':3,'Python':2,'HTML':1,'Java':1,'C++':1}
DATA_FILE = ROOT / 'source' / 'stats.json'


def read_data():
    global START, LEVELS, TOTAL, COMMITS, METRICS, LANGUAGES
    if DATA_FILE.exists():
        data=json.loads(DATA_FILE.read_text())
        START=date.fromisoformat(data['start']); LEVELS=data['levels']; TOTAL=data['total']
        COMMITS=data.get('commits'); METRICS=data['metrics']; LANGUAGES=data['languages']


def refresh_data():
    global START, LEVELS, TOTAL, COMMITS, METRICS, LANGUAGES
    query='''query($cursor:String) {
      user(login:"Pasindu-Fdo") {
        contributionsCollection {
          totalCommitContributions
          contributionCalendar { totalContributions weeks { contributionDays { date contributionLevel } } }
        }
        repositories(first:100, after:$cursor, privacy:PUBLIC, ownerAffiliations:OWNER) {
          totalCount pageInfo { hasNextPage endCursor } nodes { primaryLanguage { name } }
        }
        followers { totalCount } following { totalCount } starredRepositories { totalCount }
      }
    }'''
    cursor=None; languages=Counter()
    while True:
        payload=json.dumps({'query':query,'variables':{'cursor':cursor}}).encode()
        request=urllib.request.Request('https://api.github.com/graphql',data=payload,headers={
            'Authorization':'Bearer '+os.environ['GITHUB_TOKEN'],
            'Content-Type':'application/json', 'User-Agent':'Pasindu-Fdo-profile-readme'})
        with urllib.request.urlopen(request,timeout=30) as response:
            result=json.load(response)
        if result.get('errors'):
            raise RuntimeError(result['errors'][0]['message'])
        user=result['data']['user']; repositories=user['repositories']
        for repo in repositories['nodes']:
            if repo['primaryLanguage']:
                languages[repo['primaryLanguage']['name']]+=1
        if not repositories['pageInfo']['hasNextPage']:
            break
        cursor=repositories['pageInfo']['endCursor']
    calendar=user['contributionsCollection']['contributionCalendar']
    days=sorted((day for week in calendar['weeks'] for day in week['contributionDays']),key=lambda day:day['date'])
    if not days:
        raise RuntimeError('GitHub returned an empty contribution calendar')
    scale={'NONE':'0','FIRST_QUARTILE':'1','SECOND_QUARTILE':'2','THIRD_QUARTILE':'3','FOURTH_QUARTILE':'4'}
    START=date.fromisoformat(days[0]['date']); end=date.fromisoformat(days[-1]['date'])
    values={date.fromisoformat(day['date']):scale[day['contributionLevel']] for day in days}
    LEVELS=''.join(values.get(START+timedelta(days=i),'0') for i in range((end-START).days+1))
    TOTAL=calendar['totalContributions']
    COMMITS=user['contributionsCollection']['totalCommitContributions']
    METRICS={'repos':repositories['totalCount'],'followers':user['followers']['totalCount'],'following':user['following']['totalCount'],'starred':user['starredRepositories']['totalCount']}
    top=languages.most_common()
    LANGUAGES=dict(top[:5] if len(top)>6 else top)
    if len(top)>6:
        LANGUAGES['Other']=sum(count for _,count in top[5:])
    DATA_FILE.parent.mkdir(exist_ok=True)
    DATA_FILE.write_text(json.dumps({'start':START.isoformat(),'levels':LEVELS,'total':TOTAL,'commits':COMMITS,'metrics':METRICS,'languages':LANGUAGES},indent=2)+'\n')

PALETTES = {
    'dark':dict(bg='#09090b', panel='#101013', empty='#1a171b', border='#272229', text='#e9e8e9', muted='#99939d', red='#ff454a', shades=['#301316','#62191d','#a92528','#e33639','#ff6462']),
    'light':dict(bg='#fff9f9', panel='#ffffff', empty='#f2e5e5', border='#ead7d7', text='#282126', muted='#695c64', red='#ba252b', shades=['#f4d2d1','#eb9294','#db555a','#b82e37','#8b1723']),
}

def rect(x,y,w,h,fill,rx=2,stroke=None,delay=None):
    extra = f' stroke="{stroke}"' if stroke else ''
    animation = '' if delay is None else reveal(delay, 0.28, 0.04)
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}"{extra}>{animation}</rect>'

def txt(x,y,value,size=14,fill=None,weight=400,anchor='start'):
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill or P["text"]}" text-anchor="{anchor}">{escape(str(value))}</text>'

def reveal(delay, duration, start=0):
    if delay == 0:
        return f'<animate attributeName="opacity" values="{start};1" dur="{duration:.3f}s" fill="freeze"/>'
    total = delay + duration
    return f'<animate attributeName="opacity" values="0;{start};1" keyTimes="0;{delay/total:.5f};1" dur="{total:.3f}s" fill="freeze"/>'


def group(content, delay=0):
    return f'<g>{reveal(delay, 0.45)}{content}</g>'

def line(x1,y1,x2,y2,color=None):
    return f'<path d="M{x1} {y1}L{x2} {y2}" fill="none" stroke="{color or P["border"]}"/>'

def heading(name,meta=''):
    result = rect(23,20,10,10,P['red'],2) + txt(43,30,name,17,weight=700)
    if meta: result += txt(877,30,meta,12,P['muted'],anchor='end')
    return result + line(23,43,877,43)

def save(name,h,content,w=W):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" font-family="{FONT}"><title>{escape(name.replace("-"," ").title())} — Pasindu Deshan</title>{rect(0,0,w,h,P["bg"],10,P["border"])}{content}</svg>'
    (ASSETS / f'{name}-{theme}.svg').write_text(svg,encoding='utf-8')


def color_mix(first, second, amount):
    a = bytes.fromhex(first.lstrip('#'))
    b = bytes.fromhex(second.lstrip('#'))
    return '#' + ''.join(f'{round(x+(y-x)*amount):02x}' for x,y in zip(a,b))


def tile_reveal(x, y, size, radius, final, delay, *, strength, grow=False):
    """Illuminate a contribution square with a delayed, eased color pulse."""
    duration = delay + 0.88
    keys = f'0;{delay/duration:.5f};{(delay+0.26)/duration:.5f};{(delay+0.52)/duration:.5f};1'
    spline = '0 0 1 1;0.20 0.70 0.30 1;0.25 0 0.25 1;0.30 0 0.20 1'
    ember = color_mix(P['empty'], final, 0.50)
    peak = color_mix(final, '#ff9a91' if theme=='dark' else '#9c1423', strength)
    animation = (f'<animate attributeName="fill" values="{P["empty"]};{P["empty"]};{ember};{peak};{final}" '
                 f'keyTimes="{keys}" calcMode="spline" keySplines="{spline}" dur="{duration:.3f}s" fill="freeze"/>')
    if not grow:
        return f'<rect x="{x:.2f}" y="{y:.2f}" width="{size}" height="{size}" rx="{radius}" fill="{final}">{animation}</rect>'
    center_x=x+size/2
    center_y=y+size/2
    scale = (f'<animateTransform attributeName="transform" type="scale" values="0.28;0.28;0.78;1.08;1" '
             f'keyTimes="{keys}" calcMode="spline" keySplines="{spline}" dur="{duration:.3f}s" fill="freeze"/>')
    return (rect(round(x,2),round(y,2),size,size,P['empty'],radius)
            + f'<g transform="translate({center_x:.2f} {center_y:.2f})"><g>{scale}'
            + f'<rect x="{-size/2:.2f}" y="{-size/2:.2f}" width="{size}" height="{size}" rx="{radius}" fill="{final}">{animation}</rect></g></g>')


def ambient_tile(x,y,size,radius,delay):
    """A dim scan pulse that fades back to an inactive contribution square."""
    duration=delay+0.55
    keys=f'0;{delay/duration:.5f};{(delay+0.22)/duration:.5f};1'
    accent=color_mix(P['empty'],P['shades'][2],0.34)
    animation=(f'<animate attributeName="fill" values="{P["empty"]};{P["empty"]};{accent};{P["empty"]}" '
               f'keyTimes="{keys}" calcMode="spline" keySplines="0 0 1 1;0.2 0.7 0.3 1;0.3 0 0.2 1" dur="{duration:.3f}s" fill="freeze"/>')
    return f'<rect x="{x:.2f}" y="{y:.2f}" width="{size}" height="{size}" rx="{radius}" fill="{P["empty"]}">{animation}</rect>'


def name_tile(x, y, size, row, col, final):
    """Shuffle every calendar cell through red shades, then resolve the name."""
    rng=random.Random(143+row*45+col)
    # The random colors and first-stage timings are independent of the letter mask.
    # Therefore the complete grid appears to scramble before the word is revealed.
    colors=rng.sample(P['shades'], k=5)
    ignition=0.07+rng.uniform(0,0.16)+col*0.003
    shuffle_one=0.78+rng.uniform(0,0.10)
    shuffle_two=1.12+rng.uniform(0,0.11)
    resolve=1.62+col*0.049+rng.uniform(0,0.045)
    shuffle_last=(shuffle_two+resolve)/2
    duration=resolve+0.60
    # All cells participate in the wave. Letter pixels flash and hold their red
    # colors, while the other pixels gently return to the empty calendar shade.
    if final==P['empty']:
        peak=color_mix(P['empty'],colors[4],0.30)
    else:
        peak=color_mix(final,'#ffaca5' if theme=='dark' else '#9c1423',0.78)
    values=[P['empty'],P['empty'],colors[0],colors[1],colors[2],colors[3],colors[4],peak,final]
    times=[0,ignition,ignition+0.31,shuffle_one,shuffle_two,shuffle_last,resolve,resolve+0.24,duration]
    keys=';'.join(f'{time/duration:.5f}' for time in times)
    splines=';'.join(['0 0 1 1']+['0.42 0 0.25 1']*(len(times)-2))
    animation=(f'<animate attributeName="fill" values="{";".join(values)}" keyTimes="{keys}" '
               f'calcMode="spline" keySplines="{splines}" dur="{duration:.3f}s" fill="freeze"/>')
    return f'<rect x="{x:.2f}" y="{y:.2f}" width="{size}" height="{size}" rx="2" fill="{final}">{animation}</rect>'


def header(avatar):
    n=40; portrait_step=5.1; portrait_size=4.35
    gray=ImageOps.fit(avatar.convert('L'),(n,n),centering=(0.5,0.44))
    gray=ImageOps.autocontrast(gray,cutoff=1)
    result=txt(24,31,'> hello, world_',14,P['red'],700)+txt(876,31,'@Pasindu-Fdo',13,P['muted'],anchor='end')
    for row in range(n):
        for col in range(n):
            x=24+col*portrait_step; y=53+row*portrait_step
            value=(gray.getpixel((col,row))/255)**0.72
            # Spread an organic wave from the portrait's face into the surrounding pixels.
            ripple=math.hypot((col-19)*0.91,(row-15)*1.08)
            jitter=((row*17+col*29)%19)/19*0.17
            delay=0.15+ripple*0.055+jitter
            if value<0.12:
                result+=ambient_tile(x,y,portrait_size,0.6,delay) if (row+col*3)%7==0 else rect(round(x,2),round(y,2),portrait_size,portrait_size,P['empty'],0.6)
            else:
                color=P['shades'][min(4,int(value*5))]
                result+=tile_reveal(x,y,portrait_size,0.6,color,delay,strength=0.13+value*0.25,grow=value>0.56 and (row*7+col)%5==0)
    result+=line(247,53,247,257)

    # A single, uninterrupted contribution-calendar grid forms the full name.
    # The 5x7 letter pixels are aligned to the same grid as every inactive square.
    letters='PASINDU'; rows=9; columns=45; step=13; size=10.8
    lit={}
    for index,char in enumerate(letters):
        for row,pattern in enumerate(GLYPHS[char]):
            for col,bit in enumerate(pattern):
                if bit=='1':
                    lit[(row+1,index*6+col+2)]=index
    for row in range(rows):
        for col in range(columns):
            x=272+col*step; y=48+row*step
            if (row,col) in lit:
                index=lit[(row,col)]
                shade=4 if (row*5+col*3+index)%5 in (0,1) else 3
                final=P['shades'][shade]
            else:
                final=P['empty']
            result+=name_tile(x,y,size,row,col,final)
    result+=group(txt(272,190,'PASINDU DESHAN',15,P['red'],700)+txt(272,214,'Full-stack developer // Laravel specialist',16,weight=600)+txt(272,237,'Open source · Clean architecture · Cloud & DevOps',13,P['muted'])+rect(273,250,7,7,P['red'],1)+txt(289,258,'Negombo, Sri Lanka  /  Irusri Group AB',12,P['muted']),3.85)
    save('hero',279,result)


def about():
    content=heading('about','// a developer who builds for reliability')
    rows=[('BUILD','Scalable applications and APIs with Laravel, PHP and Node.js.'),('DESIGN','Clean architecture, REST APIs and maintainable databases.'),('CREATE','React, Vue.js and Next.js experiences with real-time features.'),('DEPLOY','Docker, AWS and deployment pipelines for reliable releases.'),('OPTIMIZE','Performance, automation and tools that help developers ship.'),('GROW','Open-source contributions and continuous learning.')]
    content+=line(32,71,32,222,P['shades'][2])
    for i,(label,desc) in enumerate(rows):
        y=71+i*30
        content+=group(rect(27,y-7,10,10,P['red'] if i%2 else P['shades'][2],2)+txt(51,y+2,label,13,P['red'],700)+txt(139,y+2,desc,13),0.10+i*0.16)
    save('about',248,content)

SKILLS=[('Laravel','L','#ff3b30'),('PHP','php','#8892bf'),('Node.js','JS','#77b35f'),('React','⚛','#61dafb'),('Vue.js','V','#42b883'),('Next.js','N','#999999'),('Docker','▦','#2496ed'),('AWS','aws','#ff9900'),('Git','◇','#f05032'),('MySQL','SQL','#4394b8')]

def skill_mark(label, fallback, color, x, y):
    if label=='React':
        rings=''.join(f'<ellipse cx="{x}" cy="{y}" rx="17" ry="6.8" fill="none" stroke="{color}" stroke-width="1.8" transform="rotate({angle} {x} {y})"/>' for angle in (0,60,120))
        return rings+f'<circle cx="{x}" cy="{y}" r="3.2" fill="{color}"/>'
    if label=='Vue.js':
        return f'<path d="M{x-18} {y-13}h8l10 16 10-16h8L{x} {y+17}Z" fill="{color}"/><path d="M{x-9} {y-13}h5l4 8 4-8h5L{x} {y+4}Z" fill="#31485a"/>'
    if label=='Node.js':
        return f'<path d="M{x} {y-16}l14 8v16l-14 8-14-8v-16Z" fill="none" stroke="{color}" stroke-width="2"/>'+txt(x,y+5,'JS',12,color,700,'middle')
    if label=='Docker':
        blocks=''.join(rect(x-14+i*7,y-7-r*7,6,6,color,1) for r,count in ((0,4),(1,3),(2,1)) for i in range(count))
        return blocks+f'<path d="M{x-18} {y+1}h32c3 0 5-3 6-6 3 5 1 12-6 15-4 7-24 13-32-9Z" fill="{color}"/>'
    if label=='Git':
        return f'<rect x="{x-12}" y="{y-12}" width="24" height="24" rx="2" fill="{color}" transform="rotate(45 {x} {y})"/><path d="M{x-7} {y-7}l14 14M{x} {y}v9" stroke="#fff" stroke-width="2" fill="none"/><circle cx="{x-7}" cy="{y-7}" r="2.5" fill="#fff"/><circle cx="{x+7}" cy="{y+7}" r="2.5" fill="#fff"/><circle cx="{x}" cy="{y+9}" r="2.5" fill="#fff"/>'
    if label=='AWS':
        return txt(x,y+3,'aws',18,color,700,'middle')+f'<path d="M{x-15} {y+9}Q{x} {y+17} {x+15} {y+7}" stroke="{color}" stroke-width="2" fill="none"/>'
    if label=='PHP':
        return f'<ellipse cx="{x}" cy="{y}" rx="22" ry="13" fill="{color}"/>'+txt(x,y+4,'php',15,'#10131d',700,'middle')
    if label=='Next.js':
        return f'<circle cx="{x}" cy="{y}" r="16" fill="none" stroke="{color}" stroke-width="2"/>'+txt(x,y+6,'N',22,color,700,'middle')
    return txt(x,y+7,fallback,22,color,700,'middle')


def stack():
    content=heading('stack','// languages, frameworks & infrastructure')
    for i,(label,icon,color) in enumerate(SKILLS):
        x=32+i*86
        content+=group(rect(x,62,62,55,P['panel'],6,P['border'])+skill_mark(label,icon,color,x+31,89)+txt(x+31,141,label,12,P['text'],500,'middle'),i*.09)
    save('stack',162,content)


def stats():
    end=START+timedelta(days=len(LEVELS)-1)
    c=heading('stats',f'// public profile · {end.isoformat()}')
    entries=[(TOTAL,'contribs'),(COMMITS,'commits')]+[(v,k) for k,v in METRICS.items()]
    maximum=max(1,max(v for v,_ in entries if v is not None))
    for i,(value,label) in enumerate(entries):
        x=29+i*87
        height=round(140*math.log1p(value or 0)/math.log1p(maximum))
        if value: height=max(20,height)
        rows=height//10
        c+=txt(x+34,86,f'{value:,}' if value is not None else '—',21,weight=700,anchor='middle')
        for row in range(14):
            for col in range(6):
                y=240-row*10; color=P['shades'][min(4,row//3)] if row<rows else P['empty']
                c+=rect(x+col*11,y,9.5,8.5,color,1,delay=0.06+row*.055+col*.015 if row<rows else None)
        c+=txt(x+32,269,label,11,P['muted'],anchor='middle')
    c+=line(557,60,557,276)+txt(582,76,'primary languages',14,weight=700)
    total=sum(LANGUAGES.values()); tiles=[]
    previous=0; cumulative=0
    for i,(name,count) in enumerate(LANGUAGES.items()):
        color=(P['shades']+[P['muted']])[i]
        cumulative+=count
        target=round(cumulative*16/total) if total else 0
        tiles.extend([color]*(target-previous)); previous=target
        c+=rect(736,93+i*27,9,9,color)+txt(753,101+i*27,name,12)+txt(870,101+i*27,f'{count}',12,P['muted'],anchor='end')
    for i,color in enumerate(tiles):
        c+=rect(582+(i%4)*33,92+(i//4)*33,30,30,color,2,delay=0.15+i*0.06)
    c+=txt(582,252,f'{total} language-tagged public repos',11,P['muted'])
    note='Commit count appears after the first refresh.' if COMMITS is None else 'Commits & contributions: past year · Logarithmic bars'
    c+=txt(30,295,note,11,P['muted'])
    save('stats',311,c)


def activity():
    c=heading('activity',f'// {len(LEVELS)} days of contributions')
    start=START; end=start+timedelta(days=len(LEVELS)-1); last_month=None
    offset=(start.weekday()+1)%7
    for i,v in enumerate(LEVELS):
        day=start+timedelta(days=i); week=(i+offset)//7; weekday=(i+offset)%7
        x=57+week*12; y=78+weekday*12
        if (weekday==0 or i==0) and day.month!=last_month:
            last_month=day.month; c+=txt(x,68,day.strftime('%b'),10,P['muted'])
        c+=rect(x,y,10,10,P['empty'] if v=='0' else P['shades'][int(v)],1.8,delay=0.04+week*.018+weekday*.04 if v!='0' else None)
    for day,y in [('Mon',100),('Wed',124),('Fri',148)]: c+=txt(23,y,day,10,P['muted'])
    c+=line(711,62,711,165)+txt(736,92,f'{TOTAL:,}',32,P['red'],700)+txt(736,109,'contributions',12,P['muted'])
    c+=txt(736,135,str(sum(v!='0' for v in LEVELS)),20,weight=700)+txt(736,152,'active days',12,P['muted'])
    c+=txt(57,189,f'{start:%b %Y} — {end:%b %Y}',11,P['muted'])+txt(563,189,'Less',10,P['muted'])
    for i,color in enumerate([P['empty']]+P['shades'][1:]): c+=rect(600+i*12,179,10,10,color)
    c+=txt(665,189,'More',10,P['muted'])
    save('activity',207,c)

PROJECTS=[
 ('express-init','Express-Init-Package','CLI scaffolding for production-ready Express authentication starter projects.','JavaScript','2 stars'),
 ('mern-auth','MERN-Auth','Authentication with OTP verification, JWT tokens and password reset flows.','JavaScript',''),
 ('quiet-hours','Quiet-Hours-Scheduler','Next.js scheduler for quiet-study blocks, with database events and cron jobs.','JavaScript',''),
 ('medflow','Hostpital-Management-System','JavaFX healthcare management system for patients, billing and appointments.','Java',''),
]

def projects():
    save('projects',52,heading('projects','// select a repository to explore'))
    for i,(slug,title,desc,lang,stars) in enumerate(PROJECTS):
        c=group(rect(18,20,9,10,P['red'],1)+txt(37,29,title,15,P['red'],700)+txt(426,29,'↗',17,P['muted'],anchor='end'),0.04+i*.09)
        for j,part in enumerate(textwrap.wrap(desc,width=49)): c+=group(txt(20,58+j*18,part,13),0.18+i*.09)
        c+=rect(20,105,9,9,'#e9c346' if lang=='JavaScript' else '#e87837')+txt(36,114,lang,12,P['muted'])
        if stars: c+=txt(426,114,'★ '+stars,12,P['muted'],anchor='end')
        save('project-'+slug,134,c,444)


def contact():
    save('contact',52,heading('connect','// find me online'))
    for name,label,icon in [('portfolio','Portfolio','↗'),('github','GitHub','⌘'),('linkedin','LinkedIn','in'),('email','Email','@')]:
        c=rect(16,17,28,28,P['panel'],4,P['border'])+txt(30,36,icon,16,P['red'],700,'middle')+txt(55,36,label,14,weight=600)+txt(202,36,'↗',15,P['muted'],anchor='end')
        save('contact-'+name,61,c,216)
    save('footer',49,rect(22,20,8,8,P['red'])+txt(43,29,'Building the future, one line of code at a time.',13,P['muted'])+txt(877,29,'// EOF',12,P['red'],anchor='end'))

if __name__=='__main__':
    read_data()
    if '--refresh' in sys.argv: refresh_data()
    avatar=Image.open(ROOT/'source'/'avatar.png')
    for theme,P in PALETTES.items():
        header(avatar); about(); stack(); stats(); activity(); projects(); contact()
