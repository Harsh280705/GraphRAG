"""Incrementally add only BC5CDR-supported disease and chemical mentions."""
from __future__ import annotations
import collections,json,sys
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent; sys.path.insert(0,str(ROOT))
from src.graph.entity_extractor import EntityExtractor
from src.graph.neo4j_manager import Neo4jManager

def main():
 import argparse
 p=argparse.ArgumentParser(); p.add_argument('--chunks',required=True); p.add_argument('--batch-size',type=int,default=500); a=p.parse_args()
 path=Path(a.chunks); path=path if path.is_absolute() else ROOT/path
 if not path.is_file(): raise FileNotFoundError(path)
 chunks=[]
 with path.open(encoding='utf-8') as f:
  for line in f:
   if line.strip(): chunks.append(json.loads(line))
 extractor=EntityExtractor(); counts=collections.Counter(); entities=collections.defaultdict(set); mentions=[]
 for row in extractor.extract_from_chunks(chunks):
  if row['entity_type'] not in {'DISEASE','CHEMICAL'}: continue
  mentions.append(row); counts[row['entity_type']]+=1; entities[row['entity_type']].add(row['normalized_name'])
 manager=Neo4jManager.from_settings()
 try:
  if not manager.is_available(): raise RuntimeError('Neo4j is not reachable')
  with manager.session() as session:
   written=0
   for start in range(0,len(mentions),a.batch_size): written+=manager.write_mentions(session,mentions[start:start+a.batch_size])
   stats=manager.get_statistics(session)
 finally: manager.close()
 report={'generated_at':datetime.now(timezone.utc).isoformat(),'model':'SciSpacy en_ner_bc5cdr_md 0.5.4','source_chunks':len(chunks),'typed_mention_rows':len(mentions),'entity_type_mention_rows':dict(counts),'unique_normalized_entities_by_type':{k:len(v) for k,v in entities.items()},'neo4j_write_calls_result':written,'neo4j_statistics':stats,'note':'Only actual DISEASE and CHEMICAL predictions were inserted; other SciSpacy mentions retain generic ENTITY classification.'}
 out=ROOT/'reports/compliance/biomedical_entity_enrichment.json'; out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8'); print(json.dumps(report,indent=2))
if __name__=='__main__': main()
