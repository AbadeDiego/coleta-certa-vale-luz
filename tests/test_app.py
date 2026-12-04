import concurrent.futures,hashlib,io,json,os,tempfile,unittest,uuid,zipfile
from pathlib import Path
os.environ['MAX_UPLOAD_MB']='1'
from PIL import Image
from fastapi.testclient import TestClient
from app import main as m

class AppTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();m.DATA=Path(self.tmp.name);m.UPLOADS=m.DATA/'uploads';m.DB_PATH=m.DATA/'painel.sqlite3'
        self.client=TestClient(m.app);self.client.__enter__()
    def tearDown(self):
        self.client.__exit__(None,None,None);self.tmp.cleanup()
    def payload(self,**kwargs):
        return {'activity_id':'c1-sema','responsible':'Responsável de teste','activity_date':'2026-12-09','title':'Consulta exploratória realizada','description':'Registro de teste para verificação do sistema.','status':'Em andamento','scenario':'comum','idempotency_key':str(uuid.uuid4()),**kwargs}
    def image(self):
        out=io.BytesIO();Image.new('RGB',(600,400),'#0076df').save(out,format='PNG');return out.getvalue()
    def test_plan_and_empty_reports(self):
        p=self.client.get('/api/plan').json();self.assertEqual(len(p['cycles']),4);self.assertEqual(len(p['activities']),12)
        self.assertTrue(all(x['status']=='Não iniciada' for x in self.client.get('/api/activities').json()['activities']))
        self.assertEqual(self.client.get('/health').status_code,200)
        self.assertEqual(self.client.get('/api/report.pdf').content[:5],b'%PDF-')
    def test_upload_filter_exports_and_persistence(self):
        image=self.image();r=self.client.post('/api/records',data=self.payload(deliverable_index='1'),files=[('files',('../foto.png',image,'image/png'))])
        self.assertEqual(r.status_code,201,r.text);record=r.json();f=record['attachments'][0]
        self.assertEqual(f['original_name'],'foto.png');self.assertEqual(f['sha256'],hashlib.sha256(image).hexdigest())
        self.assertEqual(self.client.get(f['url']).content,image)
        self.assertEqual(self.client.get(f['preview_url']).headers['content-type'],'image/jpeg')
        m.initialize();self.assertEqual(len(self.client.get('/api/records').json()['records']),1)
        self.assertEqual(self.client.get('/api/records?department=infra').json()['records'],[])
        self.assertEqual(len(self.client.get('/api/records?department=sema&cycle=1&start=2026-12-09&end=2026-12-09').json()['records']),1)
        report=self.client.get('/api/report.pdf?department=sema');self.assertEqual(report.status_code,200);self.assertTrue(report.content.startswith(b'%PDF-'))
        bundle=self.client.get('/api/evidencias.zip?department=sema');self.assertEqual(bundle.status_code,200)
        with zipfile.ZipFile(io.BytesIO(bundle.content)) as z:
            manifest=json.loads(z.read('manifesto-evidencias.json'));self.assertEqual(len(manifest),1);self.assertEqual(z.read(manifest[0]['path']),image)
            self.assertIn('relatorio.pdf',z.namelist());self.assertIn('atividades.csv',z.namelist())
        a=next(x for x in self.client.get('/api/activities').json()['activities'] if x['id']=='c1-sema');self.assertEqual(a['record_count'],1);self.assertEqual(a['file_count'],1)
    def test_scopes_and_status_history(self):
        self.client.post('/api/records',data=self.payload(status='Em andamento',scenario='catadores'))
        self.client.post('/api/records',data=self.payload(status='Concluída',scenario='limpeza',responsible='Outra pessoa'))
        a=next(x for x in self.client.get('/api/activities').json()['activities'] if x['id']=='c1-sema')
        self.assertEqual(a['status'],'Concluída');self.assertEqual(a['record_count'],2)
        self.assertEqual(len(self.client.get('/api/records?scenario=catadores').json()['records']),1)
        self.assertEqual(len(self.client.get('/api/records?scenario=limpeza').json()['records']),1)
    def test_duplicate_submission_and_concurrency(self):
        data=self.payload();r1=self.client.post('/api/records',data=data);r2=self.client.post('/api/records',data=data)
        self.assertEqual(r1.json()['id'],r2.json()['id'])
        def create(i):return self.client.post('/api/records',data=self.payload(title=f'Registro paralelo {i}')).status_code
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:self.assertTrue(all(x==201 for x in pool.map(create,range(8))))
        rows=self.client.get('/api/records').json()['records'];self.assertEqual(len(rows),9);self.assertEqual(len({x['seq'] for x in rows}),9)
    def test_validation_limits_and_cleanup(self):
        for override in [{'activity_id':'nao-existe'},{'activity_date':'2026-20-40'},{'status':'Não iniciada'},{'responsible':' '},{'scenario':'outro'},{'deliverable_index':'999'}]:
            self.assertEqual(self.client.post('/api/records',data=self.payload(**override)).status_code,422)
        self.assertEqual(self.client.get('/api/records?start=2027-01-10&end=2026-12-10').status_code,422)
        self.assertEqual(self.client.post('/api/records',data=self.payload(),files=[('files',('ata.png',b'nao e uma imagem','image/png'))]).status_code,422)
        self.assertEqual(self.client.post('/api/records',data=self.payload(),files=[('files',('relatorio.exe',b'123','application/pdf'))]).status_code,422)
        self.assertEqual(self.client.post('/api/records',data=self.payload(),files=[('files',('grande.pdf',b'%PDF-'+b'x'*(m.MAX_FILE+10),'application/pdf'))]).status_code,413)
        self.assertEqual(list(m.UPLOADS.iterdir()),[])
        self.assertEqual(self.client.get('/api/records').json()['records'],[])
    def test_csv_and_cross_origin(self):
        self.client.post('/api/records',data=self.payload(responsible='=SOMA(1;2)'))
        export=self.client.get('/api/records.csv').content.decode('utf-8-sig');self.assertIn("'=SOMA",export)
        self.assertEqual(self.client.post('/api/records',data=self.payload(),headers={'Origin':'https://outra-origem.invalid'}).status_code,403)
        self.assertEqual(self.client.get('/api/files/../../etc/passwd').status_code,404)
    def test_office_files_and_long_text_pdf(self):
        blob=io.BytesIO()
        with zipfile.ZipFile(blob,'w') as z:z.writestr('[Content_Types].xml','<Types/>');z.writestr('word/document.xml','<document/>')
        r=self.client.post('/api/records',data=self.payload(description='A'*11980+'FIM_DA_DESCRICAO'),files=[('files',('relatorio.docx',blob.getvalue(),'application/octet-stream'))])
        self.assertEqual(r.status_code,201,r.text)
        self.assertEqual(self.client.get('/api/report.pdf').status_code,200)
        self.assertEqual(self.client.get('/api/files/ausente').status_code,404)

if __name__=='__main__':unittest.main(verbosity=2)
