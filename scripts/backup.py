"""Backup consistente do SQLite e de todos os originais por ele referenciados.
Uso: python scripts/backup.py /tmp/backup-painel.zip
"""
import hashlib,json,os,sqlite3,sys,tempfile,zipfile
from datetime import datetime,timezone
from pathlib import Path
root=Path(os.getenv('DATA_DIR',str(Path(__file__).resolve().parent.parent/'data')))
target=Path(sys.argv[1] if len(sys.argv)>1 else 'backup-painel-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')+'.zip').resolve()
if target.exists():raise SystemExit('O destino já existe. Escolha outro nome para preservar o backup anterior.')
if not (root/'painel.sqlite3').exists():raise SystemExit('Banco de dados não encontrado.')
target.parent.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory() as td:
    snapshot=Path(td)/'painel.sqlite3'
    with sqlite3.connect(root/'painel.sqlite3') as src,sqlite3.connect(snapshot) as dst:src.backup(dst)
    manifest=[]
    with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED) as z,sqlite3.connect(snapshot) as db:
        z.write(snapshot,'painel.sqlite3')
        for stored,sha in db.execute('SELECT stored_name,sha256 FROM attachments'):
            file=root/'uploads'/stored
            if not file.is_file():raise SystemExit('Evidência ausente: '+stored)
            with file.open('rb') as stream:actual=hashlib.file_digest(stream,'sha256').hexdigest()
            if actual!=sha:raise SystemExit('Evidência divergente: '+stored)
            z.write(file,'uploads/'+stored);manifest.append({'file':stored,'sha256':sha})
        z.writestr('manifesto.json',json.dumps({'generated_at':datetime.now(timezone.utc).isoformat(),'files':manifest},indent=2))
print(str(target))
