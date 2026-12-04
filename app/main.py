from __future__ import annotations

import asyncio
import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import tempfile
import threading
import time
import unicodedata
import uuid
import warnings
import zipfile
from contextlib import contextmanager, asynccontextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Annotated
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Form, File, UploadFile, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask
from PIL import Image, UnidentifiedImageError

BASE = Path(__file__).resolve().parent.parent
DATA = Path(os.getenv('DATA_DIR', str(BASE / 'data'))).resolve()
UPLOADS = DATA / 'uploads'
EXPORTS = DATA / 'exports'
DB_PATH = DATA / 'painel.sqlite3'
PLAN = json.loads((BASE / 'app/plan.json').read_text())
ACTIVITIES = {a['id']: a for a in PLAN['activities']}
DEPARTMENTS = {d['id']: d for d in PLAN['departments']}
STATUS = ['Em andamento', 'Concluída', 'Com impedimento']
SCENARIOS = {'comum': 'Comum aos dois cenários', 'catadores': 'Cenário A — Catadores', 'limpeza': 'Cenário B — Limpeza urbana'}
MAX_FILE = max(1, min(int(os.getenv('MAX_UPLOAD_MB', '20')), 100)) * 1024 * 1024
MAX_FILES = 10
MAX_TOTAL = MAX_FILE * MAX_FILES + 1024 * 1024
WRITE_LOCK = threading.RLock()
Image.MAX_IMAGE_PIXELS = 40_000_000


def now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


@contextmanager
def database():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def initialize():
    DATA.mkdir(parents=True, exist_ok=True)
    UPLOADS.mkdir(parents=True, exist_ok=True)
    EXPORTS.mkdir(parents=True, exist_ok=True)
    with database() as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.execute('PRAGMA busy_timeout=30000')
        c.executescript('''
        CREATE TABLE IF NOT EXISTS records (
            id TEXT PRIMARY KEY,
            seq INTEGER UNIQUE NOT NULL,
            activity_id TEXT NOT NULL,
            cycle INTEGER NOT NULL,
            department TEXT NOT NULL,
            responsible TEXT NOT NULL,
            activity_date TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            status TEXT NOT NULL,
            scenario TEXT NOT NULL,
            deliverable_index INTEGER,
            created_at TEXT NOT NULL,
            idempotency_key TEXT UNIQUE NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_records_filters ON records(cycle, department, activity_date);
        CREATE INDEX IF NOT EXISTS idx_records_activity ON records(activity_id, seq DESC);
        CREATE TABLE IF NOT EXISTS attachments (
            id TEXT PRIMARY KEY,
            record_id TEXT NOT NULL REFERENCES records(id),
            original_name TEXT NOT NULL,
            stored_name TEXT UNIQUE NOT NULL,
            size INTEGER NOT NULL,
            mime TEXT NOT NULL,
            sha256 TEXT NOT NULL,
            is_image INTEGER NOT NULL
        );
        PRAGMA user_version=1;
        ''')


@asynccontextmanager
async def lifespan(app):
    initialize()
    yield


app = FastAPI(title='Coleta Certa — Araripina', docs_url=None, redoc_url=None,
              openapi_url=None, lifespan=lifespan, max_body_size=MAX_TOTAL)
app.mount('/assets', StaticFiles(directory=BASE / 'web/assets'), name='assets')


@app.middleware('http')
async def headers_and_origin(request: Request, call_next):
    # No authentication by design; disallow cross-origin writes through a browser.
    if request.method not in {'GET', 'HEAD', 'OPTIONS'}:
        origin = request.headers.get('origin')
        if origin:
            expected = {request.headers.get('host', '')}
            external = os.getenv('PUBLIC_ORIGIN', '').strip()
            if external:
                expected.add(urlparse(external).netloc)
            if urlparse(origin).netloc not in expected:
                return JSONResponse({'detail': 'Origem da solicitação não permitida.'}, status_code=403)
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'same-origin'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; style-src-attr 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
    if request.url.path.startswith('/api'):
        response.headers['Cache-Control'] = 'no-store'
    return response


@app.exception_handler(sqlite3.Error)
async def db_error(request, exc):
    return JSONResponse({'detail': 'Não foi possível acessar os dados. Tente novamente.'}, status_code=503)


@app.exception_handler(Exception)
async def unexpected(request, exc):
    import logging
    logging.getLogger('uvicorn.error').exception('Falha no painel', exc_info=exc)
    return JSONResponse({'detail': 'Não foi possível concluir a operação. Tente novamente.'}, status_code=500)


@app.get('/')
def home():
    return FileResponse(BASE / 'web/index.html')


@app.get('/app.js')
def js():
    return FileResponse(BASE / 'web/app.js', media_type='application/javascript')


@app.get('/style.css')
def css():
    return FileResponse(BASE / 'web/style.css', media_type='text/css')


@app.get('/health')
def health():
    with database() as c:
        c.execute('SELECT 1').fetchone()
    return {'status': 'ok'}


@app.get('/api/plan')
def plan():
    return {**PLAN, 'max_upload_mb': MAX_FILE // (1024*1024), 'max_files': MAX_FILES,
            'today': datetime.now(ZoneInfo('America/Sao_Paulo')).date().isoformat()}


def clean_text(value, label, minimum, maximum):
    value = unicodedata.normalize('NFC', value.strip())
    if not minimum <= len(value) <= maximum:
        raise HTTPException(422, f'{label}: informe entre {minimum} e {maximum} caracteres.')
    if any(ord(ch) < 32 and ch not in '\n\t\r' for ch in value):
        raise HTTPException(422, f'{label}: há caracteres não permitidos.')
    return value


def safe_name(name):
    name = name.replace('\\', '/').split('/')[-1]
    name = re.sub(r'[\x00-\x1f\x7f]', '', name).strip().strip('.')
    return name[:180] or 'arquivo'


def inspect_upload(path: Path, name: str):
    ext = Path(name).suffix.lower()
    if ext in {'.jpg', '.jpeg', '.png', '.webp'}:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('error', Image.DecompressionBombWarning)
                with Image.open(path) as img:
                    fmt = img.format
                    img.verify()
                    if fmt not in {'JPEG', 'PNG', 'WEBP'}:
                        raise ValueError('format')
            return {'JPEG': 'image/jpeg', 'PNG': 'image/png', 'WEBP': 'image/webp'}[fmt], True
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
            raise HTTPException(422, f'Imagem inválida ou muito grande: {name}.')
    with path.open('rb') as stream:
        first = stream.read(16)
    if ext == '.pdf' and first.startswith(b'%PDF-'):
        return 'application/pdf', False
    if ext in {'.docx', '.xlsx', '.pptx', '.odt', '.ods'}:
        try:
            with zipfile.ZipFile(path) as z:
                names = set(z.namelist())
                if len(names) > 20_000 or sum(i.file_size for i in z.infolist()) > 200 * 1024 * 1024:
                    raise ValueError('too big')
                valid = {
                    '.docx': '[Content_Types].xml' in names and 'word/document.xml' in names,
                    '.xlsx': '[Content_Types].xml' in names and 'xl/workbook.xml' in names,
                    '.pptx': '[Content_Types].xml' in names and 'ppt/presentation.xml' in names,
                    '.odt': 'content.xml' in names and 'mimetype' in names,
                    '.ods': 'content.xml' in names and 'mimetype' in names,
                }[ext]
                if not valid:
                    raise ValueError('invalid')
        except (zipfile.BadZipFile, OSError, ValueError):
            raise HTTPException(422, f'Documento inválido: {name}.')
        return {'.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
                '.odt': 'application/vnd.oasis.opendocument.text', '.ods': 'application/vnd.oasis.opendocument.spreadsheet'}[ext], False
    if ext == '.csv':
        try:
            sample = path.read_bytes().decode('utf-8-sig')
            if '\x00' in sample:
                raise ValueError()
        except (UnicodeError, ValueError):
            raise HTTPException(422, f'Envie o CSV em UTF-8: {name}.')
        return 'text/csv', False
    raise HTTPException(422, 'Formato não permitido. Use JPG, PNG, WEBP, PDF, DOCX, XLSX, PPTX, ODT, ODS ou CSV.')


def enrich(rows, conn):
    output = []
    for row in rows:
        r = dict(row)
        r.pop('idempotency_key', None)
        r['attachments'] = []
        for f in conn.execute('SELECT * FROM attachments WHERE record_id=? ORDER BY rowid', (r['id'],)):
            entry = dict(f)
            entry.pop('stored_name', None)
            entry['url'] = f"/api/files/{entry['id']}"
            entry['preview_url'] = f"/api/files/{entry['id']}/preview" if entry['is_image'] else None
            r['attachments'].append(entry)
        output.append(r)
    return output


def validate_filters(cycle=None, department=None, activity_id=None, start=None, end=None, scenario=None):
    if cycle is not None and cycle not in {1,2,3,4}:
        raise HTTPException(422, 'Ciclo inválido.')
    if department and department not in DEPARTMENTS:
        raise HTTPException(422, 'Área inválida.')
    if activity_id and activity_id not in ACTIVITIES:
        raise HTTPException(422, 'Atividade inválida.')
    if scenario and scenario not in SCENARIOS:
        raise HTTPException(422, 'Cenário inválido.')
    for v in [start, end]:
        if v:
            try: date.fromisoformat(v)
            except ValueError: raise HTTPException(422, 'Data inválida.')
    if start and end and start > end:
        raise HTTPException(422, 'A data inicial deve ser anterior à final.')
    return {'cycle':cycle, 'department':department, 'activity_id':activity_id, 'start':start, 'end':end, 'scenario':scenario}


def select_records(filters):
    where=[]; args=[]
    for key in ['cycle','department','activity_id','scenario']:
        if filters.get(key) is not None:
            where.append(f'{key}=?');args.append(filters[key])
    for key, op in [('start','>='),('end','<=')]:
        if filters.get(key):where.append(f'activity_date{op}?');args.append(filters[key])
    sql='SELECT * FROM records'+(' WHERE '+' AND '.join(where) if where else '')+' ORDER BY seq DESC'
    with database() as c:
        return enrich(c.execute(sql,args).fetchall(),c)


@app.get('/api/records')
def records(cycle: int | None=None, department: str | None=None, activity_id: str | None=None,
            start: str | None=None, end: str | None=None, scenario: str | None=None):
    return {'records':select_records(validate_filters(cycle,department,activity_id,start,end,scenario))}


@app.get('/api/activities')
def activities():
    with database() as c:
        counts={r['activity_id']:r['n'] for r in c.execute('SELECT activity_id,COUNT(*) n FROM records GROUP BY activity_id')}
        files={r['activity_id']:r['n'] for r in c.execute('SELECT r.activity_id,COUNT(*) n FROM records r JOIN attachments a ON a.record_id=r.id GROUP BY r.activity_id')}
        latest={r['activity_id']:dict(r) for r in c.execute('SELECT activity_id,status,created_at,responsible FROM records WHERE seq IN (SELECT MAX(seq) FROM records GROUP BY activity_id)')}
    return {'activities':[{**a,'status':latest.get(a['id'],{}).get('status','Não iniciada'),
                           'record_count':counts.get(a['id'],0),'file_count':files.get(a['id'],0),
                           'last_update':latest.get(a['id'])} for a in PLAN['activities']]}


@app.post('/api/records', status_code=201)
async def create_record(
    activity_id: Annotated[str, Form(max_length=50)],
    responsible: Annotated[str, Form(max_length=120)],
    activity_date: Annotated[str, Form(max_length=10)],
    title: Annotated[str, Form(max_length=180)],
    description: Annotated[str, Form(max_length=12000)],
    status: Annotated[str, Form(max_length=30)],
    idempotency_key: Annotated[str, Form(max_length=80)],
    scenario: Annotated[str, Form(max_length=20)]='comum',
    deliverable_index: Annotated[int | None, Form()]=None,
    files: list[UploadFile] = File(default=[]),
):
    if activity_id not in ACTIVITIES:
        raise HTTPException(422,'Atividade inválida.')
    a=ACTIVITIES[activity_id]
    responsible=clean_text(responsible,'Nome do responsável',2,120)
    title=clean_text(title,'Título',3,180)
    description=clean_text(description,'Descrição',5,12000)
    try: date.fromisoformat(activity_date)
    except ValueError: raise HTTPException(422,'Data da atividade inválida.')
    if status not in STATUS or scenario not in SCENARIOS:
        raise HTTPException(422,'Situação ou cenário inválido.')
    if deliverable_index is not None and not 0<=deliverable_index<len(a['deliverables']):
        raise HTTPException(422,'Entrega vinculada inválida.')
    try: uuid.UUID(idempotency_key)
    except ValueError: raise HTTPException(422,'Identificador do registro inválido. Atualize a página.')
    if len(files)>MAX_FILES:
        raise HTTPException(422,f'Envie até {MAX_FILES} arquivos por registro.')
    with database() as c:
        existing=c.execute('SELECT * FROM records WHERE idempotency_key=?',(idempotency_key,)).fetchone()
        if existing:return enrich([existing],c)[0]
    staged=[]; record_id=str(uuid.uuid4()); committed=False
    try:
        for f in files:
            if not f.filename: continue
            filename=safe_name(f.filename)
            fd,tmp=tempfile.mkstemp(prefix='upload-',dir=UPLOADS)
            temp_path=Path(tmp)
            staged.append({'temp':temp_path})
            size=0; sha=hashlib.sha256()
            with os.fdopen(fd,'wb') as target:
                while chunk:=await f.read(1024*1024):
                    size+=len(chunk)
                    if size>MAX_FILE:raise HTTPException(413,f'{filename} ultrapassa {MAX_FILE//1024//1024} MB.')
                    sha.update(chunk);target.write(chunk)
            if not size:raise HTTPException(422,f'Arquivo vazio: {filename}.')
            mime,is_image=inspect_upload(temp_path,filename)
            attachment_id=str(uuid.uuid4());stored=attachment_id+Path(filename).suffix.lower()
            staged[-1].update(id=attachment_id,original_name=filename,stored_name=stored,size=size,mime=mime,sha256=sha.hexdigest(),is_image=int(is_image))
        with WRITE_LOCK, database() as c:
            c.execute('BEGIN IMMEDIATE')
            existing=c.execute('SELECT * FROM records WHERE idempotency_key=?',(idempotency_key,)).fetchone()
            if existing:return enrich([existing],c)[0]
            seq=c.execute('SELECT COALESCE(MAX(seq),0)+1 FROM records').fetchone()[0]
            c.execute('INSERT INTO records VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                      (record_id,seq,activity_id,a['cycle'],a['department'],responsible,activity_date,title,description,status,scenario,deliverable_index,now(),idempotency_key))
            for f in staged:
                target=UPLOADS/f['stored_name'];os.replace(f['temp'],target);f['final']=target
                c.execute('INSERT INTO attachments VALUES (?,?,?,?,?,?,?,?)',(f['id'],record_id,f['original_name'],f['stored_name'],f['size'],f['mime'],f['sha256'],f['is_image']))
            result=enrich([c.execute('SELECT * FROM records WHERE id=?',(record_id,)).fetchone()],c)[0]
        committed=True
        return result
    finally:
        for f in staged:
            f['temp'].unlink(missing_ok=True)
            if not committed and f.get('final'):f['final'].unlink(missing_ok=True)
        for f in files:await f.close()


@app.get('/api/files/{file_id}')
def get_file(file_id: str):
    with database() as c:
        f=c.execute('SELECT * FROM attachments WHERE id=?',(file_id,)).fetchone()
    if not f or not (UPLOADS/f['stored_name']).is_file():raise HTTPException(404,'Arquivo não encontrado.')
    return FileResponse(UPLOADS/f['stored_name'],media_type=f['mime'],filename=f['original_name'],content_disposition_type='attachment')


@app.get('/api/files/{file_id}/preview')
def preview(file_id: str):
    with database() as c:
        f=c.execute('SELECT * FROM attachments WHERE id=?',(file_id,)).fetchone()
    if not f or not f['is_image']:raise HTTPException(404,'Imagem não encontrada.')
    try:
        from PIL import ImageOps
        with Image.open(UPLOADS/f['stored_name']) as im:
            im=ImageOps.exif_transpose(im);im.thumbnail((1400,1400));im=im.convert('RGB')
            out=io.BytesIO();im.save(out,format='JPEG',quality=85);out.seek(0)
        return StreamingResponse(out,media_type='image/jpeg',headers={'Cache-Control':'private, max-age=3600'})
    except (OSError,ValueError):raise HTTPException(404,'Prévia indisponível.')


def csv_bytes(rows):
    out=io.StringIO(newline='');w=csv.writer(out,delimiter=';')
    w.writerow(['ID','Ciclo','Área','Atividade','Entrega vinculada','Responsável informado','Data da atividade','Data do registro (UTC)','Título','Descrição','Situação','Cenário','Arquivos'])
    def safe(x):
        text=str(x)
        return "'"+text if text.lstrip().startswith(('=','+','-','@','\t','\r')) else text
    for r in rows:
        a=ACTIVITIES[r['activity_id']]
        fields=[r['id'],r['cycle'],DEPARTMENTS[r['department']]['name'],a['title'],
                a['deliverables'][r['deliverable_index']] if r['deliverable_index'] is not None else 'Registro geral da atividade',
                r['responsible'],r['activity_date'],r['created_at'],r['title'],r['description'],r['status'],SCENARIOS[r['scenario']],
                ' | '.join(f['original_name'] for f in r['attachments'])]
        w.writerow([safe(x) for x in fields])
    return ('\ufeff'+out.getvalue()).encode('utf-8')


@app.get('/api/report.pdf')
def report(cycle: int | None=None, department: str | None=None, activity_id: str | None=None,
           start: str | None=None, end: str | None=None, scenario: str | None=None):
    from .reporting import make_report
    filters=validate_filters(cycle,department,activity_id,start,end,scenario)
    content=make_report(PLAN,select_records(filters),filters,UPLOADS)
    return StreamingResponse(io.BytesIO(content),media_type='application/pdf',headers={'Content-Disposition':'attachment; filename="relatorio-atividades-araripina.pdf"'})


@app.get('/api/records.csv')
def export_csv(cycle: int | None=None, department: str | None=None, activity_id: str | None=None,
               start: str | None=None, end: str | None=None, scenario: str | None=None):
    rows=select_records(validate_filters(cycle,department,activity_id,start,end,scenario))
    return StreamingResponse(io.BytesIO(csv_bytes(rows)),media_type='text/csv; charset=utf-8',headers={'Content-Disposition':'attachment; filename="atividades-araripina.csv"'})


@app.get('/api/evidencias.zip')
def export_zip(cycle: int | None=None, department: str | None=None, activity_id: str | None=None,
               start: str | None=None, end: str | None=None, scenario: str | None=None):
    from .reporting import make_report
    filters=validate_filters(cycle,department,activity_id,start,end,scenario);rows=select_records(filters)
    fd,tmp=tempfile.mkstemp(suffix='.zip',dir=EXPORTS);os.close(fd)
    try:
        with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z, database() as c:
            z.writestr('relatorio.pdf',make_report(PLAN,rows,filters,UPLOADS))
            z.writestr('atividades.csv',csv_bytes(rows))
            z.writestr('registros.json',json.dumps({'generated_at':now(),'filters':filters,'records':rows},ensure_ascii=False,indent=2))
            manifest=[]
            for r in rows:
                for f in r['attachments']:
                    dbf=c.execute('SELECT stored_name FROM attachments WHERE id=?',(f['id'],)).fetchone()
                    file=UPLOADS/dbf['stored_name'];dest=f"evidencias/ciclo-{r['cycle']}/{r['department']}/{r['id']}/{f['id'][:8]}_{f['original_name']}"
                    if not file.is_file():raise HTTPException(409,'Há evidência indisponível no servidor. Verifique o armazenamento antes de exportar.')
                    z.write(file,dest)
                    manifest.append({'path':dest,'record_id':r['id'],'sha256':f['sha256'],'size':f['size'],'filename':f['original_name']})
            z.writestr('manifesto-evidencias.json',json.dumps(manifest,ensure_ascii=False,indent=2))
            z.writestr('LEIA-ME.txt','Relatório de atividades e evidências do Coleta Certa em Araripina.\nNomes dos responsáveis são autodeclarados; não há autenticação.\nAs datas das atividades são informadas; created_at registra o recebimento em UTC.\nCada evidência contém SHA-256 no manifesto.\nEste pacote é uma exportação documental; não substitui o backup do banco de dados.\n')
        return FileResponse(tmp,media_type='application/zip',filename='atividades-e-evidencias-araripina.zip',background=BackgroundTask(Path(tmp).unlink,missing_ok=True))
    except Exception:
        Path(tmp).unlink(missing_ok=True)
        raise
