from __future__ import annotations
import io
import re
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage, KeepTogether, PageBreak
from PIL import Image, ImageOps

ROOT=Path(__file__).resolve().parent.parent
pdfmetrics.registerFont(TTFont('Sans',str(ROOT/'app/DejaVuSans.ttf')))
pdfmetrics.registerFont(TTFont('SansB',str(ROOT/'app/DejaVuSans-Bold.ttf')))
pdfmetrics.registerFontFamily('Sans',normal='Sans',bold='SansB',italic='Sans',boldItalic='SansB')
INK=colors.HexColor('#193440');BLUE=colors.HexColor('#07518A');MUT=colors.HexColor('#526574');GREEN=colors.HexColor('#99CD20')
SCENARIOS={'comum':'Comum aos dois cenários','catadores':'Cenário A — Catadores','limpeza':'Cenário B — Limpeza urbana'}


def day(v):
    return '/'.join(reversed(v.split('-')))


def make_report(plan, records, filters, uploads):
    out=io.BytesIO();styles={}
    for name,size,leading,bold in [('title',19,24,True),('h1',13,18,True),('h2',10.5,15,True),('body',9,13,False),('small',7.5,11,False)]:
        styles[name]=ParagraphStyle(name,fontName='SansB' if bold else 'Sans',fontSize=size,leading=leading,textColor=INK,spaceAfter=7,wordWrap='CJK')
    def p(text,style='body'):
        # Escaped user text is never interpreted as report markup.
        text=escape(str(text)).replace('\n','<br/>')
        return Paragraph(text,styles[style])
    def meta(text):return p(text,'small')
    deps={d['id']:d for d in plan['departments']};activities={a['id']:a for a in plan['activities']}
    generated=datetime.now(ZoneInfo('America/Sao_Paulo')).strftime('%d/%m/%Y às %H:%M')
    def frame(canvas,doc):
        w,h=A4;canvas.saveState()
        canvas.drawImage(str(ROOT/'web/assets/araripina.png'),w-189,h-61,width=143,height=42,preserveAspectRatio=True,mask='auto')
        canvas.setFont('SansB',9);canvas.setFillColor(BLUE);canvas.drawString(42,h-36,'COLETA CERTA EM ARARIPINA')
        canvas.setFont('Sans',8);canvas.setFillColor(MUT);canvas.drawString(42,h-50,'Acompanhamento dos ciclos e evidências')
        canvas.setStrokeColor(colors.HexColor('#DCE4E9'));canvas.line(42,h-71,w-42,h-71)
        canvas.setFillColor(BLUE);canvas.rect(0,0,w,31,fill=1,stroke=0)
        canvas.setFillColor(GREEN);canvas.rect(w-85,0,85,31,fill=1,stroke=0)
        canvas.setFont('Sans',7);canvas.setFillColor(colors.white);canvas.drawString(42,13,f'Emitido em {generated} — horário de Brasília')
        canvas.setFillColor(INK);canvas.setFont('SansB',8);canvas.drawRightString(w-24,13,f'Página {doc.page}')
        canvas.restoreState()
    story=[p('Relatório das atividades realizadas','title'),p('Projeto de estruturação da coleta seletiva — Município de Araripina / PE')]
    labels=[]
    if filters.get('cycle'):labels.append(f"Ciclo {filters['cycle']}")
    if filters.get('department'):labels.append(deps[filters['department']]['full_name'])
    if filters.get('activity_id'):labels.append(activities[filters['activity_id']]['title'])
    if filters.get('start'):labels.append('A partir de '+day(filters['start']))
    if filters.get('end'):labels.append('Até '+day(filters['end']))
    if filters.get('scenario'):labels.append(SCENARIOS[filters['scenario']])
    story.append(p('Seleção: '+(' • '.join(labels) if labels else 'Todos os ciclos, áreas e datas.')))
    involved={r['activity_id'] for r in records};files=sum(len(r['attachments']) for r in records)
    story.append(p(f'{len(records)} registro(s), {len(involved)} atividade(s) com registros e {files} evidência(s).'))
    story.append(meta('Os responsáveis são informados pelos próprios usuários, sem autenticação ou assinatura digital. A data da atividade é declarada; o sistema também registra a data e hora de recebimento. Fotografias são ilustrações dos registros; os arquivos originais estão disponíveis no pacote de evidências.'))
    if not records:
        story.extend([Spacer(1,12),p('Nenhuma atividade registrada nesta seleção.','h1'),p('O relatório não apresenta entregas planejadas como se já tivessem sido realizadas.')])
    grouped={}
    for r in sorted(records,key=lambda x:(x['cycle'],x['department'],x['activity_date'],x['seq'])):
        grouped.setdefault((r['cycle'],r['department']),[]).append(r)
    for group,items in grouped.items():
        cycle,dept=group;cinfo=next(c for c in plan['cycles'] if c['id']==cycle)
        story.extend([Spacer(1,12),p(f"Ciclo {cycle} — {cinfo['title']}",'h1'),p(deps[dept]['full_name'],'h2')])
        for r in items:
            a=activities[r['activity_id']]
            story.extend([Spacer(1,7),p(r['title'],'h2'),p('Atividade do plano: '+a['title'])])
            if r['deliverable_index'] is not None:story.append(p('Entrega vinculada: '+a['deliverables'][r['deliverable_index']]))
            received=datetime.fromisoformat(r['created_at']).astimezone(ZoneInfo('America/Sao_Paulo')).strftime('%d/%m/%Y às %H:%M')
            story.append(meta(f"Responsável informado: {r['responsible']}\nData da atividade: {day(r['activity_date'])}   Situação informada: {r['status']}\nCenário: {SCENARIOS[r['scenario']]}\nRecebido pelo sistema: {received}   Registro: {r['id']}"))
            # Split long descriptions into bounded paragraphs so records can span pages.
            for offset in range(0,len(r['description']),2000):
                story.append(p(r['description'][offset:offset+2000]))
            if r['attachments']:story.append(p('Evidências anexadas','h2'))
            for f in r['attachments']:
                story.append(meta(f"{f['original_name']} — {f['size']/1024:.1f} KB\nSHA-256: {f['sha256']}"))
                if f['is_image']:
                    # Stored names are generated from the attachment ID, never the supplied name.
                    path=uploads/(f['id']+Path(f['original_name']).suffix.lower())
                    try:
                        with Image.open(path) as im:
                            im=ImageOps.exif_transpose(im);im.thumbnail((1200,1200));im=im.convert('RGB')
                            img=io.BytesIO();im.save(img,format='JPEG',quality=82);img.seek(0)
                            width,height=im.size;scale=min(440/width,210/height,1)
                            story.extend([RLImage(img,width=width*scale,height=height*scale,hAlign='LEFT'),Spacer(1,8)])
                    except (OSError,ValueError):story.append(meta('Prévia não disponível. Consulte o arquivo original.'))
                story.append(Spacer(1,4))
    doc=SimpleDocTemplate(out,pagesize=A4,rightMargin=42,leftMargin=42,topMargin=86,bottomMargin=45,
                          title='Relatório de atividades — Coleta Certa em Araripina',author='Coleta Certa')
    doc.build(story,onFirstPage=frame,onLaterPages=frame)
    return out.getvalue()
