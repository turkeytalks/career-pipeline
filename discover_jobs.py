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
    result=sorted(unique.values(),key=lambda j:(j['category']=='spring',j['score'],j['updated']),reverse=True)
    Path('jobs.json.tmp').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');Path('jobs.json.tmp').replace('jobs.json')
    print(f'{len(result)} matching jobs; {successful}/{len(sources)} boards responded at {datetime.now(timezone.utc).isoformat()}')

if __name__=='__main__':main()
