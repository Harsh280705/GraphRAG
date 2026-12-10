"""Acquire a deterministic PubMed abstract corpus while retaining the exact PubMedQA set."""
from __future__ import annotations
import json, random, time, urllib.parse, urllib.request, urllib.error, datetime
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from scripts.prepare_pubmedqa_corpus import fetch_pubmed_articles, normalize_pmid
BASE='https://eutils.ncbi.nlm.nih.gov/entrez/eutils'
SEED=42
TARGET=5000
QUERY='hasabstract[filter] AND 2010:2025[dp]'

def request_json(url, retries=4):
    for attempt in range(retries):
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'GraphRAG scientific literature coursework; contact via project owner'})
            with urllib.request.urlopen(req,timeout=45) as resp: return json.loads(resp.read())
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            if attempt+1==retries: raise
            time.sleep(2**attempt)

def search_pmids():
    params={'db':'pubmed','term':QUERY,'retmax':'10000','retstart':'0','retmode':'json','sort':'pub date'}
    u=BASE+'/esearch.fcgi?'+urllib.parse.urlencode(params)
    result=request_json(u)['esearchresult']
    ids=list(dict.fromkeys('PMID:'+str(int(x)) for x in result.get('idlist',[]) if str(x).isdigit() and int(x)>0))
    if len(ids)<TARGET: raise RuntimeError(f'NCBI returned only {len(ids)} candidate PMIDs')
    return ids, int(result['count'])

def load_required_pmids():
    p=ROOT/'data/processed/pubmedqa_matched_by_pubid_200.json'
    questions=json.loads(p.read_text(encoding='utf-8'))
    ids=list(dict.fromkeys(normalize_pmid(q.get('pubid') or q.get('article_id')) for q in questions))
    ids=[x for x in ids if x]
    if len(ids)!=200: raise RuntimeError(f'Expected 200 exact benchmark PMIDs, found {len(ids)}')
    return ids

def main():
    raw=ROOT/'data/raw/pubmed_5000_verified.json'; processed=ROOT/'data/processed/pubmed_5000_verified.json'
    if raw.exists() or processed.exists(): raise FileExistsError('Verified corpus output exists; refusing overwrite.')
    candidates,total=search_pmids(); required=load_required_pmids()
    rng=random.Random(SEED); additional=[x for x in candidates if x not in set(required)]; rng.shuffle(additional)
    queue=required+additional
    articles={}; requested=0; batch_size=100
    for start in range(0,len(queue),batch_size):
        batch=queue[start:start+batch_size]; requested += len(batch)
        articles.update(fetch_pubmed_articles(batch,batch_size=len(batch),delay_seconds=0.34))
        if len(articles)>=TARGET and set(required).issubset(articles): break
    if len(articles)<TARGET:
        raise RuntimeError(f'Only {len(articles)} valid abstracts fetched from {requested} candidate IDs; no final corpus written')
    selected=[articles[x] for x in required]
    remaining=[articles[x] for x in articles if x not in set(required)]
    rng.shuffle(remaining); selected += remaining[:TARGET-len(selected)]
    now=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    for row in selected:
        row['pmid']=row['article_id'].removeprefix('PMID:')
        row['source']='NCBI PubMed E-utilities'
        row['retrieval_timestamp']=now
    if len({x['pmid'] for x in selected})!=TARGET or any(not x['abstract'].strip() for x in selected):
        raise RuntimeError('Final corpus failed uniqueness or nonempty abstract validation')
    raw.parent.mkdir(parents=True,exist_ok=True); processed.parent.mkdir(parents=True,exist_ok=True)
    for path in (raw,processed):
        tmp=path.with_suffix(path.suffix+'.tmp'); tmp.write_text(json.dumps(selected,ensure_ascii=False,indent=2)+'\n',encoding='utf-8'); tmp.replace(path)
    report={'source':'NCBI PubMed E-utilities','query':QUERY,'seed':SEED,'selection':'200 required exact PubMedQA PMIDs followed by seeded shuffle of ESearch PMIDs; EFetch records accepted only when PMID and abstract parse successfully','candidate_count':total,'candidate_ids_returned':len(candidates),'fetch_ids_attempted':requested,'valid_unique_articles':len(selected),'benchmark_pmids_included':len(required),'retrieval_timestamp':now,'missing_title_count':sum(not a['title'] for a in selected),'missing_pub_date_count':sum(not a['pub_date'] for a in selected),'outputs':[str(raw.relative_to(ROOT)),str(processed.relative_to(ROOT))]}
    rp=ROOT/'reports/compliance/pubmed_5000_provenance.json'; rp.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))
if __name__=='__main__': main()
