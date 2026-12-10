"""Full-corpus chunk statistics and explicitly sampled embedding visualization."""
from __future__ import annotations
import collections,json,random,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent; sys.path.insert(0,str(ROOT))

def read_jsonl(path):
 return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
def main():
 import argparse
 p=argparse.ArgumentParser(); p.add_argument('--prefix',default='pubmed_verified'); p.add_argument('--sample-per-stratum',type=int,default=200); a=p.parse_args()
 files={name:ROOT/'data/chunks'/f'{a.prefix}_{name}_chunks.jsonl' for name in ('fixed','sentence','semantic')}
 rows={name:read_jsonl(path) for name,path in files.items()}
 stats={'source':'full corpus chunk files','visualization_sample':None,'strategies':{}}
 for name,chunks in rows.items():
  per_article=collections.Counter(str(c['article_id']) for c in chunks)
  tokens=[int(c.get('token_count') or 0) for c in chunks]
  stats['strategies'][name]={'chunks':len(chunks),'articles':len(per_article),'tokens':{'min':min(tokens,default=0),'max':max(tokens,default=0),'mean':sum(tokens)/len(tokens) if tokens else 0},'chunks_per_article':{'min':min(per_article.values(),default=0),'max':max(per_article.values(),default=0),'mean':sum(per_article.values())/len(per_article) if per_article else 0}}
 if not all(files[n].is_file() for n in files): raise FileNotFoundError('Missing expected chunk file')
 semantic=rows['semantic']; by_article=collections.defaultdict(list)
 for c in semantic: by_article[str(c['article_id'])].append(c)
 ordered=sorted(by_article.items(),key=lambda p:(len(p[1]),p[0])); bins=[ordered[i*len(ordered)//4:(i+1)*len(ordered)//4] for i in range(4)]
 rng=random.Random(42); sample=[]
 for group in bins:
  chosen=group if len(group)<=a.sample_per_stratum else rng.sample(group,a.sample_per_stratum)
  for _,chunks in chosen: sample.append(rng.choice(chunks))
 stats['visualization_sample']={'method':'seed 42; split articles into four strata by semantic chunk count; sample up to configured number of articles per stratum and one random chunk/article','seed':42,'sample_per_stratum':a.sample_per_stratum,'selected_articles':len(sample),'selected_chunks':len(sample),'total_semantic_chunks':len(semantic)}
 output=ROOT/'reports/comparisons'; output.mkdir(parents=True,exist_ok=True)
 (output/f'{a.prefix}_chunk_statistics.json').write_text(json.dumps(stats,indent=2)+'\n',encoding='utf-8')
 import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
 fig,ax=plt.subplots(figsize=(9,5))
 for name,chunks in rows.items(): ax.hist([int(c.get('token_count') or 0) for c in chunks],bins=range(0,102,2),alpha=.45,label=name)
 ax.set(xlabel='Tokens per chunk (model tokenizer)',ylabel='Full-corpus chunk count',title='Full-corpus chunk size distributions'); ax.legend(); fig.tight_layout(); fig.savefig(output/f'{a.prefix}_chunk_sizes.png',dpi=150); plt.close(fig)
 clusters=collections.Counter(str(c.get('cluster_id')) for c in semantic)
 fig,ax=plt.subplots(figsize=(9,5)); ax.hist(list(clusters.values()),bins=40); ax.set(xlabel='Chunks per global semantic cluster',ylabel='Cluster count',title='Full-corpus semantic cluster sizes'); fig.tight_layout(); fig.savefig(output/f'{a.prefix}_cluster_sizes.png',dpi=150); plt.close(fig)
 from src.embeddings.embedding_manager import EmbeddingManager
 manager=EmbeddingManager.from_defaults(); vectors=manager.encode([c['text'] for c in sample],normalize_embeddings=True)
 import numpy as np
 from sklearn.manifold import TSNE
 matrix=np.asarray(vectors,dtype=float); coords=TSNE(n_components=2,perplexity=min(30,max(2,len(sample)-1)),random_state=42,init='pca',learning_rate='auto').fit_transform(matrix)
 import plotly.express as px
 import pandas as pd
 frame=pd.DataFrame({'x':coords[:,0],'y':coords[:,1],'article_id':[str(c['article_id']) for c in sample],'chunk_id':[str(c['chunk_id']) for c in sample],'global_cluster_id':[str(c.get('cluster_id')) for c in sample],'local_cluster_id':[c.get('local_cluster_id') for c in sample]})
 fig=px.scatter(frame,x='x',y='y',color='local_cluster_id',hover_data=['article_id','chunk_id','global_cluster_id'],title=f'Semantic chunk embeddings — stratified sample ({len(sample)} / {len(semantic)} chunks; seed 42)')
 fig.write_html(output/f'{a.prefix}_semantic_embedding_sample.html',include_plotlyjs='cdn')
 print(json.dumps(stats,indent=2))
if __name__=='__main__': main()
