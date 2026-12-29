"""Biblioteca de escenas 3D del cuerpo humano. Cada función construye UNA escena y devuelve
(mover, vistas): mover(t, u) la anima (t = segundos, u = 0..1 dentro de la toma) y vistas son sus cámaras.
Vista: (descripción, cámara inicial, mira inicial, cámara final, mira final, foco inicial, foco final, lente, f)."""
from lib import *
import lib
R=dict(w=540,h=960,spp=6); Q=0
def orb(a,d,z): return (d*math.sin(a),-d*math.cos(a),z)
def corazon():
    s=reset(**R); world((.05,.012,.012),.6)
    lo=V(-1.5,-1.2,-2.7); h=.02 if not Q else .03; P=grid(lo,V(1.5,1.3,2.6),h)
    ven=smin(cone(P,(.15,.05,.22),(.62,-.2,-.88),.62,.25),cone(P,(-.3,-.25,.18),(.42,-.38,-.68),.48,.24),.1)
    atr=smin(ball(P,(-.72,.02,.42),(.36,.38,.42)),ball(P,(-.42,-.42,.68),(.24,.17,.15)),.12)
    atr=np.minimum(atr,smin(ball(P,(.68,-.08,.62),(.24,.2,.15)),ball(P,(.2,.45,.65),(.5,.38,.36)),.1))
    def chain(pts,r,n=22):
        c=curve(pts,n); r=np.broadcast_to(r,(n,)); d=None
        for i in range(n-1):
            q=cone(P,c[i],c[i+1],r[i],r[i+1]); d=q if d is None else smin(d,q,.02)
        return d
    pul=chain([(-.1,-.45,.45),(.08,-.42,.85),(.28,-.2,1.18),(.6,.05,1.32),(1.3,.2,1.38)],.2)
    pul=smin(pul,chain([(.25,-.1,1.15),(-.2,.3,1.15),(-1.3,.3,1.1)],.15),.08)
    aor=chain([(.0,0,.5),(-.2,-.12,1.05),(-.14,-.02,1.5),(.14,.16,1.75),(.42,.36,1.6),(.5,.7,1.0),(.0,1.0,-1.2),(-.1,1.0,-3)],.2,34)
    for x,y,dx in((-.1,.02,-.25),(.1,.14,0),(.3,.27,.25)): aor=smin(aor,chain([(x,y,1.75),(x+dx*.5,y,2.2),(x+dx,y,2.7)],.08,8),.08)
    vei=np.minimum(chain([(-.66,.1,.5),(-.64,.08,1.2),(-.6,.1,2.7)],.165,10),chain([(-.7,.2,.2),(-.68,.25,-.6),(-.68,.3,-1.7),(-.7,.3,-3)],.17,12))
    par=np.stack([ven,atr,pul,aor,vei],-1)
    F=smin(smin(smin(smin(ven,atr,.05),pul,.05),aor,.045),vei,.05)
    F=F+noise3(F.shape,.09/h,3)*.012+noise3(F.shape,.03/h,4)*.003
    v,f=iso(F,lo,h)
    smp=lambda A,q,o=1: map_coordinates(A,((q-lo)/h).T,order=o,mode='nearest')
    G=np.gradient(gaussian_filter(F,1.5),h)
    # coronarias
    paths=[]
    def walk(p,d,r,n,lvl,tgt=None):
        p=np.array(p,float); d=np.array(d,float); pts=[]; nb=0; wob=lib.rng.uniform(0,6)
        for i in range(n):
            for _ in range(3):
                g=np.array([smp(q,p[None])[0] for q in G]); g/=np.linalg.norm(g)+1e-9; p=p-g*(smp(F,p[None])[0]-r*.35)
            if smp(ven,p[None])[0]>.09: break
            pts.append(p.copy())
            if tgt is not None and i<n*.8:
                t=np.array(tgt)-p; d=d+.12*t/(np.linalg.norm(t)+.1)
            d=d-g*(d@g); d/=np.linalg.norm(d); sd=np.cross(g,d); d=d+sd*(.22*math.sin(i*.5+wob)+lib.rng.normal(0,.16))
            d/=np.linalg.norm(d); p=p+d*.028
            if lvl<3 and i>3 and i%(8+2*lvl)==0:
                nb+=1; e=1 if nb%2 else -1
                walk(p,d*.75+sd*e*.8,r*(.55 if lvl==0 else .5),int(n*(.55 if lvl==0 else .5)),lvl+1)
        if len(pts)>4:
            k=np.linspace(1,.25,len(pts)); k[:4]*=(.12,.5,.8,.95) if lvl==0 or r==.024 else 1; q=np.array(pts); q[1:-1]=(q[:-2]+q[1:-1]*2+q[2:])/4; paths.append((q,r*k,lvl))
    walk((.22,-.6,.45),(.2,-.2,-1),.036,58,0,(.72,-.4,-1.0))
    walk((-.45,-.62,.42),(-.4,.2,-1),.034,60,0,(-.1,-.55,-.7))
    walk((.6,-.35,.42),(.6,.1,-1),.030,46,0,(.85,-.1,-.6))
    walk((.0,-.72,.3),(.1,0,-1),.024,46,1,(.4,-.6,-.7))
    from scipy.spatial import cKDTree
    main=np.concatenate([q for q,r,l in paths if l<=1]); dm=cKDTree(main).query(v)[0]
    w=np.exp(-np.maximum(np.stack([smp(par[...,i],v) for i in range(5)],1),0)/.035); w/=w.sum(1)[:,None]+1e-9
    C=np.array([[.42,.045,.035],[.40,.07,.055],[.36,.10,.16],[.62,.17,.12],[.16,.09,.22]]); col=w@C
    nz=smp(noise3(F.shape,.05/h,9),v); groove=np.exp(-((v[:,2]-.42+.1*v[:,0])/.12)**2)*(w[:,0]+w[:,1])
    fat=np.clip(ss(.055-dm+nz*.03,0,.06)*.7+ss(groove+nz*.25,.6,1.1)*.8,0,1)*(1-w[:,3]-w[:,2]*.7)
    col=col*(1-fat[:,None])+fat[:,None]*V(.78,.42,.14)
    fg=((.02,.004,.005),6,14)
    M=mat('h',attr='Col',var=(5,.3),bump=((70,.18,'n'),(16,.3,'n')),rough=.33,coat=.55,rim=((1,.18,.08),.35,3),fog=fg)
    o=mesh('h',v,f,M,attrs={'Col':col})
    cv,cf=join([tube(q,r,8) for q,r,l in paths]); cc=np.concatenate([np.repeat((V(.55,.02,.02) if i%3 else V(.2,.05,.16))[None],len(q)*8,0) for i,(q,r,l) in enumerate(paths)])
    c=mesh('c',cv,cf,mat('c',attr='Col',rough=.25,coat=.8,rim=((1,.1,.05),.3,3)),attrs={'Col':cc})
    bv,bf=ico(5); mesh('bg',bv*V(7,6,8)*(1+.08*np.sin(bv@V(9,4,7))+.05*np.sin(bv@V(-5,14,9)))[:,None],bf[:,::-1],mat('bg',(.16,.02,.02),var=(.7,.6),bump=((1.5,.6,'n'),),rough=.4,coat=.3))
    area((-3,-3.5,3.5),(0,0,.2),2,300,(1,.86,.76)); area((3.4,1.6,2),(0,0,.3),1.6,420,(.45,.6,1)); area((-3.2,2,-.6),(0,0,0),1.6,260,(1,.25,.12)); area((1,-4,-3),(0,0,0),2,50,(1,.5,.4))
    D=dust(50,(-2,-3.6,-2),(2,1.5,2.5),.012,(1,.45,.25),1.5)
    def beat(x,t):
        ph=(t*1.3)%1; e=ss(ph,.05,.2)*(1-ss(ph,.3,.62)); a=ss(ph,.78,.9)*(1-ss(ph,.92,1.0))
        w=1-ss(x[:,2],.15,.75); A=1-ss(np.abs(x[:,2]-.5),.1,.4)
        c0=V(.2,-.1,.3); q=x-c0; k=1-.13*e*w-.05*a*A; q=q*np.c_[k,k,1-.09*e*w]
        th=.22*e*w*np.clip(-q[:,2],0,1.2); ca,sa=np.cos(th),np.sin(th)
        return c0+np.c_[q[:,0]*ca-q[:,1]*sa,q[:,0]*sa+q[:,1]*ca,q[:,2]]
    def mover(t,u): setv(o,beat(v,t)); setv(c,beat(cv,t)); drift(D,t)
    V_={'frente':('el corazón completo latiendo, de frente, con arterias y venas',orb(-.5,6.0,.75),(.05,-.1,.12),orb(.25,4.9,.35),(.14,-.1,.02),5.35,4.25,60,1.6),
        'vasos':('muy cerca: las arterias coronarias sobre el músculo del corazón',(.9,-3.3,.5),(.15,-.5,.15),(.5,-2.7,-.2),(.25,-.5,-.25),2.75,2.15,60,1.6),
        'arriba':('las grandes arterias que salen del corazón (aorta y pulmonar)',(-2.6,-3.6,2.3),(0,-.1,1.0),(-1.3,-3.6,1.9),(.1,-.1,.95),4.1,3.7,55,1.6),
        'punta':('la punta del corazón contrayéndose, vista desde abajo',(1.6,-3.6,-1.9),(.35,-.2,-.4),(.6,-3.7,-1.7),(.35,-.2,-.35),3.4,3.3,52,1.6)}
    return mover,V_
def rbcmesh(M,seg=48,rings=20):
    r=np.linspace(0,1,rings); z=.5*np.sqrt(np.clip(1-r*r,0,1))*(.207+2.003*r*r-1.123*r**4)*.78
    pr=np.r_[np.c_[r,z],np.c_[r,-z][::-1][1:]]; a=np.arange(seg)*2*np.pi/seg
    v=np.stack([pr[:,0,None]*np.cos(a),pr[:,0,None]*np.sin(a),np.repeat(pr[:,1,None],seg,1)],-1).reshape(-1,3)
    i,j=np.meshgrid(np.arange(len(pr)-1),np.arange(seg),indexing='ij'); k=(j+1)%seg
    return mesh('rbc',v,np.stack([i*seg+j,(i+1)*seg+j,(i+1)*seg+k,i*seg+k],-1).reshape(-1,4)[:, ::-1],M)
def sangre():
    s=reset(**R); world((.3,.04,.03),.25); fg=((.42,.03,.018),4,24)
    n,m=420,220; a=np.arange(m)*2*np.pi/m; y=np.linspace(-4,34,n)
    Y,A=np.meshgrid(y,a,indexing='ij'); g=noise3((n,m),(5,7),2); g2=noise3((n,m),(14,2.2),5)
    rr=3.1+.13*g+.10*g2+.18*np.sin(Y*.5+A); cx=.012*np.clip(Y,0,99)**1.8*.35; cz=.6*np.sin(Y*.12)
    v=np.stack([rr*np.cos(A)*.92+cx,Y,rr*np.sin(A)*1.15+cz],-1).reshape(-1,3)
    i,j=np.meshgrid(np.arange(n-1),np.arange(m),indexing='ij'); k=(j+1)%m
    mesh('w',v,np.stack([i*m+j,(i+1)*m+j,(i+1)*m+k,i*m+k],-1).reshape(-1,4),mat('w',(.55,.07,.05),var=(1.2,.35),bump=((3,.5,'v'),(18,.25,'n')),rough=.35,coat=.6,rim=((1,.2,.1),.25,2),fog=fg))
    M=mat('r',(.62,.018,.012),var=(2,.18),bump=((26,.05,'n'),),rough=.32,coat=.35,rim=((1,.12,.05),.55,2.6),fog=fg); base=rbcmesh(M); base.location=(0,-99,0)
    # leucocito
    wv,wf=ico(6); d=.09*np.sin(wv@V(11,5,8))*np.sin(wv@V(-6,12,5))+.06*np.sin(wv@V(19,-14,23))+.03*np.sin(wv@V(-37,28,31)); wb=mesh('wb',wv*(1+d)[:,None],wf,mat('wb',(.78,.72,.66),bump=((9,.6,'n'),(30,.3,'n')),rough=.45,coat=.2,rim=((1,.75,.6),.5,2.5),fog=fg)); wb.scale=(1.05,)*3
    g=np.random.default_rng(5); B=[]
    P=[]
    while len(P)<(170):
        q=V(g.uniform(-2.4,2.4),g.uniform(0,30),g.uniform(-3,3))
        if (q[0]/2.35)**2+(q[2]/2.95)**2>1: continue
        if all(np.linalg.norm(q-p)>.98 for p in P[-170:]): P.append(q)
    for q in P: B.append((inst(base.data,q,g.uniform(0,6,3),float(g.uniform(.5,.6))),q,g.uniform(-2.2,2.2,3),g.uniform(0,6,3),g.uniform(.85,1.15)))
    area((-1,-3.2,2),(0,8,0),2,170,(1,.85,.75)); area((1.5,9,2.3),(0,5,-1),1.5,260,(1,.6,.4)); area((.5,18,2.4),(0,12,-1),1.5,500,(1,.5,.3)); area((-1.8,4,-2),(0,6,1),1,120,(1,.4,.3))
    def path(q): yy=max(q[1],0); return (q[0]+.0042*yy**1.8,q[1],q[2]+.6*math.sin(q[1]*.12))
    def mover(t,u):
        for o,q,w,r0,sp in B:
            y=(q[1]-t*6.2*sp+1.6)%30-1.6; near=ss(y,3,-1); q2=V(q[0],y,q[2]); r=math.hypot(q2[0],q2[2])+1e-6
            if r<.95: q2[[0,2]]*=1+near*(.95/r-1)
            o.location=path(q2); o.rotation_euler=r0+w*t
        wb.location=path(V(.75,1.5+(8.5-t*4.6)%26,.75)); wb.rotation_euler=(t*.9,t*.4,0)
    V_={'viaje':('dentro de una arteria: glóbulos rojos que vienen hacia la cámara',(-.1,-2.6,.15),(.25,8,0),(.2,-2.6,.15),(.25,8,0),6.2,6.2,24,1.0),
        'cerca':('glóbulos rojos muy de cerca, dentro de la arteria',(-.6,-1.6,-.5),(.3,5,.3),(-.2,-1.4,-.2),(.3,5,.2),3.4,3.4,40,1.2),
        'lado':('la corriente de sangre vista desde abajo, junto a la pared del vaso',(-.9,-2.8,-1.5),(.5,6,1.1),(.5,-2.8,-1.4),(-.3,6,1.0),4.6,4.6,24,1.2)}
    return mover,V_
def neurona():
    s=reset(**R); world((.006,.012,.035),1); fg=((.006,.016,.05),7,17)
    from scipy.spatial import cKDTree
    def emit(N,L,co):
        a=N.new('ShaderNodeAttribute'); a.attribute_name='dist'; t=N.new('ShaderNodeValue'); t.name='T'
        def M(op,x,y=None):
            q=N.new('ShaderNodeMath'); q.operation=op
            for k,z in enumerate((x,y)):
                if z is None: continue
                if isinstance(z,(int,float)): q.inputs[k].default_value=z
                else: L.new(z,q.inputs[k])
            return q.outputs[0]
        d=M('SUBTRACT',a.outputs['Fac'],t.outputs[0]); f=M('PINGPONG',d,1.5); g=M('MULTIPLY',M('POWER',M('SUBTRACT',1,M('MULTIPLY',f,.6667)),26),3.2)
        return g,(1,.27,.04)
    mt=mat('n',(.10,.20,.42),var=(3,.4),bump=((9,.5,'n'),(38,.35,'n')),rough=.42,coat=.25,rim=((.25,.62,1),1.15,2.3),fog=fg,emit=emit)
    nuc=[]
    def cell(c,sc,seed,nd=8,hr=.028):
        g=np.random.default_rng(seed); parts=[]; ps=[]; ds=[]
        def grow(p,d,r,n,lvl,s0):
            pts=[p.copy()]; dd=[s0]; bi=g.integers(5,9)
            for i in range(n):
                d=d+g.normal(0,.17,3); d/=np.linalg.norm(d); p=p+d*.085; pts.append(p.copy()); s0+=.085; dd.append(s0)
                if i>2 and i%bi==bi-1 and lvl<3:
                    e=d+g.normal(0,.65,3); grow(p.copy(),e/np.linalg.norm(e),r*(1-.6*i/n)*.72,int((n-i)*.85)+3,lvl+1,s0)
            k=np.linspace(1,.32,len(pts)); q=np.array(pts); rr=np.maximum(r*k,.013)*(1+.16*np.sin(np.arange(len(pts))*1.9+seed)); parts.append(tube(q,rr,10)); ps.append(q); ds.append(np.array(dd))
            # espinas dendriticas
            for z in range(2,len(pts)-1):
                if g.random()<.6 and lvl>0:
                    e=g.normal(0,1,3); e/=np.linalg.norm(e); L_=rr[z]+g.uniform(.03,.06); parts.append(tube(np.array([pts[z],pts[z]+e*L_*.7,pts[z]+e*L_,pts[z]+e*(L_+.02)]),np.array([.006,.006,.015,.004]),6))
        for a in range(nd):
            e=g.normal(0,1,3)*V(1,.8,1.25); e[1]=abs(e[1])-.15; e/=np.linalg.norm(e); grow(e*.2,e,.085 if a else .10,int(g.integers(22,34)),0,.2)
        v,f=ico(5); w=np.ones(len(v))*.29
        for q in ps[:]:
            pass
        roots=[p[1]-0 for p in ps if np.linalg.norm(p[0])<.25]
        for q in roots:
            u=q/np.linalg.norm(q); w+=.20*np.exp((v@u-1)*16)
        w*=1+.05*np.sin(v@V(9,7,-5))
        parts.insert(0,(v*w[:,None],np.c_[f,f[:,2]]))
        vv,ff=join(parts); D=cKDTree(np.concatenate(ps)).query(vv)
        dist=np.concatenate(ds)[D[1]]; dist[:len(v)]=.2+(v@V(.7,.1,.7))*.55
        ff=[tuple(dict.fromkeys(x)) for x in ff.tolist()]
        m=bpy.data.meshes.new('n'); m.from_pydata(vv.tolist(),[],ff); m.update(); m.polygons.foreach_set('use_smooth',np.ones(len(m.polygons),bool))
        at=m.attributes.new('dist','FLOAT','POINT'); at.data.foreach_set('value',dist.astype(np.float32)); m.materials.append(mt)
        inst(m,c,g.uniform(-.4,.4,3),sc); 
        return parts
    cell((0,0,0),1.25,3,10); cell((1.7,2.0,1.9),1.1,11); cell((-1.7,2.4,-1.6),1.15,12); cell((-1.5,3.6,2.4),1.1,13); cell((1.6,3.2,-2.2),1.1,14); cell((.2,5.5,.3),1.3,15); cell((2.8,6,-.2),1.3,17); cell((-3,6,.6),1.3,18)
    area((-3,-3,3),(0,0,0),2,130,(.6,.8,1)); area((2.5,3,-2),(0,0,0),2,200,(.5,.25,1)); area((2,-1,3),(0,0,0),1,80,(.3,.9,1))
    D=dust(120,(-3,-3,-4),(3,7,4),.012,(.35,.7,1),2.5)
    def mover(t,u): mt.node_tree.nodes['T'].outputs[0].default_value=.2+t*2.26; drift(D,t,(0,0,.05))
    V_={'centro':('una neurona entre muchas, con impulsos eléctricos que recorren sus ramas',orb(-.35,4.4,.5),(0,0,.05),orb(.2,3.0,-.15),(0,0,.05),4.1,2.75,38,1.1),
        'red':('la red de neuronas del cerebro, encendiéndose',(-2.2,-4.6,1.4),(.3,2,.2),(-.6,-4.4,1.0),(.3,2,.1),5.2,4.9,30,1.6),
        'rama':('un impulso eléctrico corriendo por la rama de una neurona, muy cerca',(1.5,-1.9,1.5),(.5,.25,.7),(1.8,-1.7,1.9),(.75,.3,1.0),2.5,2.4,42,1.4)}
    return mover,V_
def pulmon():
    s=reset(**R); world((.09,.03,.045),.7); fg=((.13,.032,.045),5,13)
    g=np.random.default_rng(4); h=.022 if not Q else .034; lo=V(-1.7,-1.3,-2.3); P=grid(lo,V(1.7,1.5,2.4),h)
    br=[]; sacs=[]
    def b(p,d,L,r,l):
        q=p+d*L; m=(p+q)/2+g.normal(0,.05,3); br.append((p,m,r,r*.95)); br.append((m,q,r*.95,r*.85))
        if l==0: sacs.append((q+d*.24,d)); return
        for sgn in(-1,1):
            ax=np.cross(d,g.normal(0,1,3)); ax/=np.linalg.norm(ax); e=d*.75+sgn*ax*.72; b(q,e/np.linalg.norm(e),L*.8,r*.76,l-1)
    trunk=[(V(0,.2,2.6),V(0,.1,1.1),.2,.17),(V(0,.1,1.1),V(-.35,0,.55),.16,.12),(V(0,.1,1.1),V(.5,.05,.75),.15,.11),(V(-.35,0,.55),V(-.62,-.15,.1),.12,.09),(V(-.35,0,.55),V(.0,-.3,-.25),.12,.09),(V(.5,.05,.75),V(.78,.1,.25),.11,.09),(V(.0,-.3,-.25),V(-.42,-.25,-.75),.09,.075),(V(.0,-.3,-.25),V(.45,-.2,-.6),.09,.075)]; br+=trunk; sacs+=[(V(-.70,-.2,-.12),0),(V(.88,.12,.0),0),(V(-.50,-.28,-1.02),0),(V(.55,-.22,-.88),0),(V(.12,.45,-.35),0)]
    A=np.full(P.shape[:3],9,np.float32); T=A.copy()
    def sub(p,r):
        a=np.maximum(((p-r-lo)/h).astype(int),0); e=np.maximum(((p+r-lo)/h).astype(int)+1,0); return tuple(slice(x,y) for x,y in zip(a,e))
    cen=[]
    for p,d in sacs:
        n=20; k=np.arange(n)+.5; ph=np.arccos(1-2*k/n); th=np.pi*(1+5**.5)*k; dirs=np.c_[np.cos(th)*np.sin(ph),np.sin(th)*np.sin(ph),np.cos(ph)]
        for u in dirs:
            c=p+u*.27*g.uniform(.9,1.1); r=g.uniform(.145,.185); cen.append(c); S=sub(c,r+.15)
            if min(A[S].shape)==0: continue
            A[S]=smin(A[S],ball(P[S],c,r),.018)
    for p,q,r1,r2 in br: T=smin(T,cone(P,p,q,r1,r2),.05)
    F=smin(A,T,.05)+noise3(A.shape,.05/h,1)*.004; v,f=iso(F,lo,h)
    smp=lambda X,q: map_coordinates(X,((q-lo)/h).T,order=1,mode='nearest'); tw=ss(smp(A,v)-smp(T,v),0,.05)
    col=V(.80,.30,.27)*(1-tw[:,None])+tw[:,None]*V(.72,.42,.36)
    # red capilar: voronoi sobre superficie
    def cap(N,L,co): return 0.0,(1,0,0)
    M=mat('a',attr='Col',var=(4,.2),bump=((60,.12,'n'),(12,.2,'n')),rough=.3,coat=.6,sss=0,rim=((1,.45,.35),.5,2.4),fog=fg)
    Tn=M.node_tree; N_=Tn.nodes; L=Tn.links; Pn=[n for n in N_ if n.type=='BSDF_PRINCIPLED'][0]; src=Pn.inputs['Base Color'].links[0].from_socket
    ats=N_.new('ShaderNodeAttribute'); ats.attribute_name='rest'; at2=N_.new('ShaderNodeAttribute'); at2.attribute_name='sac'
    nz=N_.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value=7; L.new(ats.outputs['Vector'],nz.inputs['Vector'])
    mx=N_.new('ShaderNodeVectorMath'); mx.operation='MULTIPLY_ADD'; mx.inputs[1].default_value=(.09,)*3; L.new(nz.outputs['Color'],mx.inputs[0]); L.new(ats.outputs['Vector'],mx.inputs[2])
    vo=N_.new('ShaderNodeTexVoronoi'); vo.feature='DISTANCE_TO_EDGE'; vo.inputs['Scale'].default_value=11; L.new(mx.outputs[0],vo.inputs['Vector'])
    mr=N_.new('ShaderNodeMapRange'); mr.interpolation_type='SMOOTHSTEP'; mr.inputs[1].default_value=.13; mr.inputs[2].default_value=.05; L.new(vo.outputs[0],mr.inputs[0])
    mm=N_.new('ShaderNodeMath'); mm.operation='MULTIPLY'; L.new(mr.outputs[0],mm.inputs[0]); L.new(at2.outputs['Fac'],mm.inputs[1])
    sp=N_.new('ShaderNodeTexNoise'); sp.inputs['Scale'].default_value=1.3; L.new(ats.outputs['Vector'],sp.inputs['Vector']); cr=N_.new('ShaderNodeValToRGB'); cr.color_ramp.elements[0].position=.46; cr.color_ramp.elements[1].position=.54; cr.color_ramp.elements[0].color=(.10,.06,.38,1); cr.color_ramp.elements[1].color=(.55,.012,.015,1); L.new(sp.outputs[0],cr.inputs[0])
    mi=N_.new('ShaderNodeMix'); mi.data_type='RGBA'; L.new(mm.outputs[0],mi.inputs[0]); L.new(src,mi.inputs[6]); L.new(cr.outputs[0],mi.inputs[7]); L.new(mi.outputs[2],Pn.inputs['Base Color'])
    bu=N_.new('ShaderNodeBump'); bu.inputs['Strength'].default_value=.9; bu.inputs['Distance'].default_value=.03; L.new(mm.outputs[0],bu.inputs['Height']); L.new(Pn.inputs['Normal'].links[0].from_socket,bu.inputs['Normal']); L.new(bu.outputs[0],Pn.inputs['Normal']); L.new(bu.outputs[0],Pn.inputs['Coat Normal'])
    o=mesh('a',v,f,M,attrs={'Col':col,'rest':v,'sac':1-tw})
    for p,sc,r in(((-2.6,3.5,.5),1.1,1),((2.5,4.2,-.4),1.2,2.4),((0,5.5,-1.6),1.3,4)): inst(o.data,p,(0,0,r),sc)
    area((-2.6,-3,2.5),(0,0,0),1.8,230,(1,.9,.82)); area((2.6,1.5,.5),(0,0,0),1.6,260,(1,.35,.3)); area((-2,2,-2),(0,0,0),1.6,200,(.5,.55,1))
    D=dust(70,(-2,-3,-3),(2,4,3),.006,(.9,.7,.6),1.2)
    sc_=np.array([p for p,_ in sacs]); from scipy.spatial import cKDTree; ix=cKDTree(sc_).query(v)[1]; ctr=sc_[ix]
    def mover(t,u): e=.5-.5*math.cos(t*3.4+.3); k=1+.15*e*(1-tw); setv(o,ctr+(v-ctr)*k[:,None]); drift(D,t,(0,0,-.25))
    V_={'racimos':('los alvéolos del pulmón inflándose, con sus capilares',orb(.45,5.6,-.1),(0,-.1,-.25),orb(-.3,3.9,-.6),(0,-.1,-.45),5.05,3.35,52,1.2),
        'cerca':('un solo racimo de alvéolos muy de cerca, respirando',(-1.6,-2.6,-.7),(-.5,-.3,-.95),(-.9,-2.3,-.8),(-.5,-.3,-.98),2.2,1.65,50,1.6),
        'bronquio':('el tubo del bronquio que se divide y lleva el aire',(1.3,-3.2,1.9),(.05,.05,.75),(.5,-3.0,1.3),(0,.05,.6),3.35,2.95,46,1.4)}
    return mover,V_
def defensa():
    s=reset(**R); world((.02,.045,.05),.8); fg=((.03,.085,.10),6,15)
    M=mat('m',(.74,.56,.60),var=(3,.25),bump=((7,.5,'n'),(24,.45,'n'),(70,.2,'n')),rough=.42,coat=.3,sss=.35,sssr=(.22,.10,.09),rim=((1,.72,.72),.7,2.3),fog=fg)
    h=.032 if not Q else .05; lo=V(-1.9,-1.6,-1.9); P=grid(lo,V(1.9,1.6,1.9),h); n1=noise3(P.shape[:3],.13/h,1); n2=noise3(P.shape[:3],.055/h,2)
    g=np.random.default_rng(3); ho=[None]
    # bacteria
    def rod(seed):
        q=np.random.default_rng(seed); c=curve([(-.34,0,0),(0,.03,.03),(.34,0,0)],26); x=np.linspace(-1,1,26); r=.135*np.sqrt(np.clip(1-np.abs(x)**6,0,1))+.002; parts=[tube(c,r,24)]
        for _ in range(150):
            i=q.integers(1,25); a=q.uniform(0,6.28); d=V(q.normal(0,.3)+(x[i]>.85)*1-(x[i]<-.85)*1,math.cos(a),math.sin(a)); d/=np.linalg.norm(d); b=c[i]+V(0,math.cos(a),math.sin(a))*r[i]*.95; parts.append(tube(np.array([b,b+d*.05,b+d*.09+q.normal(0,.012,3)]),np.array([.006,.005,.003]),5))
        for k in range(4):
            z=np.linspace(0,1,40); a=k*1.6; parts.append(tube(np.c_[-.34-z*1.0,.05*math.cos(a)+.07*z**.5*np.sin(z*16+a)+z*.2*math.cos(a),.05*math.sin(a)+.07*z**.5*np.cos(z*16+a)+z*.2*math.sin(a)],np.linspace(.011,.005,40),6))
        return join(parts)
    MB=mat('b',(.10,.42,.10),var=(6,.35),bump=((22,.5,'n'),(60,.3,'v')),rough=.35,coat=.4,rim=((.45,1,.25),.8,2.3),fog=fg)
    rv,rf=rod(1); base=mesh('rod',rv,rf,MB); base.location=(.62,-1.12,.42); base.rotation_euler=(.2,.5,.5); base.scale=(1.05,)*3
    ot=[inst(base.data,p,g.uniform(0,6,3),1.0) for p in((-1.1,-1.5,-1.35),(1.5,-.4,1.75),(-1.4,.3,1.8),(1.6,.4,-1.5),(2,2.6,.3),(-2.2,3,-.4),(.5,4,2.4),(-.9,4.5,-2.6))]
    ot0=[tuple(q.location) for q in ot]
    pd=[(g.normal(0,1,3)*V(1,.4,1),g.uniform(.10,.2)) for _ in range(13)]
    far=[]
    def shape(u):
        body=ball(P,(0,.35,0),(1.12,.95,1.15))+n1*.055
        t=V(.62,-1.12,.42); e=ss(u,-.15,.85); mouth=V(.36,-.35,.24)
        F=body
        for d,r in pd:
            d=d/np.linalg.norm(d); w=.12*math.sin(u*4+d[0]*9); c0=V(0,.35,0)+d*.85; F=smin(F,cone(P,c0,V(0,.35,0)+d*(1.28+w)+V(0,-.12,.06*math.sin(u*5+d[2]*7)),r,.05),.16)
        for k in range(7):
            a=k*2*math.pi/7+.4; ax=V(.55,-.75,.35); ax/=np.linalg.norm(ax); u1=np.cross(ax,(0,0,1)); u1/=np.linalg.norm(u1); u2=np.cross(ax,u1); s_=math.cos(a)*u1+math.sin(a)*u2
            p0=mouth+s_*.46; p1=mouth+s_*(.6-.1*e)+ax*(.28+.55*e); p2=t+s_*(.52-.42*e)+ax*(-.1+.42*e); F=smin(F,smin(cone(P,p0,p1,.2,.14),cone(P,p1,p1+(p2-p1)*(.15+.85*e),.14,.085),.05),.13)
        F=F+np.abs(n2)*-.022+n2*.008
        return iso(F,lo,h)
    area((-2.6,-3.4,3),(0,0,0),1.8,240,(1,.93,.85)); area((2.8,1.5,1.5),(0,0,0),1.6,330,(.3,.85,1)); area((-2.4,1.6,-2),(0,0,0),1.6,200,(.5,.4,1))
    v,f=ico(2); Mr=mat('r',(.6,.02,.015),rough=.35,coat=.3,rim=((1,.15,.06),.5,2.5),fog=fg); rb=rbcmesh(Mr); rb.location=(-2.1,3.6,1.6); rb.scale=(.8,)*3; r2=inst(rb.data,(2.0,4.6,-1.3),(1,.6,0),.9); r3=inst(rb.data,(-1.2,5.6,-2.2),(.4,1,0),.9)
    D=dust(70,(-3,-3,-3),(3,5,3),.006,(.5,.9,1),1.4)
    def mover(t,u):
        if ho[0]: m=ho[0].data; bpy.data.objects.remove(ho[0]); bpy.data.meshes.remove(m)
        v,f=shape(u); ho[0]=mesh('m',v,f,M)
        base.rotation_euler=(.2+.15*math.sin(u*14),.5+.12*math.sin(u*19),.5+.1*math.sin(u*23)); base.location=V(.62,-1.12,.42)+V(-.10,.24,-.06)*ss(u,.3,1)
        for k,(q,p) in enumerate(zip(ot,ot0)): q.location=V(*p)+V(math.sin(k),.3,math.cos(k*2))*t*.18; q.rotation_euler=(k+t*.3,k*2,k+t*.2)
        rb.rotation_euler=(1+t*.7,.4,t*.7); drift(D,t)
    V_={'ataque':('un glóbulo blanco atrapando y tragándose una bacteria',orb(.42,5.3,.75),(.1,-.15,.05),orb(-.03,4.2,.65),(.1,-.15,.1),4.25,3.15,50,2.6),
        'cerca':('la bacteria muy de cerca mientras el glóbulo blanco la rodea',(1.9,-3.4,1.3),(.5,-.9,.35),(1.3,-3.3,1.0),(.45,-.8,.35),2.9,2.6,55,2.6)}
    return mover,V_
def adn():
    s=reset(**R); world((.004,.01,.03),1); fg=((.006,.02,.055),5,15)
    v,f=ico(3); g=np.random.default_rng(2)
    def mm(n,c,rc): return mat(n,c,bump=((14,.12,'n'),),rough=.28,coat=.5,rim=(rc,.55,2.2),fog=fg)
    ms={'P':mm('P',(.95,.38,.05),(1,.6,.2)),'O':mm('O',(.05,.30,.62),(.3,.7,1)),'C':mm('C',(.10,.42,.60),(.3,.8,1)),
        'A':mm('A',(.75,.10,.28),(1,.35,.5)),'T':mm('T',(.80,.52,.08),(1,.75,.3)),'G':mm('G',(.12,.55,.30),(.4,1,.6)),'Y':mm('Y',(.38,.16,.75),(.7,.45,1))}
    me={k:mesh('s'+k,v,f,m).data for k,m in ms.items()}
    for o in list(bpy.context.scene.objects): o.location=(0,0,-999)
    pts={k:[] for k in me}
    dz=.17; tw=2*math.pi/10.5; nb=76
    pair={'A':'T','T':'A','G':'Y','Y':'G'}
    for b in range(nb):
        z=(b-nb/2)*dz; th=b*tw; k='ATGY'[g.integers(4)]
        for s_,kk,of in((1,k,0),(-1,pair[k],2.45)):
            th2=th+(0 if s_==1 else of); er=V(math.cos(th2),math.sin(th2),0); et=V(-math.sin(th2),math.cos(th2),0); ez=V(0,0,1)
            at=lambda r,t,zz: er*r+et*t+ez*(z+zz*s_)
            for t,r,q,zz,R_ in(('P',1.0,0,0,.105),('O',1.09,.08,.05,.075),('O',1.07,-.10,-.03,.075),('O',.95,.10,.07,.07),('O',.94,-.09,-.07,.07),('C',.86,.12,.11,.085),('C',.80,.03,.03,.085),('C',.80,-.10,.0,.085),('C',.70,-.08,-.06,.08),('O',.72,.07,-.02,.07)): pts[t].append((*at(r,q,zz),R_))
            # bases: anillos hacia la otra hebra
            m1=at(.64,0,0); oth=th+(of if False else (2.45 if s_==1 else 0)); er2=V(math.cos(oth),math.sin(oth),0); e_=er2*.64+ez*z-m1; Ln=np.linalg.norm(e_); e=e_/Ln; w=np.cross(ez,e); big=kk in 'AG'; half=.55 if big else .42
            cs=[(.14,.105,6)]+([(.30,.095,5)] if big else [])
            for cc,rad,nn in cs:
                for j in range(nn):
                    a=j*2*math.pi/nn+(.3 if nn==5 else 0); pts[kk].append((*(m1+e*(cc*Ln/.95+rad*math.cos(a))+w*rad*math.sin(a)),.062))
            pts[kk].append((*(m1+e*(half*Ln-.07)+w*.09),.05)); pts[kk].append((*(m1+e*(half*Ln-.07)-w*.09),.05))
    root=bpy.data.objects.new('root',None); bpy.context.scene.collection.objects.link(root)
    big={}
    for k,p in pts.items():
        p=np.array(p); vv=(p[:,None,:3]+v[None]*p[:,None,3:]).reshape(-1,3); ff=(f[None]+np.arange(len(p))[:,None,None]*len(v)).reshape(-1,3); big[k]=mesh('D'+k,vv,ff,ms[k]); big[k].parent=root
    for p,r,sc in(((-3,5,0),(.3,.5,0),1),((3.2,6.5,1),(-.2,-.6,1),1)):
        e=bpy.data.objects.new('e',None); bpy.context.scene.collection.objects.link(e); e.location=p; e.rotation_euler=r
        for o in big.values(): q=inst(o.data,(0,0,0)); q.parent=e
    area((-2.6,-3,2.5),(0,0,0),1.6,220,(.9,.95,1)); area((2.6,1.6,0),(0,0,0),1.6,380,(.25,.6,1)); area((-2.4,1.5,-2),(0,0,0),1.4,260,(1,.35,.6)); area((1.5,-3,-3),(0,0,0),1.5,70,(1,.7,.4))
    D=dust(110,(-3,-3,-4),(3,7,4),.011,(.45,.8,1),2.2); root.rotation_mode='XYZ'
    def mover(t,u): root.rotation_euler=(.12,.42-.08*t,.3+t*1.06); drift(D,t)
    V_={'helice':('la doble hélice del ADN girando',(-1.0,-3.6,-.8),(0,0,.05),(.1,-5.8,0),(0,0,.05),2.65,4.85,45,1.0),
        'letras':('las letras del ADN (los pares de bases) muy de cerca',(-.9,-2.5,.6),(.1,0,.3),(.4,-2.4,.2),(.05,0,.1),1.7,1.6,45,1.6)}
    return mover,V_
def ojo():
    s=reset(**R); world((.35,.4,.5),.25); g=np.random.default_rng(1)
    nr,na=(260,2400) if not Q else (120,1200); a=np.arange(na)*2*np.pi/na; t=np.linspace(0,1,nr); T,A=np.meshgrid(t,a,indexing='ij')
    def nz(sr,sa,sd): return noise3((nr,na),(sr*nr,sa*na),sd)
    warp=(nz(.10,.02,1)*.008*na).astype(int); ii=np.arange(nr)[:,None]; jj=np.arange(na)[None]
    fib=np.zeros((nr,na))
    for sa,w,sd in((.0009,.5,2),(.0022,.8,3),(.005,.7,4)): fib+=w*nz(.09,sa,sd)[ii,(jj+warp)%na]
    fib/=fib.std(); col_r=.30+.035*np.sin(A*9+1)+.03*np.sin(A*23)+.02*nz(.3,.004,8)  # collarete
    cry=np.clip(nz(.05,.012,7)-1.0,0,2)*np.exp(-((T-.45)/.2)**2)
    H=.020*fib*(.3+T*(1-T)*3)+.045*np.exp(-((T-col_r)/.05)**2)-.045*cry+.02*np.sin(T*42+nz(.3,.03,6)*1.2)*ss(T,.6,.8)
    inner=1-ss(T,col_r-.06,col_r+.12); k=np.clip(.5+.24*fib,0,1)[...,None]
    C=(V(.03,.12,.20)*(1-k)+k*V(.30,.58,.68)); C=C*(1-inner[...,None]*.85)+inner[...,None]*.85*(V(.20,.07,.015)*(1-k)+k*V(.80,.42,.10))
    C*=(1-.9*ss(T,.84,1.0))[...,None]; C*=(ss(T,-.02,.05))[...,None]; C*=(1-.6*np.clip(cry,0,1))[...,None]
    Ri=.50; zI=.80
    def pos(rp): 
        r=rp+(Ri-rp)*T; return np.stack([r*np.cos(A),-(zI+H*.75-.035*(1-T)*0+.03*(1-T)),r*np.sin(A)],-1).reshape(-1,3)
    i,j=np.meshgrid(np.arange(nr-1),np.arange(na),indexing='ij'); k2=(j+1)%na; F=np.stack([i*na+j,i*na+k2,(i+1)*na+k2,(i+1)*na+j],-1).reshape(-1,4)
    ir=mesh('iris',pos(.2),F,mat('iris',attr='Col',rough=.5,rim=None),attrs={'Col':C.reshape(-1,3)})
    v,f=tube(np.array([(0,-.70,0),(0,-.69,0)]),np.array([.5,.5]),64); blk=mat('blk',(.0,.0,.0),rough=1,spec=0)
    mesh('p',[(-.52,-.70,-.52),(.52,-.70,-.52),(.52,-.70,.52),(-.52,-.70,.52)],[(0,1,2,3)],blk,False)
    # esclera con hueco
    n=500 if not Q else 260; ph=np.linspace(math.asin(.485),2.2,n); th=np.arange(2*n)*np.pi/n; Ph,Th=np.meshgrid(ph,th,indexing='ij'); sv=np.stack([np.sin(Ph)*np.cos(Th),-np.cos(Ph),np.sin(Ph)*np.sin(Th)],-1).reshape(-1,3)
    ve=np.zeros(len(sv)); 
    from scipy.spatial import cKDTree
    pt=[];pw=[]
    def vein(p,d,r,n_,l):
        for q in range(n_):
            d=d+g.normal(0,.33,3); d-=p*(d@p); d/=np.linalg.norm(d); p=p+d*.018; p/=np.linalg.norm(p); pt.append(p.copy()); pw.append(r*(1-.6*q/n_))
            if l<2 and g.random()<.10: e=d+g.normal(0,.8,3); vein(p.copy(),e,r*.7,int(n_*.6),l+1)
    for q in range(34):
        b=g.uniform(0,6.28); p=V(.92*math.cos(b),-.38,.92*math.sin(b)); p/=np.linalg.norm(p); vein(p,V(0,-1,0)-V(math.cos(b),0,math.sin(b))*.5,g.uniform(.006,.012),int(g.integers(14,34)),0)
    d_,ix=cKDTree(np.array(pt)).query(sv); ve=1-ss(d_/np.array(pw)[ix],.5,1.5); lim=1-ss(Ph.ravel(),math.asin(.485),math.asin(.485)+.07)
    base=V(.80,.76,.72)-np.outer(ss(Ph.ravel(),.7,1.3),V(.05,.24,.26)); sc=base*(1-ve[:,None]*.75)+ve[:,None]*.75*V(.6,.05,.04); sc=sc*(1-lim[:,None])+lim[:,None]*V(.05,.09,.12)
    m=2*n; i,j=np.meshgrid(np.arange(n-1),np.arange(m),indexing='ij'); k2=(j+1)%m
    mesh('scl',sv,np.stack([i*m+j,(i+1)*m+j,(i+1)*m+k2,i*m+k2],-1).reshape(-1,4),mat('scl',attr='Col',bump=((9,.12,'n'),),rough=.3,coat=1),attrs={'Col':sc})
    # cornea
    r=np.linspace(0,.53,60); zc=.846+.17*np.clip(1-(r/.53)**2,0,1)**.8; th=np.arange(128)*2*np.pi/128
    cv=np.stack([r[:,None]*np.cos(th),-np.repeat(zc[:,None],128,1)+.075*0,r[:,None]*np.sin(th)],-1).reshape(-1,3); i,j=np.meshgrid(np.arange(59),np.arange(128),indexing='ij'); k2=(j+1)%128
    cm=bpy.data.materials.new('cor'); cm.use_nodes=True; T_=cm.node_tree; T_.nodes.clear(); O=T_.nodes.new('ShaderNodeOutputMaterial'); X=T_.nodes.new('ShaderNodeMixShader'); tr=T_.nodes.new('ShaderNodeBsdfTransparent'); gl=T_.nodes.new('ShaderNodeBsdfAnisotropic') if 0 else T_.nodes.new('ShaderNodeBsdfGlossy'); gl.inputs['Roughness'].default_value=.02; fr_=T_.nodes.new('ShaderNodeFresnel'); fr_.inputs[0].default_value=1.38
    for x,y in((fr_.outputs[0],X.inputs[0]),(tr.outputs[0],X.inputs[1]),(gl.outputs[0],X.inputs[2]),(X.outputs[0],O.inputs[0])): T_.links.new(x,y)
    co=mesh('cor',cv,np.stack([i*128+j,(i+1)*128+j,(i+1)*128+k2,i*128+k2],-1).reshape(-1,4)[:, ::-1],cm); co.visible_shadow=False
    # parpados
    h=.017 if not Q else .028; lo=V(-1.75,-1.5,-2.3); P=grid(lo,V(1.75,.2,2.3),h); X_,Y_,Z_=P[...,0],P[...,1],P[...,2]
    up=lambda x: .47*np.clip(1-(np.abs(x+.03)/1.05)**2.3,-1,1); dn=lambda x:-.47*np.clip(1-(np.abs(x-.03)/1.05)**2.1,-1,1)
    R_=np.linalg.norm(P,axis=-1); outer=R_-1.13
    face=(Y_+.60+.16*(X_**2)*.3-.30*np.exp(-((Z_-1.75)/.5)**2)*1.0+.10*np.exp(-((Z_+1.15)/.25)**2)*0)*-1
    skin=smin(outer,-(face)*1.0*-1*-1 if 0 else (-(Y_+.62-.26*np.exp(-((Z_-1.8)/.55)**2)*-1)),.22)
    crease=.055*np.exp(-((Z_-(up(X_)+.27))/.035)**2)+.022*np.exp(-((Z_-(dn(X_)-.20))/.03)**2)+.014*np.exp(-((Z_-(dn(X_)-.33))/.03)**2); skin=skin+crease
    op=np.maximum(Z_-up(X_),dn(X_)-Z_)  # <0 dentro de la abertura
    skin=-smin(-skin,op,.035); skin=np.maximum(skin,-(R_-1.015)); skin=skin+noise3(skin.shape,.06/h,3)*.0035
    v,f=iso(skin,lo,h); rd=np.minimum(np.abs(v[:,2]-up(v[:,0])),np.abs(v[:,2]-dn(v[:,0]))); wl=(1-ss(rd,.0,.09))
    sk=V(.62,.33,.22)*(1-wl[:,None]*.7)+wl[:,None]*.7*V(.66,.24,.19)
    mesh('lid',v,f,mat('lid',attr='Col',var=(5,.14),bump=((75,.35,'v'),(28,.3,'n'),(150,.2,'n')),rough=.42,coat=.12,sss=.25,sssr=(.09,.035,.02)),attrs={'Col':sk})
    L=[]
    for side,nn in((1,105),(-1,70)):
        for x in np.sort(g.uniform(-.96,.96,nn)):
            z=(up if side>0 else dn)(np.array(x)); r=1.10; y=-math.sqrt(max(r*r-x*x-z*z,.05)); p=V(x,y,float(z)+side*.012); ln=(g.uniform(.34,.50) if side>0 else g.uniform(.16,.25))*(.75+.3*(1-abs(x)))
            q=np.linspace(0,1,9)[:,None]; fan=x*.8+g.normal(0,.17); L.append(tube(p+q*V(fan,-1.0,-.25*side)*ln*.75+q**2*V(fan*.5,-.0,1.0*side)*ln*.8,np.linspace(.0095,.0012,9),6))
    lv,lf=join(L); mesh('lash',lv,lf,mat('lash',(.012,.007,.005),rough=.35))
    area((-1.6,-4.5,2.6),(0,-.8,0),1.1,150,(1,.97,.92)); area((3,-2.6,.4),(0,-.8,0),1.2,65,(.6,.8,1)); area((0,-3,-3),(0,-.8,0),1.5,25,(1,.8,.7))
    def mover(t,u): setv(ir,pos(.23-.10*ss(u,.15,.6)))
    V_={'entrar':('un ojo humano; la cámara se acerca hasta la pupila, que se cierra',(.35,-6.0,.12),(0,-.8,0),(0,-2.1,0),(0,-.8,0),5.2,1.3,70,2.8),
        'iris':('las fibras del iris muy de cerca',(-.5,-2.5,.35),(-.12,-.8,.05),(.2,-2.4,.25),(.05,-.8,.03),1.65,1.55,70,3.5),
        'lado':('el ojo y las pestañas vistos de lado',(-1.5,-5.6,.7),(0,-.8,0),(-.7,-4.9,.45),(0,-.8,0),4.8,3.95,70,3)}
    return mover,V_
TODAS=dict(corazon=corazon,sangre=sangre,neurona=neurona,pulmon=pulmon,defensa=defensa,adn=adn,ojo=ojo)
