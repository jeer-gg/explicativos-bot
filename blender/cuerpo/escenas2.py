"""Segunda parte de la biblioteca del cuerpo: cerebro, sinapsis, célula, hueso, músculo, piel, intestino,
estómago y oído. Mismo formato que escenas.py: cada función devuelve (mover, vistas)."""
from lib import *
from scipy.spatial import cKDTree
R=dict(w=540,h=960,spp=6); Q=0
def orb(a,d,z): return (d*math.sin(a),-d*math.cos(a),z)
def samp(A,q,lo,h): return map_coordinates(A,((q-lo)/h).T,order=1,mode='nearest')
def banda(shape,s,h,seed): 
    r=np.random.default_rng(seed).standard_normal(shape).astype(np.float32); g=gaussian_filter(r,s/h)-gaussian_filter(r,s*1.6/h); return g/g.std()
def nodo_mat(N,L,op,x,y=None):
    q=N.new('ShaderNodeMath'); q.operation=op
    for k,z in enumerate((x,y)):
        if z is None: continue
        if isinstance(z,(int,float)): q.inputs[k].default_value=z
        else: L.new(z,q.inputs[k])
    return q.outputs[0]
def pulso(periodo,fino,fuerza,color):
    """Luz que corre por el atributo 'dist' (nodo T = posición)."""
    def e(N,L,co):
        a=N.new('ShaderNodeAttribute'); a.attribute_name='dist'; t=N.new('ShaderNodeValue'); t.name='T'; M=lambda *x: nodo_mat(N,L,*x)
        f=M('PINGPONG',M('SUBTRACT',a.outputs['Fac'],t.outputs[0]),periodo/2)
        return M('MULTIPLY',M('POWER',M('SUBTRACT',1,M('MULTIPLY',f,2/periodo)),fino),fuerza),color
    return e
def luces(k=1,cal=(1,.92,.84),con=(.45,.65,1),bor=(1,.4,.3),c=(0,0,0)):
    area((-2.8,-3.6,3.2),c,2,240*k,cal); area((3.0,1.6,1.6),c,1.6,330*k,con); area((-2.6,1.8,-1.4),c,1.6,200*k,bor)
def cadena(P,pts,r,n=22,k=.02):
    c=curve(pts,n); r=np.interp(np.linspace(0,1,n),np.linspace(0,1,len(np.atleast_1d(r))),np.atleast_1d(r)); d=None
    for i in range(n-1):
        q=cone(P,c[i],c[i+1],r[i],r[i+1]); d=q if d is None else smin(d,q,k)
    return d
def bolas(n_mesh,pts,mt,sub=3):
    """Muchas esferas en una sola malla. pts: (x,y,z,r)."""
    v,f=ico(sub); p=np.asarray(pts,float); vv=(p[:,None,:3]+v[None]*p[:,None,3:]).reshape(-1,3); ff=(f[None]+np.arange(len(p))[:,None,None]*len(v)).reshape(-1,3)
    return mesh(n_mesh,vv,ff,mt)

def cerebro():
    reset(**R); world((.012,.012,.035),1); fg=((.014,.014,.045),6,15)
    h=.02 if not Q else .032; lo=V(-1.3,-1.65,-1.7); P=grid(lo,V(1.3,1.65,1.45),h); X,Y,Z=P[...,0],P[...,1],P[...,2]
    F=ball(P,(0,0,.22),(1.02,1.42,.98)); F=-smin(-F,Z+.32,.18)
    for s in(-1,1): F=smin(F,ball(P,(.62*s,-.28,-.30),(.42,.80,.34)),.09)
    F=F+.30*np.exp(-(X/.035)**2)*ss(Z,-.35,.0)
    n=banda(F.shape,.074,h,5); sur=np.exp(-(n/.24)**2); F=F+.115*sur+.006*banda(F.shape,.03,h,2)
    cb=np.maximum(ball(P,(.36,.92,-.58),(.50,.46,.38)),-9); cb=smin(cb,ball(P,(-.36,.92,-.58),(.50,.46,.38)),.05); cb=cb+.024*np.abs(np.sin(Z*34+Y*9))
    st=cadena(P,[(0,.45,-.2),(0,.55,-.75),(0,.72,-1.25),(0,.8,-1.9)],[.24,.27,.17,.15],12)
    G=np.minimum(F,smin(cb,st,.04)); v,f=iso(G,lo,h); a=samp(sur,v,lo,h)*(samp(F,v,lo,h)<samp(np.minimum(cb,st),v,lo,h))
    ve=np.exp(-(samp(banda(F.shape,.11,h,11),v,lo,h)/.07)**2)*(1-a)*.75; ve2=np.exp(-(samp(banda(F.shape,.15,h,21),v,lo,h)/.045)**2)*(1-a)*.6
    a=ss(a,.12,.75); col=V(.66,.25,.20)*(1-a[:,None])+a[:,None]*V(.16,.014,.014); col=col*(1-ve[:,None])+ve[:,None]*V(.52,.03,.03); col=col*(1-ve2[:,None])+ve2[:,None]*V(.22,.07,.20)
    def act(N,L,co):
        t=N.new('ShaderNodeValue'); t.name='T'; z=N.new('ShaderNodeTexNoise'); z.noise_dimensions='4D'; z.inputs['Scale'].default_value=2.3; z.inputs['Detail'].default_value=1; L.new(co,z.inputs['Vector']); L.new(t.outputs[0],z.inputs['W'])
        r=N.new('ShaderNodeMapRange'); r.interpolation_type='SMOOTHSTEP'; r.inputs[1].default_value=.60; r.inputs[2].default_value=.76; r.inputs[4].default_value=1.5; L.new(z.outputs[0],r.inputs[0]); return r.outputs[0],(1,.22,.02)
    M=mat('c',attr='Col',var=(5,.15),bump=((40,.14,'n'),(90,.08,'n')),rough=.42,coat=.3,rim=((1,.35,.28),.3,2.6),fog=fg,emit=act); mesh('c',v,f,M,attrs={'Col':col})
    luces(1.05,con=(.35,.55,1)); D=dust(80,(-3,-3,-3),(3,4,3),.009,(.6,.75,1),1.6)
    def mover(t,u): M.node_tree.nodes['T'].outputs[0].default_value=1+t*.55; drift(D,t)
    return mover,{'lado':('el cerebro completo visto de lado, con zonas que se encienden',orb(-1.25,7.6,.8),(0,.1,-.12),orb(-.75,6.3,.7),(0,0,-.08),6.5,5.0,50,2),
        'cerca':('los pliegues del cerebro muy de cerca, con sus vasos',(-2.6,-1.6,1.1),(-.3,-.2,.5),(-2.0,-2.0,1.5),(-.2,-.25,.6),1.95,1.75,50,2),
        'frente':('el cerebro visto de frente y desde arriba, con sus dos mitades',(-.9,-3.9,3.0),(0,-.1,.15),(.4,-3.8,3.1),(0,-.1,.15),3.7,3.7,48,2),
        'base':('la parte de atrás del cerebro, con el cerebelo y el tronco que baja a la médula',(-3.9,3.9,-1.0),(0,.35,-.35),(-3.1,4.5,-.9),(0,.4,-.4),4.4,4.5,50,2)}

def sinapsis():
    reset(**R); world((.012,.014,.05),1); fg=((.016,.018,.07),5.5,14); g=np.random.default_rng(3)
    h=.022 if not Q else .035; lo=V(-1.5,-1.4,-2.5); P=grid(lo,V(1.5,1.4,2.7),h); nz=noise3(P.shape[:3],.09/h,2)*.014
    b=smin(ball(P,(0,0,.86),(1.06,.95,.62)),cadena(P,[(0,.1,1.2),(.05,.15,1.9),(-.05,.2,3)],[.32,.27,.3],8),.35)+nz
    cas=np.maximum(np.abs(b+.045)-.045,-(P[...,1]+.30+.05*np.sin(P[...,0]*7+P[...,2]*5)))
    e=smin(ball(P,(0,.05,-1.42),(1.2,1.0,.60)),cadena(P,[(0,.05,-1.6),(.1,.1,-2.2),(0,.1,-3)],[.6,.4,.42],8),.3)+nz
    mb=mat('b',(.16,.22,.62),var=(4,.3),bump=((26,.35,'v'),(60,.2,'n')),rough=.38,coat=.3,rim=((.4,.6,1),.8,2.2),fog=fg)
    me_=mat('e',(.10,.38,.46),var=(4,.3),bump=((26,.35,'v'),(60,.2,'n')),rough=.38,coat=.3,rim=((.3,.95,1),.75,2.3),fog=fg)
    mesh('b',*iso(cas,lo,h),mb); mesh('e',*iso(e,lo,h),me_)
    mv=mat('ve',(.92,.44,.08),bump=((22,.4,'v'),),rough=.3,coat=.6,rim=((1,.7,.3),.6,2.3),fog=fg); iv,ff=ico(4); vb=mesh('vb',iv,ff,mv); vb.location=(0,0,-999); ves=[]
    while len(ves)<34:
        q=V(g.uniform(-.85,.85),g.uniform(-.28,.55),g.uniform(.42,1.25))
        if ((q-V(0,0,.86))/V(.92,.8,.50)).dot((q-V(0,0,.86))/V(.92,.8,.50))<.85 and all(np.linalg.norm(q-p)>.235 for p in ves): ves.append(q)
    vo=[inst(vb.data,q,sc=float(g.uniform(.095,.12))) for q in ves]; baja=[k for k,q in enumerate(ves) if q[2]<.66][:7]
    mr=mat('re',(.75,.16,.42),bump=((20,.3,'n'),),rough=.35,coat=.4,rim=((1,.45,.7),.7,2.2),fog=fg); prs=[]
    for x in np.arange(-.9,.95,.235):
        for y in np.arange(-.75,.6,.27):
            x_,y_=x+g.normal(0,.03),y+g.normal(0,.03); rr=1-(x_/1.2)**2-((y_-.05)/1)**2
            if rr>.12:
                z=-1.42+.60*math.sqrt(rr); 
                for s in(-1,1): prs.append(tube(np.array([(x_+s*.035,y_,z-.06),(x_+s*.042,y_,z+.05),(x_+s*.06,y_,z+.13),(x_+s*.062,y_,z+.15)]),np.array([.034,.04,.042,.012]),10))
    mesh('re',*join(prs),mr)
    mn=mat('ne',(1,.75,.25),emit=lambda N,L,c:(3.2,(1,.62,.15))); nb=mesh('nb',*ico(3),mn); nb.location=(0,0,-999); nt=[(inst(nb.data,(0,0,0),sc=float(g.uniform(.02,.032))),g.uniform(-.72,.72),g.uniform(-.65,.4),g.uniform(0,1),g.uniform(.45,.75)) for _ in range(120)]
    luces(1.05,cal=(.95,.95,1),con=(.4,.55,1),bor=(1,.35,.6))
    def mover(t,u):
        for k,o in enumerate(vo):
            q=ves[k]; w=V(math.sin(t*2+k),math.cos(t*1.7+k*2),math.sin(t*1.3+k*3))*.018; d=0
            if k in baja: d=min(1,((t*.55+baja.index(k)*.14)%1)*1.2)*(q[2]-.36)
            o.location=q+w-V(0,0,d)
        for o,x,y,f,vel in nt:
            s=(f+t*vel)%1; o.location=(x+.07*math.sin(s*9+f*20),y+.06*math.cos(s*8+f*30),.24-s*1.02+.35*(x*x)*.3)
    return mover,{'completa':('la conexión entre dos neuronas: bolsitas naranjas sueltan mensajeros que cruzan el espacio',orb(-.35,6.4,.5),(0,0,-.12),orb(.15,5.4,.2),(0,0,-.2),5.6,4.75,50,2),
        'espacio':('los mensajeros químicos cayendo sobre los receptores de la otra neurona, muy cerca',(-1.0,-2.9,-.2),(0,-.1,-.45),(.3,-2.8,-.3),(.05,-.1,-.5),2.5,2.4,45,2),
        'bolsitas':('las bolsitas llenas de mensajeros dentro de la punta de la neurona',(.9,-2.7,1.3),(0,-.1,.82),(.1,-2.5,1.0),(0,-.1,.78),2.6,2.25,46,2)}

def celula():
    reset(**R); world((.02,.045,.06),.9); fg=((.022,.055,.075),6,14); g=np.random.default_rng(5)
    h=.024 if not Q else .04; lo=V(-1.75,-1.75,-1.75); P=grid(lo,V(1.75,1.75,1.75),h); r=np.linalg.norm(P,axis=-1); nz=noise3(r.shape,.14/h,2)*.018
    cx=P@np.asarray(V(.28,-.80,.53)/np.linalg.norm(V(.28,-.80,.53)),np.float32)
    mem=np.maximum(np.abs(r+nz-1.55)-.06,cx-.30)
    mesh('mem',*iso(mem,lo,h),mat('mem',(.20,.50,.62),var=(3,.25),bump=((24,.45,'v'),(60,.15,'n')),rough=.35,coat=.4,rim=((.4,.9,1),.7,2.3),fog=fg))
    cit=np.maximum(r-1.47,cx+.38+nz*3); mesh('cit',*iso(cit,lo,h),mat('cit',(.16,.36,.46),var=(3,.4),bump=((14,.5,'n'),),rough=.4,coat=.4,rim=((.3,.8,1),.3,2.5),fog=fg))
    nc=V(-.22,-.18,.12); rn=np.linalg.norm(P-np.asarray(nc,np.float32),axis=-1); corte=(P-np.asarray(nc,np.float32))@np.asarray(V(.62,-.62,.48)/np.linalg.norm(V(.62,-.62,.48)),np.float32)
    nu=np.maximum(np.abs(rn+nz*.5-.60)-.035,corte-.26); nu2=np.maximum(rn-.55,corte-.12+nz*3)
    mesh('nu',*iso(nu,lo,h),mat('nu',(.42,.16,.58),bump=((15,.8,'v'),),rough=.35,coat=.4,rim=((.85,.5,1),.7,2.3),fog=fg)); mesh('nu2',*iso(nu2,lo,h),mat('nu2',(.55,.25,.66),var=(9,.5),bump=((12,.9,'n'),),rough=.45,rim=((.8,.5,1),.3,2.4),fog=fg))
    nl=bolas('nl',[(*(nc+V(.12,-.12,.09)),.2)],mat('nl',(.85,.28,.42),bump=((14,.7,'n'),),rough=.4,rim=((1,.6,.7),.6,2.2),fog=fg),4)
    er=np.abs(np.mod((rn+.05*np.sin(P[...,0]*9+P[...,2]*7)+.04*np.sin(P[...,2]*13)-.70)/.115,1)-.5)*.115-.024; er=np.maximum(er,np.maximum(rn-1.06,.68-rn)); er=np.maximum(er,np.maximum(P[...,0]+.10,cx+.10)); er=np.maximum(er,r-1.45)
    mesh('er',*iso(er,lo,h),mat('er',(.24,.42,.78),bump=((42,.5,'v'),),rough=.35,coat=.3,rim=((.5,.75,1),.6,2.3),fog=fg))
    hm=.013 if not Q else .02; lm=V(-.42,-.24,-.24); Pm=grid(lm,V(.42,.24,.24),hm); d=cone(Pm,(-.2,0,0),(.2,0,0),.17,.17); cr=np.abs(np.mod((Pm[...,0]+.012*np.sin(Pm[...,2]*30))/.068,1)-.5)*.068-.014; cr=np.maximum(cr,d+.03); cr=np.maximum(cr,np.where(np.mod(np.floor(Pm[...,0]/.068),2)>0,Pm[...,2]-.09,-Pm[...,2]-.09))
    mi=np.minimum(np.maximum(np.abs(d+.018)-.018,-(Pm[...,1]+.04)),np.maximum(cr,-(Pm[...,1]+.02))); mm=mesh('mi',*iso(mi,lm,hm),mat('mi',(.88,.30,.06),bump=((30,.25,'n'),),rough=.32,coat=.5,rim=((1,.6,.25),.6,2.3),fog=fg))
    ejes=[V(.72,-.42,-.12),V(.55,-.72,-.62),V(.98,-.05,.45),V(-.25,-.85,-.72),V(.12,-.75,-1.0),V(.45,.0,.92),V(-.85,-.55,-.55)]; mit=[]
    for k,q in enumerate(ejes): mit.append((mm if k==0 else inst(mm.data,(0,0,0)),q,(g.uniform(-.3,.3),g.uniform(-.7,.7),g.uniform(-.4,.4)),g.uniform(.78,1.0)))
    gol=[]
    for k in range(6):
        a=np.linspace(-1.0,1.0,26); rr=.34+.075*k; gol.append(tube(np.c_[.78+rr*np.sin(a)*.8,-.62+0*a,-.98+rr*np.cos(a)*.62-.02*k],.032*np.sqrt(np.clip(1-(a/1.03)**4,.05,1))+.004,12))
    gv,gf=join(gol); gv=gv*1.0; gv[:,1]=-.42+(gv[:,1]+.62)*4.2; mesh('go',gv+V(-.25,-.12,.32),gf,mat('go',(.90,.62,.16),bump=((26,.3,'n'),),rough=.32,coat=.4,rim=((1,.85,.4),.6,2.3),fog=fg))
    pts=[]
    while len(pts)<150:
        q=g.uniform(-1.4,1.4,3); 
        if np.linalg.norm(q)<1.38 and -.42<q@(V(.28,-.80,.53)/np.linalg.norm(V(.28,-.80,.53)))<-.2 and np.linalg.norm(q-nc)>.72: pts.append((*q,g.uniform(.022,.055)))
    bolas('vs',pts,mat('vs',(.35,.80,.45),rough=.3,coat=.5,rim=((.6,1,.7),.6,2.2),fog=fg))
    luces(1.1,con=(.35,.75,1),bor=(.8,.4,1)); D=dust(70,(-3,-3,-3),(3,4,3),.008,(.6,.9,1),1.4)
    def mover(t,u):
        for k,(o,q,r_,s) in enumerate(mit): o.location=q+V(math.sin(t*1.4+k*2),0,math.cos(t*1.2+k))*.025; o.rotation_euler=(r_[0]+.12*math.sin(t*1.5+k),r_[1]+.10*math.cos(t+k),r_[2]); o.scale=(s,)*3
        drift(D,t)
    return mover,{'completa':('una célula abierta por la mitad: núcleo, mitocondrias y todo lo que tiene dentro',orb(.05,6.6,2.9),(0,-.1,-.05),orb(.45,5.7,2.5),(0,-.1,-.05),6.3,5.3,50,2.4),
        'mitocondria':('la mitocondria, la central de energía de la célula, muy de cerca',(1.5,-2.5,.7),(.7,-.45,-.15),(1.0,-2.3,.4),(.7,-.45,-.14),2.2,1.85,48,2),
        'nucleo':('el núcleo de la célula abierto, donde se guarda el ADN',(.9,-2.5,1.4),(-.1,-.25,.15),(.3,-2.4,1.2),(-.12,-.25,.14),2.5,2.2,46,2)}

def hueso():
    reset(**R); world((.05,.02,.02),.9); fg=((.07,.022,.02),6,13); g=np.random.default_rng(8)
    h=.019 if not Q else .032; lo=V(-1.3,-1.3,-1.9); P=grid(lo,V(1.3,1.3,1.35),h); X,Y,Z=P[...,0],P[...,1],P[...,2]; r=np.hypot(X,Y)*(1+.05*np.cos(3*np.arctan2(Y,X))); nz=noise3(X.shape,.12/h,3)*.016
    n=banda(X.shape,.075,h,4); tr=(np.abs(n)-.42)*.055; tr=np.maximum(tr,r-.90); sh=np.abs(r+nz-1.0)-.125; F=smin(tr,sh,.03); F=np.maximum(F,Z-1.2)
    F=np.maximum(F,-np.maximum(Y+.28+.04*np.sin(X*6),-(Z+1.0+.12*np.sin(X*5+1))))
    v,f=iso(F,lo,h); w=ss(np.hypot(v[:,0],v[:,1]),.80,.92)[:,None]; mesh('h',v,f,mat('h',attr='Col',var=(5,.2),bump=((30,.3,'n'),(80,.2,'n')),rough=.45,coat=.2,sss=.15,sssr=(.12,.06,.04),rim=((1,.75,.55),.35,2.5),fog=fg),attrs={'Col':V(.80,.50,.36)*(1-w)+w*V(.84,.74,.58)})
    k=np.argwhere((np.abs(n)>1.15)&(r<.80)&(Y>-.22)&(Y<.25)&(Z<1.12)&(Z>-1.0)); k=k[g.permutation(len(k))[:1500]]; q=k*h+lo; sel=[]; T=None
    for x in q:
        if len(sel)<520 and (not sel or np.min(np.linalg.norm(np.array(sel)-x,axis=1))>.085): sel.append(x)
    sel=np.array(sel); ti=g.random(len(sel)); rad=g.uniform(.04,.062,len(sel))
    bolas('ro',np.c_[sel,rad][ti<.72],mat('ro',(.60,.02,.015),bump=((18,.3,'n'),),rough=.3,coat=.6,rim=((1,.2,.1),.5,2.3),fog=fg)); bolas('bl',np.c_[sel,rad*1.15][(ti>=.72)&(ti<.88)],mat('bl',(.80,.70,.72),bump=((24,.6,'n'),),rough=.4,coat=.3,rim=((1,.9,.9),.5,2.3),fog=fg)); bolas('am',np.c_[sel,rad*1.1][ti>=.88],mat('am',(.90,.58,.10),rough=.3,coat=.6,rim=((1,.8,.3),.5,2.3),fog=fg))
    vs=[]
    for s,c in((0,1),(1,2),(2,1)):
        a=-1.1+.9*s; z=np.linspace(-1.9,-.95,30); vs.append(tube(np.c_[1.15*np.sin(a+.12*np.sin(z*5)),-1.15*np.cos(a+.12*np.sin(z*5)),z],np.linspace(.045,.02,30),10))
    mesh('vs',*join(vs),mat('vs',(.5,.02,.02),rough=.3,coat=.6,rim=((1,.2,.1),.4,2.4),fog=fg))
    luces(1.05,con=(.55,.65,1),bor=(1,.35,.2)); D=dust(60,(-3,-3,-3),(3,3,3),.008,(1,.7,.5),1.2)
    def mover(t,u): drift(D,t)
    return mover,{'corte':('un hueso abierto: por fuera es duro y por dentro parece una esponja con médula roja',orb(-.45,7.0,2.0),(0,0,-.2),orb(.2,5.8,1.6),(0,0,-.15),6.4,5.2,50,2.4),
        'medula':('la médula del hueso, donde se fabrican las células de la sangre, muy de cerca',(-.6,-2.5,.5),(0,-.2,.2),(.3,-2.0,.2),(.1,-.2,.05),2.15,1.65,46,2)}

def musculo():
    reset(**R); world((.05,.015,.015),.9); fg=((.075,.018,.018),6,13); g=np.random.default_rng(4)
    fib=[]; rf=.165
    for a in range(-3,4):
        for b in range(-3,4):
            x=(a+b*.5)*rf*2.02; y=b*rf*1.75; d=math.hypot(x,y)
            if d<1.05: fib.append((x,y,.35+1.15*(1-d/1.1)+g.uniform(-.15,.15)))
    mm=mat('fi',attr='Col',bump=((30,.25,'n'),),rough=.33,coat=.5,rim=((1,.35,.25),.45,2.4),fog=fg); vv=[];ff=[];cc=[];o=0; seg=26
    for x,y,top in fib:
        z=np.arange(-2.6,top,.012); w=np.sin(z*2*np.pi/.105+g.uniform(0,.8)); th=np.arange(seg)*2*np.pi/seg; rr=rf*(.94+.028*w); rr=np.r_[rr,rf*.86,rf*.6,rf*.3,.001]; z=np.r_[z,top+.012,top+.016,top+.018,top+.019]
        wob=.02*np.sin(z*2.2+x*5); c=np.stack([x+wob[:,None]+rr[:,None]*np.cos(th),y+rr[:,None]*np.sin(th),np.repeat(z[:,None],seg,1)],-1).reshape(-1,3); vv.append(c)
        k=np.r_[.5+.5*w,.2,.0,.1,.1][:,None]; co=V(.30,.022,.02)*(1-k)+k*V(.74,.17,.12); co[-4:]=V(.80,.30,.24); cc.append(np.repeat(co,seg,0))
        i,j=np.meshgrid(np.arange(len(z)-1),np.arange(seg),indexing='ij'); q=(j+1)%seg; ff.append(np.stack([i*seg+j,i*seg+q,(i+1)*seg+q,(i+1)*seg+j],-1).reshape(-1,4)+o); o+=len(c)
    fv=np.concatenate(vv); fo=mesh('fi',fv,np.concatenate(ff),mm,attrs={'Col':np.concatenate(cc)})
    # puntas: manojo de miofibrillas en cada corte
    mp=[]
    for x,y,top in fib:
        for k in range(19):
            a=k*2.4; rr=rf*.80*math.sqrt((k+.5)/19); zz=top+g.uniform(.05,.16); mp.append(tube(np.array([(x+rr*math.cos(a),y+rr*math.sin(a),top-.05),(x+rr*math.cos(a),y+rr*math.sin(a),zz),(x+rr*math.cos(a),y+rr*math.sin(a),zz+.012)]),np.array([.026,.026,.008]),8))
    pv,pf=join(mp); po=mesh('mp',pv,pf,mat('mp',(.85,.34,.26),rough=.35,coat=.4,rim=((1,.6,.45),.5,2.3),fog=fg))
    # funda abierta
    n,m=120,220; z=np.linspace(-2.6,-.75,n); a=np.linspace(0,2*np.pi,m,endpoint=False); Zz,A=np.meshgrid(z,a,indexing='ij'); bor=-.75+.16*np.sin(A*3+1)+.07*np.sin(A*7); Zz=-2.6+(Zz+2.6)/(1.85)*(bor+2.6); rr=1.24+.02*np.sin(A*18)+.015*np.sin(Zz*9+A*4)+.10*ss(Zz,-1.2,-.7)
    s1=np.stack([rr*np.cos(A),rr*np.sin(A),Zz],-1); s2=np.stack([(rr-.05)*np.cos(A),(rr-.05)*np.sin(A),Zz],-1)[::-1]; sv=np.concatenate([s1,s2]).reshape(-1,3); i,j=np.meshgrid(np.arange(2*n-1),np.arange(m),indexing='ij'); q=(j+1)%m
    so=mesh('fu',sv,np.stack([i*m+j,i*m+q,(i+1)*m+q,(i+1)*m+j],-1).reshape(-1,4),mat('fu',(.80,.52,.46),var=(4,.2),bump=((16,.3,'n'),(50,.2,'n')),rough=.35,coat=.45,rim=((1,.7,.6),.45,2.4),fog=fg))
    cp=[]
    for k in range(9):
        a0=k*.7+g.uniform(0,.3); z=np.linspace(-1.2,.55-.2*g.random(),70); aa=a0+.35*np.sin(z*2.4+k)+.12*np.sin(z*7+k); cp.append(tube(np.c_[1.10*np.cos(aa),1.10*np.sin(aa),z],np.linspace(.032,.010,70),8))
    cv,cf=join(cp); co=mesh('cp',cv,cf,mat('cp',(.55,.012,.012),rough=.25,coat=.8,rim=((1,.15,.08),.4,2.5),fog=fg))
    luces(1.1,con=(.5,.6,1),bor=(1,.3,.2)); D=dust(60,(-3,-3,-3),(3,3,3),.008,(1,.6,.5),1.2)
    def contrae(x,t): e=.5-.5*math.cos(t*4.2); y=x.copy(); y[:,2]=-2.6+(x[:,2]+2.6)*(1-.13*e); y[:,:2]*=1+.09*e*np.exp(-((x[:,2]+.3)/1.0)**2)[:,None]; return y
    def mover(t,u):
        for o,v in((fo,fv),(po,pv),(so,sv),(co,cv)): setv(o,contrae(v,t))
        drift(D,t)
    return mover,{'haz':('un músculo por dentro: cientos de fibras en un manojo que se contrae',orb(-.55,7.0,2.9),(0,0,-.1),orb(.0,5.9,2.5),(0,0,-.05),6.5,5.4,50,2.2),
        'fibras':('las fibras del músculo muy de cerca, con sus rayas, acortándose',(-1.4,-2.7,1.1),(-.1,-.5,.1),(-.5,-2.7,1.0),(0,-.5,.05),2.5,2.25,46,2)}

def piel():
    reset(**R); world((.25,.28,.33),.45); fg=((.13,.15,.18),7,15); g=np.random.default_rng(6)
    h=.02 if not Q else .034; lo=V(-1.5,-.95,-2.3); P=grid(lo,V(1.5,1.0,.25),h); X,Y,Z=P[...,0],P[...,1],P[...,2]
    n2=noise3(X.shape,.09/h,1); sup=.05*np.sin(X*3+1)+.012*n2; cel=banda(X.shape,.05,h,3); alto=sup-.03*np.exp(-(cel/.3)**2)
    F=np.maximum(np.maximum(Z-alto,-(Y+.75)),np.maximum(np.abs(X)-1.4,np.maximum(Y-.9,-(Z+1.35+.05*n2)))); F=F+.004*n2
    v,f=iso(F,lo,h); lim=-.20+.055*np.sin(v[:,0]*16)+.02*np.sin(v[:,0]*37); a=ss(v[:,2],lim-.012,lim+.012)[:,None]; b=ss(v[:,2],-.075,-.055)[:,None]
    col=V(.78,.30,.24)*(1-a)+a*V(.62,.22,.15); col=col*(1-b)+b*V(.74,.44,.32); mesh('p',v,f,mat('p',attr='Col',var=(6,.2),bump=((26,.35,'n'),(70,.25,'v')),rough=.42,coat=.2,sss=.15,sssr=(.1,.04,.03),rim=((1,.6,.45),.25,2.6),fog=fg),attrs={'Col':col})
    gr=[]
    while len(gr)<330: 
        q=V(g.uniform(-1.35,1.35),g.uniform(-.68,.5),g.uniform(-2.9,-1.4)); r=g.uniform(.12,.21)
        if all(np.linalg.norm(q-V(*p[:3]))>.62*(r+p[3]) for p in gr[-330:]) or g.random()<.004: gr.append((*q,r))
        
    bolas('gr',gr,mat('gr',(.95,.46,.05),var=(3,.15),bump=((9,.25,'n'),),rough=.28,coat=.6,sss=.1,sssr=(.1,.06,.02),rim=((1,.85,.45),.5,2.4),fog=fg),4)
    pe=[];fo=[];bu=[]
    for x,y,s in((-.92,-.74,1),(-.05,-.74,.9),(.80,-.74,1.05),(-.5,-.2,1),(.4,-.3,.9),(1.15,-.1,1),(-1.1,.2,1),(.0,.35,1),(.75,.4,1),(-.55,.6,1)):
        z=np.linspace(-1.12*s,.95+.2*s,46); c=np.c_[x+.16*(z+1.12)+.07*z*np.abs(z),np.full(46,y)+.0*z,z]; pe.append(tube(c,np.r_[np.full(30,.036),np.linspace(.036,.005,16)],12)); m=z<-.01
        if y<-.7: fo.append(tube(c[m],.075+.012*np.sin(np.arange(m.sum())*.9),14)); bu.append((c[0][0]-.01,y,c[0][2]-.01,.135))
    mesh('pe',*join(pe),mat('pe',(.055,.028,.016),bump=((60,.3,'n'),),rough=.35,coat=.4,rim=((1,.8,.6),.15,2.5),fog=fg)); mesh('fo',*join(fo),mat('fo',(.80,.40,.34),bump=((22,.4,'n'),),rough=.35,coat=.4,rim=((1,.6,.5),.4,2.4),fog=fg)); bolas('bu',bu,mat('bu',(.66,.22,.26),bump=((12,.4,'n'),),rough=.35,coat=.4,rim=((1,.5,.5),.4,2.4),fog=fg),4)
    def ov(x,z,k): 
        s=np.linspace(0,1,240); a=s*2*np.pi*6; c=np.c_[x+.17*np.cos(a)*(.6+.4*np.sin(s*23)),-.80+.05*np.sin(a*1.7),z+.15*np.sin(a*1.13)*(.6+.4*np.cos(s*17))]; t=np.linspace(0,1,50); d=np.c_[x+.05*np.sin(t*22)*(1-t*.5)+c[-1][0]*0,np.full(50,-.77),z+.1+(-.02-z-.1)*t]; return [tube(c,.036,10),tube(d,.028,10)]
    mesh('su',*join(ov(.42,-1.0,0)+ov(-.48,-1.05,1)),mat('su',(.55,.35,.72),rough=.3,coat=.6,rim=((.85,.65,1),.5,2.3),fog=fg))
    rj=[];az=[]
    for lst,zz,dy in((rj,-1.24,-.80),(az,-1.31,-.78)):
        x=np.linspace(-1.4,1.4,90); lst.append(tube(np.c_[x,np.full(90,dy),zz+.03*np.sin(x*5+zz*9)],.04,12))
        for k in range(9):
            x0=-1.25+k*.31+(.08 if lst is az else 0); t=np.linspace(0,1,40); H=g.uniform(.72,.95); lst.append(tube(np.c_[x0+.09*np.sin(t*6+k)*t,np.full(40,dy+.01),zz+H*t],np.linspace(.024,.009,40),8))
    mesh('rj',*join(rj),mat('rj',(.62,.015,.015),rough=.28,coat=.7,rim=((1,.2,.1),.4,2.4),fog=fg)); mesh('az',*join(az),mat('az',(.09,.12,.48),rough=.28,coat=.7,rim=((.4,.5,1),.4,2.4),fog=fg))
    luces(1.15,con=(.7,.8,1),bor=(1,.75,.55),c=(0,0,-.7))
    def mover(t,u): pass
    return mover,{'corte':('la piel cortada en capas: pelos con su raíz, vasos, glándulas de sudor y grasa',orb(-.45,6.2,1.7),(0,-.2,-.75),orb(.15,5.5,1.2),(0,-.2,-.78),5.7,4.95,50,3),
        'raiz':('la raíz de un pelo dentro de la piel, muy de cerca',(-.9,-3.2,-.3),(-.55,-.75,-.75),(-.3,-3.0,-.5),(-.45,-.75,-.8),2.5,2.25,46,2.4),
        'arriba':('la superficie de la piel con los pelos saliendo, a ras',(-1.7,-2.3,.75),(.1,0,.12),(-1.0,-2.5,.6),(.1,0,.12),2.3,2.25,42,2.2)}

def intestino():
    reset(**R); world((.20,.05,.035),.6); fg=((.12,.03,.021),4.5,13); g=np.random.default_rng(2)
    seg,nr=22,26; th=np.arange(seg)*2*np.pi/seg; vv=[];ff=[];bs=[];cc=[];o=0
    suelo=lambda x,y: .13*x*x+.14*np.sin(y*.9)+.05*np.sin(x*3+y)
    for a in range(-10,11):
        for b in range(0,34):
            x=(a+.5*(b%2))*.40+g.normal(0,.035); y=-1.5+b*.34+g.normal(0,.035); L=g.uniform(.95,1.3); r=g.uniform(.125,.155); s=np.linspace(0,1,nr); rr=r*(1.25-.35*ss(s,0,.35))*np.sqrt(np.clip(1-np.clip((s-.82)/.18,0,1)**2,0,1))+.001; rr*=1+.05*np.sin(s*26+a)
            c=np.stack([x+rr[:,None]*np.cos(th),y+rr[:,None]*np.sin(th),np.repeat((s*L)[:,None],seg,1)],-1).reshape(-1,3); c[:,2]+=suelo(x,y)-.08; vv.append(c); bs.append(np.repeat(np.c_[s,np.full(nr,x),np.full(nr,y)],seg,0)); k=ss(s,.1,.95)[:,None]; cc.append(np.repeat(V(.40,.03,.028)*(1-k)+k*V(.80,.24,.15),seg,0))
            i,j=np.meshgrid(np.arange(nr-1),np.arange(seg),indexing='ij'); q=(j+1)%seg; ff.append(np.stack([i*seg+j,i*seg+q,(i+1)*seg+q,(i+1)*seg+j],-1).reshape(-1,4)+o); o+=len(c)
    v=np.concatenate(vv); B=np.concatenate(bs); ob=mesh('vi',v,np.concatenate(ff),mat('vi',attr='Col',var=(5,.2),bump=((75,.35,'v'),(24,.25,'n')),rough=.36,coat=.45,rim=((1,.55,.4),.55,2.3),fog=fg),attrs={'Col':np.concatenate(cc)})
    x,y=np.meshgrid(np.linspace(-6,6,90),np.linspace(-4,14,120),indexing='ij'); p=np.stack([x,y,suelo(x,y)],-1).reshape(-1,3); i,j=np.meshgrid(np.arange(89),np.arange(119),indexing='ij'); mesh('su',p,np.stack([i*120+j,(i+1)*120+j,(i+1)*120+j+1,i*120+j+1],-1).reshape(-1,4),mat('su',(.42,.06,.05),bump=((8,.5,'n'),),rough=.4,coat=.4,fog=fg))
    NU=[]
    for c,n in(((1,.72,.15),36),((.35,.85,.30),24),((.95,.93,.85),22)):
        m=mesh('nu',*ico(3),mat('nu',c,bump=((9,.4,'n'),),rough=.3,coat=.6,rim=(c,.7,2),fog=fg)); m.location=(0,0,-999)
        for _ in range(n): NU.append((inst(m.data,(0,0,0),sc=float(g.uniform(.035,.085))),V(g.uniform(-2.2,2.2),g.uniform(-1,8),g.uniform(.75,2.4)),g.uniform(0,6)))
    area((-2,-2.5,4.5),(0,1.5,.8),2.4,330,(1,.88,.78)); area((3,5,4),(0,3,.5),2.4,520,(1,.55,.4)); area((-3,6,3),(0,3,.5),2,320,(1,.75,.4)); area((1.5,-2.5,1.2),(0,1,.5),1,40,(1,.5,.4))
    def mover(t,u):
        s=B[:,0]**2; w=v.copy(); w[:,0]+=s*.20*np.sin(t*2.6+B[:,2]*1.3+B[:,1]*.5); w[:,1]+=s*.13*np.cos(t*2.1+B[:,1]*1.7+B[:,2]*.4); w[:,2]-=s*.03; setv(ob,w)
        for o,q,f in NU: o.location=(q[0]+.12*math.sin(t*1.5+f),q[1]-t*.35,q[2]-.10*t+.06*math.sin(t*2+f*3))
    return mover,{'campo':('el interior del intestino: miles de deditos (vellosidades) que se mecen y atrapan nutrientes',(-.6,-3.4,3.2),(.1,1.2,.4),(.3,-2.7,2.8),(.1,1.3,.4),3.9,3.6,34,1.6),
        'ras':('entre los deditos del intestino, a ras, con nutrientes flotando',(-.4,-2.6,1.35),(.2,1.5,.95),(.2,-2.2,1.25),(.2,1.5,.95),2.4,2.2,38,1.6)}

def estomago():
    reset(**R); world((.10,.03,.02),.8); fg=((.20,.055,.03),4.5,14); g=np.random.default_rng(9)
    n,m=300,360; y=np.linspace(-4,9,n); A=np.arange(m)*2*np.pi/m; Y,T=np.meshgrid(y,A,indexing='ij'); nz=noise3((n,m),(16,5),1); n2=noise3((n,m),(4,3),2); pl=np.abs(np.sin(T*7+.6*np.sin(Y*1.1)+nz*.55)); rr=(2.45-.05*(Y-2)**2*.35)-.42*(1-pl)**1.4*.9-.20*pl**3+.03*n2; rr=np.maximum(rr,.25)*np.sqrt(np.clip(1-(np.clip(Y-4.5,0,9)/4.45)**2,0.0001,1))
    v=np.stack([rr*np.cos(T),Y,rr*np.sin(T)*1.05],-1).reshape(-1,3); k=(ss(pl,.1,.8)).reshape(-1,1); i,j=np.meshgrid(np.arange(n-1),np.arange(m),indexing='ij'); q=(j+1)%m
    pa=mesh('pa',v,np.stack([i*m+j,(i+1)*m+j,(i+1)*m+q,i*m+q],-1).reshape(-1,4)[:, ::-1],mat('pa',attr='Col',var=(3,.25),bump=((9,.45,'v'),(30,.3,'n')),rough=.28,coat=.8,rim=((1,.45,.3),.3,2.4),fog=fg),attrs={'Col':V(.78,.30,.22)*(1-k)+k*V(.52,.10,.08)})
    ny,nx=170,150; x=np.linspace(-2.6,2.6,nx); yy=np.linspace(-4,8,ny); Xx,Yy=np.meshgrid(x,yy,indexing='ij'); base=np.stack([Xx,Yy,np.full_like(Xx,-1.05)],-1).reshape(-1,3); i,j=np.meshgrid(np.arange(nx-1),np.arange(ny-1),indexing='ij')
    ac=mesh('ac',base,np.stack([i*ny+j,(i+1)*ny+j,(i+1)*ny+j+1,i*ny+j+1],-1).reshape(-1,4),mat('ac',(.52,.44,.05),var=(1.6,.35),bump=((7,.12,'n'),),rough=.07,coat=1,rim=((.9,.85,.2),.25,2),fog=fg))
    mb=mat('bu',(.75,.68,.20),rough=.05,coat=1,rim=((1,.95,.45),.9,2),fog=fg); bb=mesh('bu',*ico(4),mb); bb.location=(0,0,-999); BU=[(inst(bb.data,(0,0,0)),g.uniform(-1.7,1.7),g.uniform(-1.2,5),g.uniform(0,1),g.uniform(.04,.15),g.uniform(.7,1.5)) for _ in range(75)]
    CO=[]
    for c,k in(((.80,.52,.24),4),((.35,.52,.12),3),((.70,.16,.08),3)):
        w,f=ico(4); w=w*(1+.16*np.sin(w@V(4,3,5))+.08*np.sin(w@V(-9,8,6)))[:,None]*V(1,.8,.7); m_=mesh('co',w,f,mat('co',c,var=(4,.3),bump=((9,.7,'n'),(26,.4,'n')),rough=.4,coat=.5,rim=((1,.8,.5),.35,2.4),fog=fg)); m_.location=(0,0,-999)
        for _ in range(k): CO.append((inst(m_.data,(0,0,0),sc=float(g.uniform(.2,.36))),g.uniform(-1.4,1.4),g.uniform(-.4,4.2),g.uniform(0,6)))
    area((-.8,-2.6,1.7),(0,2,-.6),1.6,230,(1,.88,.75)); area((1.0,3.2,1.8),(0,2,-1),1.6,300,(1,.62,.40)); area((-1.2,5.6,1.2),(0,3,-1),1.3,210,(1,.8,.35))
    def mover(t,u):
        z=.06*np.sin(Xx*2.3+t*3)+.05*np.sin(Yy*2.0-t*2.5+Xx)+.02*np.sin(Xx*6+Yy*5+t*5); w=base.copy(); w[:,2]+=z.ravel(); setv(ac,w); c=1-.07*(.5+.5*np.sin(v[:,1]*1.2-t*2.6)); vv=v.copy(); vv[:,0]*=c; vv[:,2]=np.where(v[:,2]>-1.2,v[:,2]*c,v[:,2]); setv(pa,vv)
        for o,x_,y_,f,r,vel in BU: s=(f+t*vel)%1; o.location=(x_,y_,-1.10+.10*s); k=r*(.3+.7*s)*(1 if s<.94 else .01); o.scale=(k,k,k*.8)
        for o,x_,y_,f in CO: o.location=(x_+.06*math.sin(t+f),y_,-1.05+.06*math.sin(t*2.2+f)); o.rotation_euler=(f+.2*math.sin(t*1.5+f),f*2,f+t*.25)
    return mover,{'interior':('dentro del estómago: el ácido burbujea y deshace trozos de comida',(-.3,-3.2,.55),(.05,2.0,-.45),(.2,-2.5,.35),(.05,2.0,-.45),4.0,3.6,30,1.8),
        'acido':('el ácido del estómago burbujeando sobre la comida, muy de cerca',(-.8,-1.9,-.25),(.2,1.0,-.95),(-.2,-1.6,-.3),(.2,1.0,-.95),2.6,2.3,40,1.8)}

def oido():
    reset(**R); world((.02,.03,.055),1); fg=((.025,.04,.075),6,14)
    h=.021 if not Q else .034; lo=V(-1.7,-1.35,-1.5); P=grid(lo,V(2.1,1.5,2.4),h); nz=noise3(P.shape[:3],.10/h,2)*.010
    th=np.linspace(0,2*np.pi*2.6,84); rr=1.02*np.exp(-.118*th); c=np.c_[-rr*np.cos(th)*1.0-.15,-.08-.052*th*1.0,-rr*np.sin(th)*1.0-.05]; ra=np.linspace(.36,.13,84); D_=None
    for i in range(83):
        a=np.maximum(((np.minimum(c[i],c[i+1])-.55-lo)/h).astype(int),0); b=np.maximum(((np.maximum(c[i],c[i+1])+.55-lo)/h).astype(int),0); S=tuple(slice(p,q) for p,q in zip(a,b))
        if D_ is None: D_=np.full(P.shape[:3],2,np.float32)
        D_[S]=smin(D_[S],cone(P[S],c[i],c[i+1],ra[i],ra[i+1]),.012)
    ve=ball(P,(.10,.15,.78),(.50,.42,.42)); ve=smin(ve,cadena(P,[tuple(c[0]),(-1.0,.0,.45),(-.45,.1,.75)],[.36,.34,.34],8),.12); can=None
    for ej,(u1,u2,ce) in enumerate((((1,0,0),(0,0,1),(.62,.2,1.35)),((.2,.95,0),(0,.1,1),(.35,.75,1.25)),((.95,.3,0),(-.2,.9,.3),(.85,.55,.85)))):
        a=np.linspace(0,2*np.pi,40); u1,u2,ce=map(np.array,(u1,u2,ce)); p=ce+.56*(np.cos(a)[:,None]*u1+np.sin(a)[:,None]*u2)
        for i in range(39): q=cone(P,p[i],p[i+1],.105,.105); can=q if can is None else np.minimum(can,q)
    F=smin(smin(D_,ve,.09),can,.07)+nz; v,f=iso(F,lo,h); d,ix=cKDTree(c).query(v); dist=th[ix]/(2*np.pi)*1.0; far=ss(samp(ve,v,lo,h)-samp(D_,v,lo,h),-.02,.06); w=far[:,None]
    def lum(N,L,co):
        a=N.new('ShaderNodeAttribute'); a.attribute_name='lum'; return nodo_mat(N,L,'MULTIPLY',a.outputs['Fac'],2.6),(.05,.38,1)
    M=mat('o',attr='Col',var=(4,.15),bump=((20,.25,'n'),(60,.2,'n')),rough=.36,coat=.35,sss=.1,sssr=(.1,.06,.05),rim=((1,.75,.6),.5,2.4),fog=fg,emit=lum); oo=mesh('o',v,f,M,attrs={'Col':V(.72,.36,.24)*(1-w)+w*V(.74,.30,.24),'lum':np.zeros(len(v))})
    g=np.random.default_rng(1); ne=[]
    for k in range(46):
        a=k*2.4; r=.24*math.sqrt((k+.5)/46); s=np.linspace(0,1,40); ne.append(tube(np.c_[-.15+r*math.cos(a)+s*2.6+.10*np.sin(s*5+k)*s,.25+r*math.sin(a)*.7+s*.9+0*s,-.05-.95*s**1.4+r*math.sin(a+1)],.028,8))
    mesh('ne',*join(ne),mat('ne',(.92,.68,.20),rough=.33,coat=.5,rim=((1,.9,.5),.5,2.3),fog=fg))
    luces(1.05,con=(.35,.6,1),bor=(.6,.45,1)); D=dust(70,(-3,-3,-3),(3,4,3),.008,(.6,.8,1),1.4)
    def mover(t,u): q=(t*1.5+.35)%2.9; oo.data.attributes['lum'].data.foreach_set('value',((np.exp(-((dist-q)/.13)**2)+.45*np.exp(-np.clip(q-dist,0,9)/.25)*(dist<q))*far).astype(np.float32)); oo.data.update(); drift(D,t)
    return mover,{'caracol':('el caracol del oído: el sonido viaja por la espiral convertido en luz',orb(-.5,6.6,1.0),(.05,0,.35),orb(.0,5.6,.7),(.05,0,.35),5.9,4.95,50,2.2),
        'espiral':('la espiral del oído muy de cerca, con el sonido recorriéndola',(-1.1,-3.1,.5),(-.15,-.4,-.05),(-.3,-2.9,.2),(-.15,-.4,-.05),2.5,2.2,46,2)}

TODAS=dict(cerebro=cerebro,sinapsis=sinapsis,celula=celula,hueso=hueso,musculo=musculo,piel=piel,intestino=intestino,estomago=estomago,oido=oido)
