import json, re, html, os
from pathlib import Path
from datetime import datetime, timezone
import requests

# Public job boards only. No credentials required.
AREAS = {
    'Defense & security': r'national security|defen[cs]e|military|warfighting|wargam|intelligence analysis|strategic competition|deterrence|acquisition|operations research|homeland security|weapon systems|geopolitic',
    'Science & technology': r'science.{0,15}technology|technology policy|emerging technolog|science policy|research policy|technology assessment|innovation policy|biotech|biosecurity|biosafety|chemical|biological|critical mineral|regulatory affairs|scientific research',
    'AI & cyber': r'artificial intelligence|\bai governance\b|\bai policy\b|cyber|machine learning policy|technology governance',
    'Nuclear & energy': r'nuclear|nonproliferation|fusion energy|fusion power|energy security|energy policy|radiological|tritium',
    'Space & aerospace': r'aerospace|space policy|space systems|satellite|space security|space domain|orbital|hypersonic',
    'Government & policy': r'government affairs|government relations|legislative|public policy|foreign policy|international affairs|policy research|congressional|public affairs',
}
ROLE = r'\bintern\b|internship|fellow|analyst|research assistant|research associate|policy associate|program associate|government affairs|government relations|policy assistant|program assistant|coordinator|junior|entry.level|associate consultant|researcher'
SENIOR = r'\b(senior|sr\.?|principal|director|manager|staff|lead|head|vice president|chief|distinguished)\b'
DC = r'\b(?:washington\s*,?\s*(?:d\.?\s*c\.?|district of columbia)|washington dc|district of columbia|\bdmv\b|arlington|alexandria|mclean|tysons|reston|herndon|fairfax|falls church|chantilly|bethesda|rockville|silver spring|college park|greenbelt|laurel|chevy chase|suitland|fort meade|lorton|springfield\s*,?\s*va)\b'
NONUS = r'\b(?:united kingdom|canada|germany|france|india|australia|japan|singapore|netherlands|switzerland|israel|united arab emirates|poland|sweden|london|toronto|berlin|paris|sydney|tokyo|bengaluru|dublin|dubai|seoul)\b'
SPRING = r'\bspring\s*(?:semester\s*)?(?:2027|27)\b|\b2027\s*spring\b|\b(?:january|february)\s+(?:of\s+)?2027\b'
SUMMER = r'\bsummer\s*(?:2027|27)?\b|\bfall\s*2027\b'

def clean(v):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html.unescape(str(v or '')))).strip()

def snippets(t, pattern, limit=800):
    return ' | '.join(dict.fromkeys(m.group(0).strip() for m in re.finditer(pattern,t,re.I)))[:limit] or 'Not stated'

def context(t, pattern):
    return snippets(t, r'[^.!?;]{0,75}(?:'+pattern+r')[^.!?;]{0,95}')

def board_jobs(s):
    slug=s['board']; provider=s.get('provider','greenhouse').lower()
    if provider=='adzuna':
        app_id=os.getenv('ADZUNA_APP_ID'); key=os.getenv('ADZUNA_APP_KEY')
        if not app_id or not key: raise ValueError('Adzuna credentials not configured; employer not searched')
        for term in ('intern','analyst','research associate','fellow'):
            r=requests.get('https://api.adzuna.com/v1/api/jobs/us/search/1',params={'app_id':app_id,'app_key':key,'company':s['company'],'what':term,'results_per_page':50},timeout=35)
            if not r.ok: raise ValueError(f'Adzuna HTTP {r.status_code}')
            for j in r.json().get('results',[]):
                actual=(j.get('company') or {}).get('display_name','')
                norm=lambda v: re.sub(r'[^a-z0-9]','',v.lower())
                if not norm(actual) or norm(s['company']) not in norm(actual): continue
                # Adzuna descriptions can be abbreviated; never treat estimated pay as advertised.
                pay=''
                if str(j.get('salary_is_predicted','1'))=='0' and j.get('salary_min') and j.get('salary_max'):
                    pay=f"USD {j['salary_min']}–{j['salary_max']} (source-reported; verify)"
                yield j.get('title',''),(j.get('location') or {}).get('display_name',''),j.get('redirect_url',''),j.get('description',''),j.get('created',''),pay
        return
    if provider=='smartrecruiters':
        base=f'https://api.smartrecruiters.com/v1/companies/{slug}/postings'
        offset=0
        while True:
            r=requests.get(base,params={'limit':100,'offset':offset},timeout=35);r.raise_for_status(); data=r.json(); rows=data.get('content',[])
            for j in rows:
                if not re.search(ROLE,j.get('name',''),re.I) or re.search(SENIOR,j.get('name',''),re.I): continue
                r=requests.get(base+'/'+str(j['id']),timeout=35);r.raise_for_status(); detail=r.json()
                loc=detail.get('location') or j.get('location') or {}; text=' '.join(str(x.get('text','')) for x in (detail.get('jobAd') or {}).get('sections',{}).values() if isinstance(x,dict))
                yield detail.get('name',j.get('name','')),', '.join(str(loc.get(k,'')) for k in ('city','region','country') if loc.get(k)),f"https://jobs.smartrecruiters.com/{slug}/{j['id']}",text,detail.get('releasedDate',j.get('releasedDate','')),''
            offset+=len(rows)
            if not rows or offset>=data.get('totalFound',offset): break
        return
    if not re.fullmatch(r'[A-Za-z0-9_.-]+',slug): raise ValueError('Invalid board slug')
    if provider=='greenhouse':
        u=f'https://boards-api.greenhouse.io/v1/boards/{slug}/jobs'; params={'content':'true'}
    elif provider=='lever':
        u=f'https://api.lever.co/v0/postings/{slug}'; params={'mode':'json'}
    elif provider=='ashby':
        u=f'https://api.ashbyhq.com/posting-api/job-board/{slug}'; params={'includeCompensation':'true'}
    else: raise ValueError('Unsupported provider')
    r=requests.get(u,params=params,timeout=35); r.raise_for_status(); data=r.json()
    rows=data if provider=='lever' else data['jobs']
    for j in rows:
        if provider=='greenhouse':
            yield j.get('title',''), (j.get('location') or {}).get('name',''), j.get('absolute_url',''), j.get('content',''), j.get('updated_at',''), ''
        elif provider=='lever':
            c=j.get('categories') or {}; loc=', '.join(c.get('allLocations') or []) or c.get('location','')
            body=' '.join([j.get('descriptionPlain') or j.get('description') or '',*(str(x.get('text',''))+' '+str(x.get('content','')) for x in j.get('lists',[])),j.get('additionalPlain') or ''])
            pay=j.get('salaryDescriptionPlain') or j.get('salaryDescription') or ''
            if not pay and isinstance(j.get('salaryRange'),dict):
                p=j['salaryRange']; pay=f"{p.get('currency','')} {p.get('min','')}–{p.get('max','')} {p.get('interval','')}"
            yield j.get('text',''),loc,j.get('hostedUrl',''),body,'',pay
        else:
            loc=j.get('location',''); loc=', '.join([loc]+[x.get('location','') for x in j.get('secondaryLocations',[]) if isinstance(x,dict)])
            yield j.get('title',''),loc,j.get('jobUrl') or j.get('applyUrl',''),j.get('descriptionPlain') or j.get('descriptionHtml',''),j.get('publishedAt',''),(j.get('compensation') or {}).get('compensationTierSummary','')

def screen(company, raw):
    title,loc,url,body,updated,pay=raw; title=clean(title); loc=clean(loc); body=clean(body)
    if not title or not re.match(r'^https?://',url or '') or not re.search(ROLE,title,re.I):return
    if re.search(SENIOR,title,re.I):return
    if re.search(NONUS,loc,re.I) and not re.search(r'\bUS\b|\bUSA\b|United States|'+DC,loc,re.I):return
    combined=title+' '+body
    intern=bool(re.search(r'\bintern\b|internship|fellow',title,re.I))
    # Ignore explicitly experienced roles even if their titles sound junior.
    exp=context(body,r'\b\d+\s*(?:\+|[-–]\s*\d+)?\s*years?\s+(?:of\s+)?(?:relevant\s+|professional\s+|work\s+)?experience')
    required_high=re.search(r'(?:minimum(?: of)?|at least|required)\s*:?\s*(?:[4-9]|\d{2,})\s*\+?\s*years?|\b(?:[4-9]|\d{2,})\s*\+?\s*years?\s+of\s+(?:relevant\s+|professional\s+)?experience\s+(?:is\s+)?required',body,re.I)
    if required_high and not intern:return
    # Require a substantive domain signal, not just a generic job title.
    title_areas=[k for k,p in AREAS.items() if re.search(p,title,re.I)]
    areas=[k for k,p in AREAS.items() if re.search(p,combined,re.I)]
    if not areas:return
    generic=re.search(r'\b(sales|accounting|payroll|recruiting|human resources|customer support|graphic design|retail|warehouse|software engineer|mechanical engineer|electrical engineer|manufacturing technician)\b',title,re.I)
    if generic and not title_areas:return
    dc=bool(re.search(DC,loc,re.I)); spring=intern and bool(re.search(SPRING,combined,re.I)) and not (re.search(SUMMER,title,re.I) and not re.search(SPRING,title,re.I))
    category='spring' if spring and dc else 'intern' if intern else 'entry'
    clearance=context(body,r'security clearance|\bclearance\b|\bTS/SCI\b|top secret|\bsecret clearance\b|\bQ clearance\b|\bL clearance\b')
    degree=context(body,r'bachelor|master[’\']?s|\bPh\.?D\.?|doctorate|graduate degree|undergraduate degree|currently enrolled|degree in|graduat(?:e|ion)\s+(?:date|between)')
    req=context(body,r'citizenship|U\.?S\.? citizen|work authorization|ITAR|graduation|Python|\bSQL\b|\bR programming\b|policy research|quantitative analysis|qualitative analysis|part.time|hours per week|full.time')
    salary=clean(pay) or snippets(body,r'[^.!?;]{0,40}\$\s*\d[\d,.]*(?:\s*[kK])?(?:\s*(?:–|—|-|to)\s*\$?\s*\d[\d,.]*)?[^.!?;]{0,45}')
    score=20+min(len(areas)*8,24)+min(len(title_areas)*14,28)+(16 if category=='spring' else 8 if intern else 5)
    skill_hits=[x for x,p in [('policy analysis',r'policy analysis|policy research|legislative'),('scientific background',r'biology|chemistry|biotech|scientific research|fusion'),('data analysis',r'\bpython\b|\bsql\b|quantitative|data analysis'),('defense technology',r'defense technology|acquisition|wargam|military operations|modeling and simulation')] if re.search(p,combined,re.I)]
    score+=min(12,4*len(skill_hits)); flags=[]
    if re.search(r'active.{0,40}clearance|current.{0,40}clearance|must possess.{0,50}clearance',clearance,re.I):score-=15;flags.append('Existing clearance mentioned; verify if mandatory')
    if re.search(r'Ph\.?D\.? (?:required|is required)|(?:must have|required).*doctorate',degree,re.I):score-=25;flags.append('Doctorate requirement may be a barrier')
    if category=='entry':flags.append('Check start date against graduation; not necessarily available for 2028')
    if spring and not dc:flags.append('Spring timing mentioned; outside confirmed DC area')
    if not loc:flags.append('Location unconfirmed')
    fit=('DC-area spring internship; ' if category=='spring' else 'Internship/fellowship; ' if intern else 'Potential early-career role; ')+ 'Relevant areas: '+', '.join(areas)+('. Background alignment: '+', '.join(skill_hits) if skill_hits else '')+('. '+'. '.join(flags) if flags else '')+'. Keyword screening only; verify eligibility.'
    return dict(title=title,company=company,location=loc or 'Not stated',salary=salary,clearance=clearance,degree=degree,requirements=' | '.join(x for x in [exp,req] if x!='Not stated') or 'Not stated — see posting',deadline='',updated=str(updated or '')[:10],focus=', '.join(areas),url=url,fit=fit,category=category,score=max(0,min(100,score)))

def main():
    sources=json.loads(Path('sources.json').read_text()); jobs=[]; successful=0
    for source in sources:
        try:
            rows=list(board_jobs(source)); matches=[j for row in rows if (j:=screen(source['company'],row))]
            jobs.extend(matches); successful+=1;print(f"{source['company']}: {len(matches)} matches / {len(rows)} postings")
        except Exception as e: print(f"FAILED {source['company']}: {e}")
    if not successful:raise RuntimeError('No feeds responded; existing jobs.json preserved')
    unique={j['url']:j for j in jobs}
