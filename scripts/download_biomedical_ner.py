"""Download and safely unpack the official SciSpacy BC5CDR disease/chemical NER model."""
from __future__ import annotations
import argparse, json, time, urllib.error, urllib.request, tarfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
URL='https://s3-us-west-2.amazonaws.com/ai2-s2-scispacy/releases/v0.5.4/en_ner_bc5cdr_md-0.5.4.tar.gz'
MODEL_DIR=ROOT/'models'/'en_ner_bc5cdr_md-0.5.4'
ARCHIVE=ROOT/'models'/'en_ner_bc5cdr_md-0.5.4.tar.gz'

def download():
 if MODEL_DIR.exists(): return
 ARCHIVE.parent.mkdir(parents=True,exist_ok=True)
 if not ARCHIVE.exists():
  for attempt in range(4):
   try:
    req=urllib.request.Request(URL,headers={'User-Agent':'GraphRAG coursework biomedical NER model setup'})
    with urllib.request.urlopen(req,timeout=120) as response, ARCHIVE.open('wb') as out:
     while block:=response.read(1024*1024): out.write(block)
    break
   except (urllib.error.URLError,TimeoutError):
    if ARCHIVE.exists(): ARCHIVE.unlink()
    if attempt==3: raise
    time.sleep(2**attempt)
 MODEL_DIR.parent.mkdir(parents=True,exist_ok=True)
 with tarfile.open(ARCHIVE,'r:gz') as archive:
  root=MODEL_DIR.parent.resolve()
  safe=[]
  for member in archive.getmembers():
   destination=(MODEL_DIR.parent/member.name).resolve()
   if destination!=root and root not in destination.parents: raise ValueError('Unsafe path in model archive')
   safe.append(member)
  archive.extractall(MODEL_DIR.parent,members=safe)
 model_path=MODEL_DIR/'en_ner_bc5cdr_md'/'en_ner_bc5cdr_md-0.5.4'
 if not model_path.is_dir(): raise RuntimeError('Expected model directory missing after extraction')
 import spacy
 nlp=spacy.load(str(model_path))
 labels=list(nlp.get_pipe('ner').labels)
 if not {'DISEASE','CHEMICAL'}.issubset(labels): raise RuntimeError(f'Unexpected BC5CDR labels: {labels}')
 report={'model':'SciSpacy en_ner_bc5cdr_md','version':'0.5.4','source':URL,'labels':labels,'path':str(model_path.relative_to(ROOT)),'archive_bytes':ARCHIVE.stat().st_size}
 (ROOT/'reports/compliance/biomedical_ner_model.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(report,indent=2))
if __name__=='__main__': download()
