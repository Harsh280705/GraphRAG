"""Audit semantic chunk coverage against source sentence positions."""
from __future__ import annotations
import argparse, collections, json, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from src.ingestion.chunker import _split_sentences, count_tokens

def load_json(path):
    data=json.loads(path.read_text(encoding='utf-8'))
    return data.get('articles',data.get('data',[])) if isinstance(data,dict) else data

def main():
    p=argparse.ArgumentParser(); p.add_argument('--articles',required=True); p.add_argument('--chunks',required=True); p.add_argument('--output',required=True); a=p.parse_args()
    article_path=Path(a.articles); chunk_path=Path(a.chunks)
    if not article_path.is_absolute(): article_path=ROOT/article_path
    if not chunk_path.is_absolute(): chunk_path=ROOT/chunk_path
    articles=load_json(article_path); by_id={str(x['article_id']):_split_sentences(str(x.get('abstract') or '')) for x in articles}
    rows=collections.defaultdict(list)
    for line in chunk_path.read_text(encoding='utf-8').splitlines():
        if line.strip():
            chunk=json.loads(line); rows[str(chunk.get('article_id') or '')].append(chunk)
    report={'articles':len(by_id),'chunks':sum(map(len,rows.values())),'article_coverage':len(set(by_id)&set(rows)),'unique_chunk_ids':True,'missing_sentences':[],'duplicate_sentence_assignments':[],'reordered_articles':[],'invalid_indices':[],'cluster_distribution':{},'overlong_source_sentences':[]}
    all_ids=[]; cluster_counts=collections.Counter(); chunks_per_article=[]
    for article_id,sentences in by_id.items():
        chunks=rows.get(article_id,[]); chunks_per_article.append(len(chunks))
        indices=[]
        for chunk in chunks:
            all_ids.append(chunk.get('chunk_id'))
            cluster=chunk.get('cluster_id')
            if cluster is not None: cluster_counts[str(cluster)]+=1
            refs=chunk.get('source_sentence_indices') or []
            indices.extend(int(i) for i in refs)
            if int(chunk.get('token_count') or 0)>100: report['invalid_indices'].append({'article_id':article_id,'chunk_id':chunk.get('chunk_id'),'reason':'chunk exceeds 100 tokens'})
        bad=[i for i in indices if i<0 or i>=len(sentences)]
        if bad: report['invalid_indices'].append({'article_id':article_id,'indices':bad})
        valid=[i for i in indices if 0<=i<len(sentences)]
        counts=collections.Counter(valid)
        missing=[i for i in range(len(sentences)) if counts[i]==0]
        if missing: report['missing_sentences'].append({'article_id':article_id,'indices':missing})
        unique_order=list(dict.fromkeys(valid))
        if unique_order!=list(range(len(sentences))): report['reordered_articles'].append(article_id)
        long_ids={i for i,s in enumerate(sentences) if count_tokens(s)>100}
        invalid_dups=[i for i,n in counts.items() if n>1 and i not in long_ids]
        if invalid_dups: report['duplicate_sentence_assignments'].append({'article_id':article_id,'indices':invalid_dups})
        for i in long_ids:
            if counts[i]<2: report['overlong_source_sentences'].append({'article_id':article_id,'index':i,'tokens':count_tokens(sentences[i]),'split_across_chunks':False})
    report['unique_chunk_ids']=len(all_ids)==len(set(all_ids))
    report['cluster_distribution']={'clusters':len(cluster_counts),'chunks_per_cluster':dict(cluster_counts.most_common())}
    report['chunks_per_article']={'min':min(chunks_per_article,default=0),'max':max(chunks_per_article,default=0),'mean':sum(chunks_per_article)/len(chunks_per_article) if chunks_per_article else 0}
    report['passed']=not any([report['missing_sentences'],report['duplicate_sentence_assignments'],report['reordered_articles'],report['invalid_indices'],report['overlong_source_sentences']]) and report['unique_chunk_ids']
    output=Path(a.output); output=output if output.is_absolute() else ROOT/output; output.parent.mkdir(parents=True,exist_ok=True); output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in {'cluster_distribution','missing_sentences','duplicate_sentence_assignments','reordered_articles','invalid_indices','overlong_source_sentences'}},indent=2))
    if not report['passed']: raise SystemExit(1)
if __name__=='__main__': main()
