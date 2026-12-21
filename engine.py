"""Scoped vector-PDF valve recognition spike; not a general detector."""
import argparse, hashlib, json, re, subprocess, tempfile
from pathlib import Path
import fitz
import numpy as np

def digest(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read_spec(path):
    fields={'Rule ID':'rule_id','Drawing ID':'drawing_id','Service':'service','Line tag':'line_tag','Valve number':'valve_number','Required valve type':'required_type'}
    with fitz.open(path) as d: text=d[0].get_text()
    lines=[s.strip() for s in text.splitlines() if s.strip()]; rule={}
    for key,field in fields.items():
        if lines.count(key)!=1: raise ValueError(f'Missing or ambiguous {key}')
        i=lines.index(key); rule[field]=lines[i+1]
    rule['required_type']=rule['required_type'].lower().removesuffix(' valve')
    if rule['required_type'] not in ('butterfly','ball') or not re.fullmatch(r'\d{4}',rule['valve_number']): raise ValueError('Unsupported demo rule')
    rule.update(source_page=1,source_section='4.2',spec_sha256=digest(path),synthetic=True)
    if 'DEMONSTRATION ONLY' not in text: raise ValueError('Only controlled synthetic demo specs supported')
    return rule

def ocr_number(page, x, y):
    r=fitz.Rect(x-19,y+7,x+19,y+25)&page.rect
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/'tag.png'; page.get_pixmap(matrix=fitz.Matrix(7,7),clip=r,alpha=False).save(f)
        try: raw=subprocess.run(['tesseract',str(f),'stdout','--psm','6'],capture_output=True,text=True,check=True,timeout=12).stdout.strip()
        except (FileNotFoundError,subprocess.SubprocessError): return None,'OCR unavailable'
    # Only the trailing, separate valve-number line. No autocorrection to expected ID.
    m=re.fullmatch(r'(\d{4})[,.]?',raw.splitlines()[-1].strip()) if raw else None
    return (m.group(1) if m else None),raw

def recognize(path):
    results=[]
    with fitz.open(path) as doc:
        if 'DEMO ONLY' in (doc.metadata.get('title') or ''): raise ValueError('Overlay output cannot be re-detected safely: original vectors remain')
        for n,page in enumerate(doc):
            ds=[d for d in page.get_drawings() if d.get('layer')=='I15P FITTINGS']
            ss=[d for d in ds if d['type']=='s' and len(d['items'])==1 and d['items'][0][0]=='l']
            for d in ss:
                r=d['rect']; w,h=r.width,r.height
                # Calibrated from known example: same-size horizontal body, not all sizes/orientations.
                if not (abs(w-14.16)<.35 and abs(h-9.48)<.35): continue
                p,q=d['items'][0][1:];
                x,y=(r.x0+r.x1)/2,(r.y0+r.y1)/2
                disk=fitz.Rect(x-3.2,y-3.2,x+3.2,y+3.2)
                fills=[f for f in ds if 'f' in f['type'] and disk.contains(f['rect'])]
                if len(fills)<5: continue
                ends=[]
                for sign in (-1,1):
                    c=[s['rect'] for s in ss if s['rect'].width<.05 and abs(s['rect'].height-11.4)<.35 and abs(s['rect'].x0-(x+sign*8.52))<.35 and abs((s['rect'].y0+s['rect'].y1)/2-y)<.35]
                    if len(c)!=1: break
                    ends.append(c[0])
                if len(ends)!=2: continue
                x0,x1=ends[0].x0,ends[1].x0; y0=min(e.y0 for e in ends); y1=max(e.y1 for e in ends)
                number,raw=ocr_number(page,x,y)
                results.append(dict(id=f'p{n+1}-v{len(results)+1:03d}',page=n,bbox=[x0,y0,x1,y1],center=[x,y],type='butterfly',orientation='horizontal',method='calibrated vector signature',valve_number=number,raw_ocr=raw,recognition_status='candidate',association_status='requires_engineer_confirmation'))
    return results

def validate(candidates, rule):
    matched=[c for c in candidates if c['valve_number']==rule['valve_number']]
    if len(matched)!=1: return {'status':'REVIEW_REQUIRED','reason':'No unique OCR valve-number match','matches':len(matched)}
    c=matched[0]; return {'status':'REVIEW_REQUIRED','candidate_id':c['id'],'actual':c['type'],'expected':rule['required_type'],'provisional_result':'MATCH' if c['type']==rule['required_type'] else 'MISMATCH','reason':'Confirm drawing identity, line association and symbol type before applying rule'}

def inspect(drawing,spec):
    rule=read_spec(spec); candidates=recognize(drawing)
    return {'source_sha256':digest(drawing),'rule':rule,'candidates':candidates,'finding':validate(candidates,rule)}

def render(page,scale=2):
    pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False)
    return np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width,3).copy()

def verify_diff(a,b,boxes,scale=2):
    if a.shape!=b.shape: raise ValueError('Page size changed')
    mask=np.any(a!=b,axis=2); count=int(mask.sum())
    for r in boxes:
        x0,y0,x1,y1=r; mask[max(0,int(y0*scale)):int(np.ceil(y1*scale)),max(0,int(x0*scale)):int(np.ceil(x1*scale))]=False
    if mask.any() or not count: raise ValueError('Unexpected render difference or no visible change')
    return count

def draw_ball_overlay(page,bbox,center):
    """Graphical butterfly->ball overlay on an open page. Used by apply() and by the UI's unsaved preview."""
    x0,y0,x1,y1=bbox; x,y=center
    # Same calibrated geometry as detector. Preserve original end strokes and pipe endpoints.
    erase=fitz.Rect(x0+.92,y0+.42,x1-.92,y1-.48)
    page.draw_rect(erase,color=None,fill=(1,1,1),width=0,overlay=True)
    s=page.new_shape();s.draw_line((x0,y-4.68),(x1,y+4.8));s.draw_line((x0,y+4.8),(x1,y-4.68));s.draw_circle((x,y),2.8);s.finish(color=(0,0,0),width=.48,closePath=False);s.commit(overlay=True)

def apply(drawing,spec,report,output,confirm=False):
    if not confirm: raise ValueError('Explicit engineer confirmation and approval required')
    if digest(drawing)!=report['source_sha256'] or digest(spec)!=report['rule']['spec_sha256']: raise ValueError('Input changed; rerun recognition')
    f=report['finding']; rule=report['rule']
    if f.get('provisional_result')!='MISMATCH' or f.get('expected')!='ball' or f.get('actual')!='butterfly': raise ValueError('No supported replacement')
    c=next(c for c in report['candidates'] if c['id']==f['candidate_id']);
    if Path(drawing).resolve()==Path(output).resolve() or Path(spec).resolve()==Path(output).resolve(): raise ValueError('Never overwrite inputs')
    if Path(output).exists(): raise ValueError('Choose a new output path')
    # Reconfirm candidate directly against source geometry and OCR; no cached coordinates alone.
    current=[v for v in recognize(drawing) if v['valve_number']==rule['valve_number']]
    if len(current)!=1 or current[0]['bbox']!=c['bbox']: raise ValueError('Stale or ambiguous detection')
    with fitz.open(drawing) as doc:
        p=doc[c['page']]; x0,y0,x1,y1=c['bbox']; before=render(p)
        draw_ball_overlay(p,c['bbox'],c['center'])
        roi=(x0-3,y0-3,x1+3,y1+3)
        changed=verify_diff(before,render(p),[roi])
        stamp=fitz.Rect(1600,1050,1820,1100)
        # Stamp region is known blank on the representative drawing; verify before using it.
        if not p.rect.contains(stamp) or np.min(before[int(stamp.y0*2):int(stamp.y1*2),int(stamp.x0*2):int(stamp.x1*2)])<250: raise ValueError('No verified blank stamp region; review required')
        if p.insert_textbox(stamp,'DEMO ONLY - NOT FOR ENGINEERING USE\nGraphical change only; valve ID/specification not revised.',fontsize=8,color=(.65,.1,.1))<0: raise ValueError('Stamp does not fit')
        meta=doc.metadata;meta['title']='DEMO ONLY - P&ID graphical correction';meta['subject']='Synthetic rule; engineer-confirmed association; underlying vectors remain';doc.set_metadata(meta)
        # For this one-page spike, refuse other page counts instead of claiming full-document verification.
        if len(doc)!=1: raise ValueError('Only one-page correction supported')
        out=Path(output); temp=out.with_name(out.stem+'.pending.pdf')
        try:
            doc.save(temp,garbage=3,deflate=True)
            with fitz.open(temp) as saved: verify_diff(before,render(saved[0]),[roi,tuple(stamp)])
            temp.rename(out)
        finally:
            if temp.exists(): temp.unlink()
    return {'status':'APPLIED_GRAPHICAL_ONLY','valve_number':rule['valve_number'],'from':'butterfly','to':'ball','source_sha256':report['source_sha256'],'spec_sha256':rule['spec_sha256'],'output_sha256':digest(output),'changed_pixels_before_stamp_2x':changed,'approved_region':roi,'stamp_region':tuple(stamp),'limitations':'Underlying vectors remain; valve identification code unchanged; association human-confirmed; no engineering release'}

def main():
    p=argparse.ArgumentParser();p.add_argument('drawing');p.add_argument('spec');p.add_argument('--report',default='recognition_report.json');p.add_argument('--approve',action='store_true',help='Explicitly confirms drawing, valve type, line association and graphical change');p.add_argument('--output',default='corrected_demo.pdf');a=p.parse_args()
    if a.approve:   # read-only demonstration mode unless live correction is deliberately enabled (demo_mode.py)
        import demo_mode
        if not demo_mode.live_correction_enabled(): raise SystemExit(demo_mode.READ_ONLY_NOTICE)
    report=inspect(a.drawing,a.spec)
    if a.approve: report['change']=apply(a.drawing,a.spec,report,a.output,confirm=True)
    Path(a.report).write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=='__main__': main()
