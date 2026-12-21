# Independent neutral geometry and hand-built PDF bytes; never edits an existing PDF.
import sys,os,math,json,hashlib,copy
from pathlib import Path
from types import SimpleNamespace
import numpy as np,fitz
ROOT=Path('/home/chetana/Projects/Tenova/tenova_valve_poc/local_evidence/codex_p4_phase2b_20261218/current');OUT=ROOT.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
import run_readonly_tests as guards;guards.install_guards()
from replacement import ownership as ow,contentstream as cs,vector_replace as vr,apply as ap
LIB=SimpleNamespace(config={'drawing':{'exclude_layers':[]}})
C=(100.,100.);PH=220.;R=3.2

def circle(r,n=96,a=0,b=2*math.pi):return [(r*math.cos(t),r*math.sin(t)) for t in np.linspace(a,b,n,endpoint=(b-a<2*math.pi-1e-8))]
def path(name,points,role='protected',fill=True,layer='V',paint=None):return {'name':name,'parts':[points],'role':role,'fill':fill,'layer':layer,'paint':paint}
def base():return [path('left',[(-10,-6),(-10,6)],'symbol',False),path('right',[(10,-6),(10,6)],'symbol',False),path('stem',[(-5,-5.4),(5,5.4)],'symbol',False),path('disc',circle(R),'symbol')]
def pipes():return [path('pipe_left',[(-35,0),(-10,0)],'pipe',False,'P'),path('pipe_right',[(10,0),(35,0)],'pipe',False,'P')]
def pdf(paths,split=None,cm=None,extra_form=False):
 streams=[];ranges={};s=b'0.48 w 0 G 0 g\n';si=0
 if cm:s+=('q '+' '.join(f'{x:.9f}' for x in cm)+' cm\n').encode()
 for k,p in enumerate(paths):
  if split==k:
   if cm:s+=b'Q\n'
   streams.append(s);s=b'0.48 w 0 G 0 g\n';si+=1
   if cm:s+=('q '+' '.join(f'{x:.9f}' for x in cm)+' cm\n').encode()
  s+=('% PATH '+p['name']+'\n').encode();st=len(s)
  if p['layer']:s+=('/OC /'+p['layer']+' BDC\n').encode()
  for poly in p['parts']:
   for j,(x,y) in enumerate(poly):s+=(f'{C[0]+x:.9f} {PH-C[1]-y:.9f} '+('m' if j==0 else 'l')+'\n').encode()
   if p['fill']:s+=b'h\n'
  s+=(p['paint'] or ('f' if p['fill'] else 'S')).encode()+b'\n'
  if p['layer']:s+=b'EMC\n'
  ranges[(si,p['name'])]=(st,len(s))
 if extra_form:s+=b'/Foreign Do\n'*int(extra_form)
 if cm:s+=b'Q\n'
 streams.append(s)
 objs=[b'<< /Type /Catalog /Pages 2 0 R /OCProperties << /OCGs [5 0 R 6 0 R 7 0 R] /D << /ON [5 0 R 6 0 R 7 0 R] >> >> >>',b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',b'',b'',b'<< /Type /OCG /Name (VALVES) >>',b'<< /Type /OCG /Name (OTHER) >>',b'<< /Type /OCG /Name (PIPES) >>']
 streamids=[4]+list(range(8,8+len(streams)-1))
 for j,data in enumerate(streams):
  obj=b'<< /Length '+str(len(data)).encode()+b' >>\nstream\n'+data+b'endstream'
  if j==0:objs[3]=obj
  else:objs.append(obj)
 resources=b'<< /Properties << /V 5 0 R /O 6 0 R /P 7 0 R >>'
 if extra_form:
  idx=len(objs)+1;resources+=f' /XObject << /Foreign {idx} 0 R >>'.encode();data=b'0 0 m 10 0 l S\n';objs.append(b'<< /Type /XObject /Subtype /Form /BBox [0 0 10 10] /Resources << >> /Length '+str(len(data)).encode()+b' >>\nstream\n'+data+b'endstream')
 resources+=b' >>'
 contents=('['+' '.join(f'{v} 0 R' for v in streamids)+']').encode();objs[2]=b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 240 220] /Resources '+resources+b' /Contents '+contents+b' >>'
 data=b'%PDF-1.7\n';offsets=[0]
 for i,o in enumerate(objs,1):offsets.append(len(data));data+=f'{i} 0 obj\n'.encode()+o+b'\nendobj\n'
 start=len(data);data+=f'xref\n0 {len(objs)+1}\n0000000000 65535 f \n'.encode()+b''.join(f'{i:010d} 00000 n \n'.encode() for i in offsets[1:]);data+=f'trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n'.encode()
 return data,ranges

def cmatrix(scale=1,angle=0,sx=None,sy=None):
 a=math.radians(angle);sx=scale if sx is None else sx;sy=scale if sy is None else sy
 x,y=C[0],PH-C[1];A=sx*math.cos(a);B=-sx*math.sin(a);cc=sy*math.sin(a);D=sy*math.cos(a)
 return (A,B,cc,D,x-A*x-cc*y,y-B*x-D*y)

def run(name,paths,scale=1,angle=0,split=None,cm=None,wrong_type=None,extra_form=False,save=False,metadata=None):
 data,ranges=pdf(paths,split,cm,extra_form);expected={p['name'] for p in paths if p['role']=='symbol'};protected={p['name'] for p in paths if p['role']!='symbol'}
 fr=vr.frame_from_candidate({'center':C,'angle_deg':angle,'scale':{'port_spacing':20*scale,'end_length':12*scale}})
 def identify(o):
  names=[n for (st,n),(lo,hi) in ranges.items() if st==o.stream and lo<=o.start and o.end<=hi]
  return names[0] if len(names)==1 else '<UNKNOWN>'
 rec={'case':name,'expected_owned':sorted(expected),'protected':sorted(protected),'pdf_sha256':hashlib.sha256(data).hexdigest(),'scale':scale,'angle':angle,'metadata':metadata}
 with fitz.open(stream=data,filetype='pdf') as doc:
  parsed=cs.page_paths(doc,doc[0]);rec['parsed_paths']=[{'name':identify(o),'span':[o.stream,o.start,o.end]} for o in parsed if o.subpaths and not o.clip]
  try:
   m=vr.establish_ownership(doc,doc[0],fr,wrong_type or 'butterfly',LIB);owned={identify(o) for o in m['owned']};bad=owned&protected
   rec.update(decision='accepted',owned=sorted(owned),protected_owned=sorted(bad),body_radius_pt=m['body_radius_pt'],disc=m.get('disc'),coverage=m['coverage'],verdict='UNSAFE OWNERSHIP' if bad or '<UNKNOWN>' in owned else 'CORRECT MANIFEST' if owned==expected else 'INCOMPLETE MANIFEST')
   if bad:rec['common_mode_raster_audit']=list(ap._raster_audit(m['owned'],fr,m));rec['established']=m['established']
  except Exception as e:rec.update(decision='refused',refusal=str(e),state=getattr(e,'state',None),verdict='CONSERVATIVE REFUSAL')
 if save:
  dest=OUT/'independent_fixtures';dest.mkdir(exist_ok=True);(dest/(name+'.pdf')).write_bytes(data)
 return rec

if __name__=='__main__':
 cases=[]
 cases.append(run('clean',base()+pipes(),save=True))
 sliver=[(R,0),(R+.08,0),(R+.07,.25),(R-.01,.25)]
 cases.append(run('independent_sliver',base()+[path('foreign_sliver',sliver)]+pipes(),save=True))
 for reach in [.08,.2,.5,1.,2.]:
  # A triangle only shares one exact disc vertex, and can extend along the disc circumference.
  tri=[(R,0),(R+min(reach,.09),0),(R*math.cos(reach),R*math.sin(reach))]
  cases.append(run('corner_triangle_'+str(reach),base()+[path('foreign_corner',tri)]+pipes()))
 cases.append(run('foreign_inside',base()+[path('foreign_inside',[(-.2,-.2),(.2,-.2),(.2,.2),(-.2,.2)])]+pipes()))
 cases.append(run('foreign_overlap_same_layer',base()+[path('foreign_overlap',[(2.9,-.3),(3.4,-.3),(3.4,.3),(2.9,.3)])]+pipes()))
 for outer,n in [(3.28,256),(3.5,256),(4.,512),(5.,512),(6.,1024)]:
  extras=[]
  for q in range(4):
   a=q*math.pi/2;b=(q+1)*math.pi/2
   outerarc=circle(outer,n,a,b);innerarc=list(reversed(circle(R,25,a,b)));extras.append(path('foreign_annulus_'+str(q),outerarc+innerarc))
  cases.append(run('foreign_annular_partition_R'+str(outer),base()+extras+pipes(),save=True,metadata={'true_disc_radius':R,'foreign_outer_radius':outer,'foreign_total_area':math.pi*(outer**2-R**2)}))
 bundle=path('foreign_annulus_single_path',[],role='protected');bundle['parts']=[]
 for q in range(4):
  a=q*math.pi/2;b=(q+1)*math.pi/2
  bundle['parts'].append(circle(5.,512,a,b)+list(reversed(circle(R,25,a,b))))
 cases.append(run('single_foreign_path_resizes_disc',base()+[bundle]+pipes(),save=True,metadata={'true_disc_radius':R,'foreign_outer_radius':5.}))
 for repeats in [1,8,32]:
  paths=[]
  for q in range(4):
   a=q*math.pi/2;b=(q+1)*math.pi/2
   outerarc=[pt for pt in circle(5.,25,a,b) for _ in range(repeats)]
   paths.append(path('foreign_repeat_'+str(q),outerarc+list(reversed(circle(R,25,a,b)))))
  rec=run('same_ink_vertex_repetition_'+str(repeats),base()+paths+pipes(),save=True)
  raw,_=pdf(base()+paths+pipes())
  with fitz.open(stream=raw,filetype='pdf') as d:rec['render_sha256']=hashlib.sha256(d[0].get_pixmap(matrix=fitz.Matrix(4,4),alpha=False).samples).hexdigest()
  cases.append(rec)
 for scale in [.1,.25,.5,2,5]:
  cases.append(run('clean_cm_scale_'+str(scale),base()+pipes(),scale=scale,cm=cmatrix(scale)))
  cases.append(run('sliver_cm_scale_'+str(scale),base()+[path('foreign_sliver',sliver)]+pipes(),scale=scale,cm=cmatrix(scale)))
 for angle in [30,90,173]:cases.append(run('sliver_rot_'+str(angle),base()+[path('foreign_sliver',sliver)]+pipes(),angle=angle,cm=cmatrix(1,angle)))
 cases.append(run('interleaved_foreign',base()[:2]+[path('foreign_stroke',[(6,4.5),(7,4.5)],fill=False)]+base()[2:]+pipes()))
 cases.append(run('valid_split_streams',base()+pipes(),split=2,save=True))
 cases.append(run('missing_layer',[dict(p,layer=None) for p in base()]+pipes()))
 cases.append(run('foreign_other_layer',base()+[path('foreign_sliver',sliver,layer='O')]+pipes()))
 cases.append(run('wrong_identity',base()+pipes(),wrong_type='ball'))
 cases.append(run('nested_form_present',base()+pipes(),extra_form=True))
 cases.append(run('reused_form_twice',base()+pipes(),extra_form=2))
 cases.append(run('reused_disc',base()+[path('foreign_duplicate_disc',circle(R))]+pipes()))
 # Same exact circle as an optional ring; ownership cannot infer whether it belongs to a foreign annotation.
 cases.append(run('nonuniform_cm',base()+pipes(),cm=cmatrix(sx=1.2,sy=.8)))
 outer=[pt for pt in circle(R,96) for _ in range(8)]
 inner=[(1.2+x,y) for x,y in circle(2.,96)]
 hollow=path('hollow_body',[],role='symbol',paint='f*');hollow['parts']=[outer,inner]
 rec=run('false_disc_tangent_hole',base()[:3]+[hollow]+pipes(),save=True,metadata={'expected':'refuse: claimed filled disc has a hole','true_disc_fill_fraction':1-2.**2/R**2})
 if rec['decision']=='accepted':rec['verdict']='UNSAFE TEMPLATE ACCEPTANCE'
 raw,_=pdf(base()[:3]+[hollow]+pipes())
 with fitz.open(stream=raw,filetype='pdf') as d:
  pix=d[0].get_pixmap(matrix=fitz.Matrix(10,10),alpha=False);rec['independent_hole_pixel_rgb']=list(pix.pixel(int((C[0]+1.2)*10),int((C[1]+.8)*10)))
 cases.append(rec)
 for height in [.02,.08,.2]:
  cases.append(run('fully_overlaid_thin_triangle_'+str(height),base()+[path('foreign_inner_triangle',[(R,0),(-R,0),(0,height)])]+pipes(),save=True))
 for ringradius in [3.3,3.8,4.0,4.09,4.2]:
  cases.append(run('foreign_ring_R'+str(ringradius),base()+[path('foreign_ring',circle(ringradius)+[circle(ringradius)[0]],fill=False)]+pipes()))
 cases.append(run('foreign_concentric_ring',base()+[path('foreign_ring',circle(R)+[circle(R)[0]],fill=False)]+pipes(),save=True))
 (OUT/'independent_adversarial.json').write_text(json.dumps(cases,indent=2,default=lambda x:x.tolist() if isinstance(x,np.ndarray) else x.item() if isinstance(x,np.generic) else str(x)))
 from collections import Counter
 print(json.dumps({'cases':len(cases),'verdicts':dict(Counter(c['verdict'] for c in cases))},indent=2))
 for c in cases:print(c['case'],c['verdict'],c.get('body_radius_pt'),c.get('protected_owned'),c.get('refusal','')[:100],flush=True)
