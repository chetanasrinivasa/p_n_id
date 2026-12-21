from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet

def make_spec(path, valve_id='4300', required='Ball valve'):
    s=getSampleStyleSheet(); s['Title'].textColor=colors.HexColor('#142b45')
    rows=[['Parameter','Requirement'],['Rule ID','DEMO-V-001'],['Drawing ID','214THP1-DOINA-PSO-3005'],['Service','Quenching Cooling Water'],['Line tag','QCW-24"-AD01JS-FA00.3695'],['Valve number',valve_id],['Required valve type',required]]
    t=Table(rows,colWidths=[145,350]); t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#142b45')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.HexColor('#edf2f7'),colors.white]),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),9),('BOTTOMPADDING',(0,0),(-1,-1),9)]))
    doc=SimpleDocTemplate(str(path),pagesize=A4,rightMargin=49,leftMargin=49,topMargin=52,bottomMargin=52)
    story=[Paragraph('DEMONSTRATION ONLY | REV 01',s['Heading3']),Paragraph('Manual Valve Selection Specification',s['Title']),Paragraph('Synthetic customer requirement for the P&amp;ID engineering validation demonstrator. Not issued or approved by Tenova or its customer.',s['Normal']),Spacer(1,20),Paragraph('4.2 Selected manual isolation duty',s['Heading2']),Paragraph('The valve identified by the drawing, line tag and valve number below shall use the specified valve type for this demonstration. Other valves are outside this rule.',s['Normal']),Spacer(1,14),t,Spacer(1,18),Paragraph('Review and approval',s['Heading2']),Paragraph('Confirm the valve identity and pipeline context before accepting a proposed substitution. This illustrative requirement does not establish engineering suitability. The graphical correction does not revise valve identification codes or associated engineering data.',s['Normal'])]
    doc.build(story)
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(); p.add_argument('output',nargs='?',default='demo_customer_spec.pdf');p.add_argument('--valve-id',default='4300');p.add_argument('--required',choices=['Ball valve','Butterfly valve'],default='Ball valve'); a=p.parse_args(); make_spec(a.output,a.valve_id,a.required)
