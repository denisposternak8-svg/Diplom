"""Exports a snapshot from stdin, no access to the working data directory."""
import sys,json,io
def export(info,ext):
    a=info['stats']
    title='Практическая реализуемость физических эффектов'
    context=['Архив Qwen' if info['scope']=='archive' else 'Локальная история',
        f"В расчёте {a['total']} документов. Год указан у {a['dated']}, класс МПК у {a['classified']}.",
        'Только проверенные основные применения' if a['verified'] else 'Основные применения, включая автоматическое определение роли',
        'Веса К1–К5 в процентах  '+' / '.join(f'{v*100:.2f}' for v in a['weights']),
        'Условие К5  '+(str(a['target'])+' '+a['unit'] if a['target']!=None else 'не задано'),
        'Оценки предварительные. Пустая ячейка означает нехватку данных. Сопоставимы только одинаковые наборы критериев.']
    rows=[['Код','Эффект','Патенты','К1','К2','К3','К4','К5','Покрытие','Частично','Итог']]
    yearly=[['Код','Год','Патенты с ФЭ','Всего','Доля']]
    links=[['Код','Патент','Роль','Проверена','Предложение','Свидетельства К4 и К5']]
    for x in a['effects']:
        rows.append([x['key'],x['name'],x['count'],*x['scores'],x['share'],x['partial'] if x['full']==None else None,x['full']])
        for y,n,N in x['series']:yearly.append([x['key'],y,n,N,n/N])
    seen=set()
    for r in info['rows']:
        if r['state']!='done' or r['backend']=='preview' or r['pid'] in seen:continue
        seen.add(r['pid'])
        for w in r['items']:
            links.append([w['key'],r['pid'],w['role'],'да' if w['reviewed'] else 'нет',w['sentence'],'\n'.join(([w['sentence']] if w['facts_verified'] else [])+w['additional'])])
    out=io.BytesIO()
    if ext=='xlsx':
        from openpyxl import Workbook
        from openpyxl.styles import Font,PatternFill,Alignment
        from openpyxl.utils import get_column_letter
        b=Workbook();b.remove(b.active)
        for label,lines,width in [('Сценарий',[[title]]+[[v] for v in context],[100]),('Оценки',rows,[14,42]+[14]*9),('Динамика',yearly,[16,12,22,14,15]),('Цитаты',links,[15,20,20,15,65,56])]:
            s=b.create_sheet(label);s.freeze_panes='B2' if label!='Сценарий' else 'A2'
            for i,n in enumerate(width,1):s.column_dimensions[get_column_letter(i)].width=n
            for i,line in enumerate(lines,1):
                for j,v in enumerate(line,1):
                    c=s.cell(i,j,v)
                    if isinstance(v,str):c.data_type='s'
                    if isinstance(v,float):c.number_format='0.00%'
                    c.alignment=Alignment(wrap_text=True,vertical='top')
                    if i==1:c.font=Font(color='FFFFFF',bold=True);c.fill=PatternFill('solid',fgColor='123D52')
            if label!='Сценарий':s.auto_filter.ref=s.dimensions
        b.save(out)
    else:
        from docx import Document
        from docx.shared import Cm,Pt
        from docx.enum.section import WD_ORIENT
        from docx.oxml import OxmlElement
        b=Document();s=b.sections[0];s.orientation=WD_ORIENT.LANDSCAPE;s.page_width=Cm(29.7);s.page_height=Cm(21)
        s.left_margin=s.right_margin=Cm(1.5)
        b.styles['Normal'].font.size=Pt(10);b.add_heading(title,0)
        b.add_paragraph('\n'.join(context))
        b.add_paragraph('К1 — активность, К2 — динамика, К3 — разнообразие, К4 — изготовление и испытания, К5 — рабочие условия.')
        t=b.add_table(rows=0,cols=11);t.style='Light Shading Accent 1';t.autofit=False
        for c,n in zip(t.columns,[2.3,6.2,2.1,1.65,1.65,1.65,1.65,1.65,2.8,2.6,2.1]):c.width=Cm(n)
        for line in rows:
            r=t.add_row();r._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
            for c,v in zip(r.cells,line):c.text='—' if v==None else f'{v:.3f}' if isinstance(v,float) else str(v)
        t.rows[0]._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
        if len(rows)==1:b.add_paragraph('Нет данных для расчёта.')
        else:
            b.add_heading('Патенты по эффектам',1)
            for x in a['effects']:b.add_paragraph(x['key']+' · '+x['name']+' — '+', '.join(x['docs']))
        b.save(out)
    return out.getvalue()
if __name__=='__main__':sys.stdout.buffer.write(export(json.loads(sys.stdin.buffer.read()),sys.argv[1]))
