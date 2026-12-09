"""Orbitarium: offline native astronomy exhibit and physics lab."""
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
import json
import math as M
from pathlib import Path
import queue
import random
import threading
import time
import tkinter as tk
from tkinter import ttk
import webbrowser
import physics as p
import tours

ASSETS=Path(__file__).resolve().parent/'assets'
BG='#0b1020'; PANEL='#141c31'; INK='#f3f4fa'; MUTED='#aebcd7'; ACCENT='#89f3d4'; CANVAS='#070b17'
GROUPS=['Solar System','Exoplanets','Galaxies','Nebulae','Black holes']
COLORS=dict(sun='#ffbe65',mercury='#a6a0a5',venus='#dab384',earth='#5d9aff',moon='#afbbd2',mars='#f68e68',jupiter='#eac293',saturn='#f1d09a',uranus='#85dedb',neptune='#6289ec')
RADII=dict(sun=17,mercury=4,venus=6,earth=7,moon=4,mars=5,jupiter=12,saturn=10,uranus=8,neptune=8)
HOLE={'id':'black-hole','name':'Schwarzschild lab','group':'Black holes','summary':'Vary the impact parameter of a light ray near an ideal spherical black hole. Compare the ray’s capture or escape with the analytic critical value.','facts':{'Model':'Schwarzschild spacetime: no spin or electric charge','Event horizon':'1 rₛ','Photon sphere':'1.5 rₛ (unstable circular path for light)','ISCO':'3 rₛ for massive test particles on circular orbits','Critical impact parameter':'(3√3/2) rₛ ≈ 2.598 rₛ','Clock ratio':'√(1 − rₛ/r), stationary observer versus one far away','Ray equation':'u″ + u = 3u²/2, where u = rₛ/r; RK4 integration in azimuth'},'sources':[{'label':'Sean Carroll: Lecture Notes on General Relativity, Schwarzschild geodesics','url':'https://arxiv.org/abs/gr-qc/9712019'},{'label':'NASA scientific visualization','url':p.GR},{'label':'EHT observations via ESO','url':p.EHT}]}

def load(name, default):
    path=ASSETS/name
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default

def shade(color,n):
    col=tuple(int(color[i:i+2],16) for i in (1,3,5))
    return '#%02x%02x%02x' % tuple(min(255,int(c*n)) for c in col)

class Orbitarium:
    def __init__(self,root):
        self.root=root
        self.gallery=load('images.json',{}); self.textures=load('textures.json',{})
        self.rows=load('catalog.json',[])+[HOLE]
        self.byid={x['id']:x for x in self.rows}
        self.studies=load('studies.json',[])
        self.group='Solar System'
        self.selected='earth'
        self.date=max(p.FIRST,min(p.LAST,(datetime.now(timezone.utc).replace(tzinfo=None)-p.J2000).total_seconds()/86400))
        self.yaw=.2; self.tilt=.93; self.zoom=1
        self.running=False; self.last=time.monotonic()
        self.drag=None
        self.job_queue=queue.Queue(); self.busy=False; self.revision=0
        self.gpu=None;self.gpudir=None;self.gputime=0.;self.gpuseen=None
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.cache_key=None; self.curves={}
        rng=random.Random(42)
        self.stars=[(rng.random(),rng.random(),rng.choice([1,1,1,2]),rng.choice(['#172239','#253451','#354564','#7d8eaf'])) for _ in range(270)]
        self.hits=[]
        root.title('Orbitarium | Universe Atlas & Physics Lab')
        root.configure(bg=BG)
        root.geometry('1250x800')
        root.minsize(1000,650)
        self.style()
        self.build()
        self.set_group(self.group)
        self.root.after(34,self.tick)
        self.root.bind('<Escape>',lambda _:self.reset_camera())

    def style(self):
        s=ttk.Style(); s.theme_use('clam')
        s.configure('.',background=PANEL,foreground=INK,font=('TkDefaultFont',10))
        s.configure('TFrame',background=PANEL)
        s.configure('TButton',background='#253656',foreground=INK,padding=(8,5),bordercolor='#314365')
        s.map('TButton',background=[('active','#344c74'),('disabled',PANEL)],foreground=[('disabled','#929bb3')])
        s.configure('Action.TButton',background='#226552',foreground='#ffffff')
        s.map('Action.TButton',background=[('active','#347d67')])
        s.configure('TCombobox',fieldbackground='#23334f',background='#23334f',arrowcolor=INK,foreground=INK)
        s.map('TCombobox',fieldbackground=[('readonly','#23334f')],foreground=[('readonly',INK)])
        s.configure('TEntry',fieldbackground='#23334f',foreground=INK,insertcolor=INK)
        s.configure('TCheckbutton',background=PANEL,foreground=INK)
        s.configure('Horizontal.TScale',background=PANEL,troughcolor='#23334f')

    def lab(self,parent,value,size=10,fg=INK,bg=PANEL,bold=False,**kwargs):
        return tk.Label(parent,text=value,font=('TkDefaultFont',size,'bold' if bold else 'normal'),bg=bg,fg=fg,justify='left',**kwargs)

    def button(self,parent,text,action,main=False):
        return ttk.Button(parent,text=text,command=action,style='Action.TButton' if main else 'TButton')

    def build(self):
        top=tk.Frame(self.root,bg=BG,padx=18,pady=10);top.pack(fill='x')
        self.lab(top,'ORBITARIUM',21,INK,BG,True).pack(side='left')
        self.lab(top,'   UNIVERSE ATLAS  /  PHYSICS LAB',9,ACCENT,BG,True).pack(side='left')
        self.button(top,'Studies',self.open_studies).pack(side='right',padx=4)
        self.button(top,'Open GPU view',self.open_gpu,True).pack(side='right',padx=4)
        self.button(top,'Exhibit tour',self.exhibit,True).pack(side='right',padx=4)
        bar=ttk.Frame(self.root,padding=(12,6));bar.pack(fill='x',padx=12,pady=(0,8))
        for group in GROUPS:
            self.button(bar,group,lambda g=group:self.set_group(g)).pack(side='left',padx=3)
        self.scene_flag=self.lab(bar,'',9,ACCENT,bold=True);self.scene_flag.pack(side='right',padx=5)
        body=tk.Frame(self.root,bg=BG); body.pack(fill='both',expand=True,padx=12,pady=(0,12))
        body.rowconfigure(0,weight=1);body.columnconfigure(1,weight=1)
        left=ttk.Frame(body,padding=8);left.grid(row=0,column=0,sticky='nsew',padx=(0,7))
        self.lab(left,'OBJECT INDEX',9,ACCENT,bold=True).pack(anchor='w',pady=(0,7))
        self.search=tk.StringVar(); self.search.trace_add('write',lambda *_:self.rebuild())
        box=ttk.Entry(left,textvariable=self.search,width=21);box.pack(fill='x',pady=(0,6))
        self.listing=tk.Listbox(left,width=21,bg=PANEL,fg=INK,selectbackground='#345779',selectforeground='white',highlightthickness=0,relief='flat',activestyle='none',exportselection=False)
        self.listing.pack(fill='both',expand=True);self.listing.bind('<<ListboxSelect>>',self.on_list)
        self.lab(left,'Type to filter objects',8,MUTED).pack(anchor='w',pady=(6,0))
        mid=ttk.Frame(body);mid.grid(row=0,column=1,sticky='nsew')
        self.info=self.lab(mid,'',10,ACCENT,bold=True,anchor='w',wraplength=670);self.info.pack(fill='x',padx=9,pady=7)
        self.scene=tk.Canvas(mid,background=CANVAS,highlightthickness=0,takefocus=True)
        self.scene.pack(fill='both',expand=True)
        self.scene.bind('<Configure>',lambda _:self.redraw())
        self.scene.bind('<ButtonPress-1>',self.down);self.scene.bind('<B1-Motion>',self.move);self.scene.bind('<ButtonRelease-1>',self.up)
        self.scene.bind('<MouseWheel>',lambda e:self.magnify(1.14 if e.delta>0 else 1/1.14))
        self.scene.bind('<Button-4>',lambda _:self.magnify(1.14));self.scene.bind('<Button-5>',lambda _:self.magnify(1/1.14))
        self.scene.bind('<Left>',lambda _:self.turn(-.12));self.scene.bind('<Right>',lambda _:self.turn(.12))
        self.scene.bind('<Up>',lambda _:self.turn(0,.12));self.scene.bind('<Down>',lambda _:self.turn(0,-.12))
        cam=ttk.Frame(mid,padding=(8,5));cam.pack(fill='x')
        for label,command in [('−',lambda:self.magnify(1/1.2)),('+',lambda:self.magnify(1.2)),('Reset view',self.reset_camera)]:
            self.button(cam,label,command).pack(side='left',padx=2)
        self.lab(cam,'Drag to orbit  ·  Wheel to zoom',9,MUTED).pack(side='right',padx=2)
        self.controls=ttk.Frame(mid,padding=(8,4));self.controls.pack(fill='x')
        self.solar_controls();self.black_controls()
        right=ttk.Frame(body,padding=9);right.grid(row=0,column=2,sticky='nsew',padx=(7,0))
        self.lab(right,'OBJECT BRIEF',9,ACCENT,bold=True).pack(anchor='w',pady=(0,5))
        self.title=self.lab(right,'',15,bold=True,anchor='w',wraplength=230);self.title.pack(fill='x')
        read=ttk.Frame(right);read.pack(fill='both',expand=True,pady=(7,4))
        self.detail=tk.Text(read,width=33,height=10,wrap='word',bg=PANEL,fg=INK,relief='flat',highlightthickness=0,padx=3,pady=2,font=('TkDefaultFont',10),state='disabled')
        scroll=ttk.Scrollbar(read,command=self.detail.yview);self.detail.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y'); self.detail.pack(side='left',fill='both',expand=True)
        self.detail.tag_config('fact',foreground=ACCENT,spacing1=4)
        self.photo=self.button(right,'Observation image',self.open_photo);self.photo.pack(fill='x',pady=2)
        self.src=self.button(right,'Sources for this object',self.open_sources);self.src.pack(fill='x',pady=2)
        self.button(right,'Ask local AI guide',self.open_ai,True).pack(fill='x',pady=(2,0))

    def solar_controls(self):
        self.sol=ttk.Frame(self.controls);self.sol.pack(fill='x')
        self.play=self.button(self.sol,'Play',self.toggle);self.play.pack(side='left',padx=2)
        self.date_text=tk.StringVar(value=p.date_for(self.date))
        box=ttk.Entry(self.sol,textvariable=self.date_text,width=13);box.pack(side='left',padx=4);box.bind('<Return>',lambda _:self.change_date())
        self.button(self.sol,'Set date',self.change_date).pack(side='left',padx=2)
        self.speed=tk.StringVar(value='30 days/s')
        ttk.Combobox(self.sol,textvariable=self.speed,values=('1 day/s','30 days/s','365 days/s','−30 days/s'),state='readonly',width=11).pack(side='left',padx=4)
        self.exact=tk.BooleanVar(value=False)
        ttk.Checkbutton(self.sol,text='Linear AU',variable=self.exact,command=self.redraw).pack(side='right')
    def black_controls(self):
        self.bh=ttk.Frame(self.controls)
        self.impact=tk.DoubleVar(value=2.65);self.probe=tk.DoubleVar(value=2)
        self.mass=tk.StringVar(value='10')
        for text,var,a,b in [('Impact b/rₛ',self.impact,1.6,6),('Clock r/rₛ',self.probe,1.02,12)]:
            row=ttk.Frame(self.bh);row.pack(fill='x',pady=2)
            self.lab(row,text,9,ACCENT).pack(side='left')
            ttk.Scale(row,from_=a,to=b,variable=var,command=lambda _:self.redraw()).pack(fill='x',side='left',expand=True,padx=8)
        row=ttk.Frame(self.bh);row.pack(fill='x')
        self.lab(row,'Mass (M☉)',9,MUTED).pack(side='left')
        field=ttk.Entry(row,textvariable=self.mass,width=12);field.pack(side='left',padx=5);field.bind('<Return>',lambda _:self.redraw())
        self.button(row,'Apply',self.redraw).pack(side='left')
        self.ray_info=self.lab(row,'',9,ACCENT,anchor='w')
        self.ray_info.pack(side='left',fill='x',padx=8)

    def set_group(self,group):
        self.group=group
        if self.running: self.toggle()
        self.sol.pack_forget();self.bh.pack_forget()
        if group=='Solar System':self.sol.pack(fill='x')
        if group=='Black holes':self.bh.pack(fill='x')
        self.search.set('')
        self.rebuild()
        defaults={'Solar System':'earth','Black holes':'black-hole'}
        rows=[r['id'] for r in self.rows if r['group']==group]
        if rows:self.select(defaults.get(group,rows[0]))
        self.reset_camera()

    def rebuild(self):
        q=self.search.get().casefold().strip()
        self.shown=[r for r in self.rows if r['group']==self.group and q in r['name'].casefold()]
        self.listing.delete(0,'end')
        for i,r in enumerate(self.shown):
            self.listing.insert('end',r['name'])
            if r['id']==self.selected:self.listing.selection_set(i)
    def on_list(self,_):
        index=self.listing.curselection()
        if index:self.select(self.shown[index[0]]['id'])
    def item(self):return self.byid.get(self.selected,HOLE)
    def select(self,id):
        if id not in self.byid:return
        self.selected=id; self.revision+=1
        row=self.item();self.title.configure(text=row['name'])
        self.detail.configure(state='normal');self.detail.delete('1.0','end')
        self.detail.insert('end',row['summary']+'\n\n')
        for label,value in row['facts'].items():
            self.detail.insert('end',label+'\n','fact')
            self.detail.insert('end',str(value)+'\n')
        self.detail.configure(state='disabled')
        self.photo.state(['!disabled' if self.selected in self.gallery else 'disabled'])
        self.rebuild();self.redraw()
    def turn(self,yaw,tilt=0):
        self.yaw+=yaw;self.tilt=max(-1.55,min(1.55,self.tilt+tilt));self.redraw()
    def reset_camera(self):
        self.yaw=0.1 if self.group=='Black holes' else .38
        self.tilt=.56 if self.group=='Black holes' else .85
        self.zoom=1;self.redraw()
    def magnify(self,k):
        self.zoom=max(.4,min(20,self.zoom*k));self.redraw()
    def down(self,e):
        self.scene.focus_set();self.drag=(e.x,e.y,0)
    def move(self,e):
        if self.drag:
            x,y,d=self.drag;dx,dy=e.x-x,e.y-y
            self.drag=(e.x,e.y,d+abs(dx)+abs(dy));self.turn(dx*.009,dy*.007)
    def up(self,e):
        d=self.drag[2] if self.drag else 100;self.drag=None
        if d>5:return
        hits=[((e.x-x)**2+(e.y-y)**2,i) for x,y,n,i in self.hits if (e.x-x)**2+(e.y-y)**2<(n+7)**2]
        if hits:self.select(min(hits)[1])

    def project(self,v):
        x,y,z=v;cy,sy,ct,st=self.angles
        a=x*cy-y*sy;b=x*sy+y*cy
        screen_y=b*ct-z*st
        depth=b*st+z*ct
        perspective=1/(1+max(-.52,min(.7,depth*.022)))
        return (self.w/2+a*self.scale*perspective,self.h/2+screen_y*self.scale*perspective,depth)
    def curve(self,pts,color,width=1,dash=None):
        coords=[s for pt in pts for s in self.project(pt)[:2]]
        if len(coords)>3:self.scene.create_line(*coords,fill=color,width=width,dash=dash)
    def redraw(self):
        c=self.scene
        if not c.winfo_exists():return
        self.w,self.h=max(1,c.winfo_width()),max(1,c.winfo_height())
        c.delete('all');self.hits=[]
        if self.w<10 or self.h<10:return
        self.angles=M.cos(self.yaw),M.sin(self.yaw),M.cos(self.tilt),M.sin(self.tilt)
        self.scale=min(self.w,self.h)*.084*self.zoom
        for x,y,r,col in self.stars:
            c.create_oval(x*self.w,y*self.h,x*self.w+r,y*self.h+r,fill=col,outline='')
        if self.group=='Solar System': self.draw_solar()
        elif self.group=='Black holes':self.draw_hole()
        else:self.draw_sky()
    def marker(self,row,pos,r,color):
        x,y,_=self.project(pos)
        if not (-60<x<self.w+60 and -60<y<self.h+60):return
        c=self.scene
        if self.selected==row['id']:
            c.create_oval(x-r-5,y-r-5,x+r+5,y+r+5,outline=ACCENT,width=1)
        if row['id']=='saturn':
            for k in (1.4,1.75):
                c.create_oval(x-r*k,y-r*.51,x+r*k,y+r*.51,outline=shade(color,.66),width=2)
        # Concentric offset highlights are a diagram, not measured surface color.
        c.create_oval(x-r,y-r,x+r,y+r,fill=shade(color,.48),outline='')
        for f in (1,.81,.61,.4,.22):
            rr=max(1,r*f*.8);xx=x-r*.24*(1-f);yy=y-r*.28*(1-f)
            c.create_oval(xx-rr,yy-rr,xx+rr,yy+rr,fill=shade(color,1.04-f*.49),outline='')
        if self.selected==row['id'] or self.zoom>0.68:
            c.create_text(x+r+6,y,anchor='w',text=row['name'],fill=INK if self.selected==row['id'] else MUTED,font=('TkDefaultFont',9))
        self.hits.append((x,y,r,row['id']))
    def draw_solar(self):
        linear=self.exact.get()
        if linear:self.scale/=6.7
        transform=(lambda v:v) if linear else p.compress
        self.scene_flag.configure(text='ORBIT SIMULATION')
        self.info.configure(text='SOLAR SYSTEM  ·  JPL fit  ·  '+('Linear AU' if linear else 'Log distance')+'  ·  body sizes exaggerated; Earth = Earth–Moon barycenter')
        k=(int(self.date/20),linear)
        if self.cache_key!=k:
            self.curves={i:[transform(v) for v in p.orbit(i,self.date)] for i in p.ELEMENTS}
            self.cache_key=k
        for i,pts in self.curves.items():self.curve(pts,'#456483' if i==self.selected else '#263655',2 if i==self.selected else 1)
        points=[(self.byid[i],transform(p.planet(i,self.date))) for i in p.ELEMENTS if i in self.byid]
        if 'sun' in self.byid:points.append((self.byid['sun'],(0,0,0)))
        for row,v in sorted(points,key=lambda x:self.project(x[1])[2],reverse=True):
            self.marker(row,v,RADII.get(row['id'],7),COLORS.get(row['id'],'#a9c4ec'))
        if self.selected not in p.ELEMENTS and self.selected!='sun':
            self.scene.create_text(12,self.h-12,text='Catalog entry only. Its orbit is not modeled in this scene.',anchor='sw',fill=MUTED)
    def draw_sky(self):
        rows=[r for r in self.rows if r['group']==self.group]
        self.scene_flag.configure(text='OBSERVATION CATALOG')
        coords={}
        for r in rows:
            if isinstance(r.get('ra_deg'),(int,float)) and isinstance(r.get('dec_deg'),(int,float)) and r.get('distance_ly',0)>0:
                coords[r['id']]=p.sky_coords(r['ra_deg'],r['dec_deg'],r['distance_ly'])
        if coords:
            norm=max(M.sqrt(sum(q*q for q in v)) for v in coords.values())
            pts=[(r,p.compress(tuple(q/norm*5 for q in coords[r['id']]))) for r in rows if r['id'] in coords]
            note='Approximate 3D locations · log distance · unplotted entries remain in the index'
            self.curve([(0,0,0),(2,0,0)],'#223651',1);self.curve([(0,0,0),(0,2,0)],'#223651',1)
            x,y,_=self.project((0,0,0));self.scene.create_text(x,y,text='Solar neighborhood',fill='#7c9cb8')
        else:
            note='3D exhibit layout · object positions are symbolic, not sky coordinates'
            pts=[(r,(3.5*M.cos(i*2*M.pi/max(1,len(rows))),3.5*M.sin(i*2*M.pi/max(1,len(rows))), .42*M.sin(i*1.3))) for i,r in enumerate(rows)]
            self.curve([(3.5*M.cos(a/16),3.5*M.sin(a/16),0) for a in range(102)],'#263755')
        self.info.configure(text=self.group.upper()+'  ·  '+note)
        if not pts:self.scene.create_text(self.w/2,self.h/2,text='No exhibits in this section.',fill=MUTED)
        for row,v in sorted(pts,key=lambda x:self.project(x[1])[2],reverse=True):
            self.marker(row,v,8,'#dbb4f4' if self.group=='Galaxies' else '#79c8ef')
    def draw_hole(self):
        self.scene_flag.configure(text='GENERAL RELATIVITY MODEL')
        self.info.configure(text='SCHWARZSCHILD LAB  ·  Equatorial light rays  ·  No spin, disk, or image rendering')
        b=round(self.impact.get(),4); r=self.probe.get()
        try:
            mass=float(self.mass.get())
            radius=p.schwarzschild_radius_km(mass)
            if not M.isfinite(radius):raise ValueError
            txt=f'rₛ = {radius:,.4g} km'
        except ValueError:txt='Enter a finite positive mass'
        result,pts=p.ray(b)
        self.ray_info.configure(text=f'b {b:.3f} · clock {p.clock_ratio(r):.3f}× · {txt}')
        c=self.scene
        for rad,col,w,dash in [(3,'#334369',1,(5,5)),(1.5,'#af7f4c',2,(4,4)),(1,'#fbba72',2,None)]:
            pts3=[(rad*M.cos(a/16),rad*M.sin(a/16),0) for a in range(102)]
            if rad==1:
                coords=[s for pt in pts3 for s in self.project(pt)[:2]]
                c.create_polygon(*coords,fill='#010208',outline='')
            self.curve(pts3,col,w,dash)
        # Only draw the part near the black hole; the integrator starts at 50 r_s.
        visible=[(x,y,0) for x,y in pts if x*x+y*y<=400]
        self.curve(visible,ACCENT,2)
        x,y,_=self.project((r,0,0))
        c.create_oval(x-3,y-3,x+3,y+3,fill='#fcabdf',outline='')
        c.create_text(11,10,anchor='nw',text=result.upper()+f'  ·  critical b/rₛ = {p.B_CRITICAL:.3f}',fill=ACCENT,font=('TkDefaultFont',10,'bold'))
        for i,n in enumerate(('Event horizon  ·  1 rₛ','Photon sphere  ·  1.5 rₛ','ISCO (massive particles)  ·  3 rₛ','Clock probe  ·  pink marker')):
            c.create_text(11,self.h-72+i*17,anchor='nw',text=n,fill=MUTED)

    def change_date(self):
        try:self.date=p.days_for(self.date_text.get());self.redraw()
        except ValueError:self.info.configure(text='Enter YYYY-MM-DD between 1800-01-01 and 2050-12-31.')
    def toggle(self):
        self.running=not self.running;self.play.configure(text='Pause' if self.running else 'Play')
        self.last=time.monotonic()
    def tick(self):
        if self.running:
            n=time.monotonic();rate={'1 day/s':1,'30 days/s':30,'365 days/s':365,'−30 days/s':-30}[self.speed.get()]
            self.date=max(p.FIRST,min(p.LAST,self.date+min(.12,n-self.last)*rate));self.last=n
            self.date_text.set(p.date_for(self.date));self.redraw()
            if self.date in (p.FIRST,p.LAST):self.toggle()
        try:
            event=self.job_queue.get_nowait()
            self.busy=False
            event[0](event[1],event[2])
        except queue.Empty:pass
        self.sync_gpu()
        self.root.after(34,self.tick)

    def close(self):
        if self.gpu and self.gpu.poll() is None:
            self.gpu.terminate()
            try:self.gpu.wait(timeout=1)
            except subprocess.TimeoutExpired:self.gpu.kill();self.gpu.wait()
        if self.gpudir:self.gpudir.cleanup()
        self.root.destroy()
    def open_gpu(self):
        if self.gpu and self.gpu.poll() is None:
            self.info.configure(text='GPU viewport is already open; use your window switcher.')
            return
        if not self.gpudir:self.gpudir=tempfile.TemporaryDirectory(prefix='orbitarium-')
        self.sync_gpu(force=True)
        folder=Path(self.gpudir.name)
        with (folder/'graphics.log').open('w',encoding='utf-8') as log:
            self.gpu=subprocess.Popen([sys.executable,str(Path(__file__).with_name('gpu.py')),str(folder/'scene.json')],stdout=log,stderr=log)
        win=self.gpu
        def check():
            if self.gpu is win and win.poll() not in (None,0):
                lines=(folder/'graphics.log').read_text(encoding='utf-8',errors='replace').splitlines()
                reason=lines[-1] if lines else 'OpenGL could not start.'
                self.info.configure(text='GPU view unavailable: '+reason[:150]+'. The desktop atlas still works.')
        self.root.after(1300,check)
    def sync_gpu(self,force=False):
        if not self.gpudir or (not force and (not self.gpu or self.gpu.poll() is not None)):return
        now=time.monotonic()
        if not force and now-self.gputime<.12:return
        self.gputime=now
        state=(self.group,self.selected,self.date if self.group=='Solar System' else 0,self.exact.get(),self.impact.get(),self.probe.get())
        if not force and state==self.gpuseen:return
        self.gpuseen=state
        data=dict(label=self.group,bodies=[],lines=[],note='')
        if self.group=='Solar System':
            scale=6.7 if self.exact.get() else 1
            motion=(lambda v:tuple(a/scale for a in v)) if self.exact.get() else p.compress
            data['note']=p.date_for(self.date)+' | JPL fit · Earth–Moon barycenter · sizes exaggerated'
            data['bodies'].append(('Sun',(0,0,0),.19,COLORS['sun']))
            for ident in p.ELEMENTS:
                color=COLORS[ident]
                center=motion(p.planet(ident,self.date))
                data['bodies'].append((ident,center,.038+RADII[ident]*.008,color))
                data['lines'].append(('#74a5b9' if ident==self.selected else '#2f4667',[motion(v) for v in p.orbit(ident,self.date)]))
        elif self.group=='Black holes':
            result,pts=p.ray(self.impact.get())
            data['note']=result+' | Schwarzschild null ray; no spin or emission'
            for r,col in [(1,'#ffd39a'),(1.5,'#bb8d4c'),(3,'#526d99')]:
                data['lines'].append((col,[(r*M.cos(a*M.tau/96),r*M.sin(a*M.tau/96),0) for a in range(97)]))
            data['lines'].append((ACCENT,[(x,y,0) for x,y in pts if x*x+y*y<=400]))
            data['bodies']=[('Horizon',(0,0,0),.99,'#11131a'),('Clock',(self.probe.get(),0,0),.057,'#fcabdf')]
        else:
            rows=[r for r in self.rows if r['group']==self.group and r.get('ra_deg') is not None and r.get('dec_deg') is not None and r.get('distance_ly',0)>0]
            if rows:
                norm=max(r['distance_ly'] for r in rows)
                for r in rows:
                    v=p.sky_coords(r['ra_deg'],r['dec_deg'],r['distance_ly']*5/norm)
                    pos=p.compress(v)
                    data['bodies'].append((r['name'],pos,.127 if r['id']==self.selected else .084,'#b8ddff' if r['id']==self.selected else '#b199e5'))
                    data['lines'].append(('#2d3f5e',[(0,0,0),pos]))
                data['bodies'].append(('Origin',(0,0,0),.064,'#f9ca82'))
            data['note']='Approximate catalog locations, view-compressed; markers are not surfaces'
        dest=Path(self.gpudir.name)/'scene.json'
        tmp=dest.with_suffix('.tmp')
        tmp.write_text(json.dumps(data),encoding='utf-8')
        tmp.replace(dest)
    def popup(self,title,w=750,h=560):
        win=tk.Toplevel(self.root);win.title(title);win.geometry(f'{w}x{h}');win.configure(bg=PANEL)
        panel=ttk.Frame(win,padding=15);panel.pack(fill='both',expand=True)
        self.lab(panel,title,19,INK,bold=True,anchor='w').pack(fill='x',pady=(0,9))
        return win,panel
    def textpanel(self,parent):
        frame=ttk.Frame(parent);frame.pack(fill='both',expand=True,pady=(4,8))
        txt=tk.Text(frame,wrap='word',bg=CANVAS,fg=INK,relief='flat',padx=13,pady=8,height=8,font=('TkDefaultFont',11))
        sc=ttk.Scrollbar(frame,command=txt.yview);txt.configure(yscrollcommand=sc.set);sc.pack(side='right',fill='y')
        txt.pack(fill='both',expand=True)
        return txt
    def open_sources(self):
        row=self.item();win,panel=self.popup(row['name']+' · Sources',680,370)
        self.lab(panel,'Open a source in your browser. The atlas does not need internet for the bundled exhibits.',10,MUTED,wraplength=640).pack(anchor='w')
        for src in row['sources']:
            self.button(panel,src.get('label','Source'),lambda url=src['url']:webbrowser.open(url)).pack(fill='x',pady=4)
        img=self.gallery.get(row['id'])
        if img:self.button(panel,'Observation and image credits',lambda:webbrowser.open(img['source'])).pack(fill='x',pady=4)
        texture=self.textures.get(row['id'])
        if texture:
            self.lab(panel,'Globe texture: '+texture['kind']+' · '+texture['credit'],9,MUTED,wraplength=630).pack(anchor='w')
            self.button(panel,'Globe texture source and credit',lambda:webbrowser.open(texture['source'])).pack(fill='x',pady=4)
    def open_studies(self):
        win,panel=self.popup('Studies · How we know',850,610)
        names=[r['title'] for r in self.studies]
        choice=tk.StringVar(value=names[0] if names else '')
        cb=ttk.Combobox(panel,state='readonly',textvariable=choice,values=names)
        cb.pack(fill='x'); body=self.textpanel(panel)
        def current():
            return self.studies[names.index(choice.get())] if choice.get() in names else None
        def render(*_):
            body.configure(state='normal');body.delete('1.0','end')
            r=current()
            if r:
                body.insert('end',r['citation']+'\n\n'+'WHAT THEY MEASURED\n'+r['measured']+'\n\nWHAT THEY CONCLUDED\n'+r['conclusion']+'\n\nLIMITS / WHAT THE ATLAS DOES NOT SHOW\n'+r['limit'])
            else:body.insert('end','No studies available.')
            body.configure(state='disabled')
        cb.bind('<<ComboboxSelected>>',render);render()
        self.button(panel,'Open original study',lambda:current() and webbrowser.open(current()['url']),True).pack(anchor='w')
    def open_photo(self):
        row=self.item();entry=self.gallery.get(row['id'])
        if not entry:return
        win,panel=self.popup(row['name']+' · Image exhibit',950,770)
        self.lab(panel,entry['kind']+'  |  '+entry['credit'],9,MUTED,wraplength=890).pack(anchor='w',pady=(0,7))
        toolbar=ttk.Frame(panel);toolbar.pack(fill='x')
        self.button(toolbar,'Source and credit',lambda:webbrowser.open(entry['source']),True).pack(side='left',padx=(0,8))
        if entry.get('original'):self.button(toolbar,'Original image',lambda:webbrowser.open(entry['original'])).pack(side='left',padx=(0,6))
        if entry.get('rights'):self.button(toolbar,'Image rights',lambda:webbrowser.open(entry['rights'])).pack(side='left',padx=(0,6))
        f=ttk.Frame(panel);f.pack(fill='both',expand=True,pady=(8,0));f.columnconfigure(0,weight=1);f.rowconfigure(0,weight=1)
        cn=tk.Canvas(f,bg='#050814',highlightthickness=0);cn.grid(row=0,column=0,sticky='nsew')
        sx=ttk.Scrollbar(f,orient='horizontal',command=cn.xview);sx.grid(row=1,column=0,sticky='ew')
        sy=ttk.Scrollbar(f,command=cn.yview);sy.grid(row=0,column=1,sticky='ns');cn.configure(xscrollcommand=sx.set,yscrollcommand=sy.set)
        fn=ASSETS/entry.get('file','')
        try:
            from PIL import Image, ImageTk
            with Image.open(fn) as raw:original=raw.copy()
        except (ImportError,OSError):
            cn.create_text(18,18,anchor='nw',text='Image viewer needs Pillow or this image isn’t bundled. Use Source and credit.',fill=INK,width=500)
            return
        def show(scale):
            scale=min(1,max(.05,scale))
            size=tuple(max(1,int(x*scale)) for x in original.size)
            data=original.resize(size,Image.Resampling.LANCZOS) if size!=original.size else original
            photo=ImageTk.PhotoImage(data,master=win);cn.image=photo;cn.delete('all');cn.create_image(0,0,anchor='nw',image=photo);cn.configure(scrollregion=(0,0,*size))
            win.scale=scale
        win.scale=.4
        def fit():show(min((cn.winfo_width()-8)/original.width,(cn.winfo_height()-8)/original.height))
        self.button(toolbar,'Fit',fit).pack(side='left',padx=2)
        self.button(toolbar,'Full pixels',lambda:show(1)).pack(side='left',padx=2)
        self.button(toolbar,'−',lambda:show(win.scale/1.4)).pack(side='left',padx=2)
        self.button(toolbar,'+',lambda:show(win.scale*1.4)).pack(side='left',padx=2)
        self.lab(toolbar,f'{original.width:,} × {original.height:,} px',9,MUTED).pack(side='right')
        cn.bind('<ButtonPress-1>',lambda e:cn.scan_mark(e.x,e.y));cn.bind('<B1-Motion>',lambda e:cn.scan_dragto(e.x,e.y,gain=1))
        win.after(100,fit)
    def start_job(self,work,done):
        if self.busy:return False
        self.busy=True
        def task():
            try:self.job_queue.put((done,work(),None))
            except tours.TourError as e:self.job_queue.put((done,None,str(e)))
            except Exception:self.job_queue.put((done,None,'The local request did not complete. Check your model server.'))
        threading.Thread(target=task,daemon=True).start()
        return True
    def open_ai(self):
        row=self.item();win,panel=self.popup(row['name']+' · Local AI guide',830,600)
        self.lab(panel,'Optional model-written explanation. Uses selected exhibit notes as context. Verify claims using Sources.',10,MUTED,wraplength=790).pack(anchor='w')
        provider=tk.StringVar(value='LM Studio'); model=tk.StringVar(); token=tk.StringVar()
        tools=ttk.Frame(panel);tools.pack(fill='x',pady=5)
        ttk.Combobox(tools,textvariable=provider,values=('LM Studio','Ollama'),state='readonly',width=11).pack(side='left')
        select=ttk.Combobox(tools,textvariable=model,width=24);select.pack(side='left',padx=3)
        self.lab(tools,'Token (optional)',9,MUTED).pack(side='left',padx=(7,1))
        ttk.Entry(tools,textvariable=token,width=12,show='*').pack(side='left',padx=2)
        status=self.lab(panel,'Start your local model server first. No model runs inside Orbitarium.',9,ACCENT,wraplength=770);status.pack(anchor='w')
        q=tk.StringVar()
        ttk.Entry(panel,textvariable=q).pack(fill='x',pady=4)
        body=self.textpanel(panel)
        def done(which):
            def callback(result,error):
                if not win.winfo_exists():return
                if error: status.configure(text=error);return
                if which=='models':
                    select.configure(values=result)
                    if result:model.set(result[0])
                    status.configure(text=f'{len(result)} local model(s) found.')
                else:
                    status.configure(text='Model response · source references are not proof of accuracy')
                    body.delete('1.0','end');body.insert('end',result)
                    for i,source in enumerate(row['sources'],1):
                        body.insert('end',f"\n\n[S{i}] {source['label']}\n{source['url']}")
            return callback
        def go(which):
            pr,mo,question,key=provider.get(),model.get(),q.get(),token.get()
            work=(lambda:tours.list_models(pr,token=key)) if which=='models' else (lambda:tours.guide(pr,mo,row,question,token=key))
            status.configure(text='Contacting the local model server…' if self.start_job(work,done(which)) else 'Please wait for the previous guide request.')
        self.button(tools,'Discover models',lambda:go('models')).pack(side='left',padx=4)
        self.button(panel,'Generate guide or answer question',lambda:go('guide'),True).pack(anchor='w')
    def exhibit(self):
        win,panel=self.popup('Exhibit tour · Follow the evidence',760,530)
        stops=[
            ('Solar System','earth','Where we are','Play the JPL orbit model, then switch between log distance and linear AU. Why do the inner planets seem to bunch together?'),
            ('Exoplanets','trappist-1-e','A planet we did not photograph','A transit changes the measured light from a star. Compare the catalog and the discovery paper: what did the telescope measure directly?'),
            ('Galaxies','m31','Beyond our galaxy','Inspect Andromeda’s image at full pixel scale. A composite of observations is not a 3D view of its stars.'),
            ('Black holes','black-hole','A photon’s last pass','Move the impact slider from 2.5 to 2.7. Find the threshold where photons switch from capture to escape in this idealized model.')
        ]
        position=[0]
        text=self.lab(panel,'',12,INK,wraplength=690,anchor='w');text.pack(fill='x',pady=10)
        def review():
            g,oid,title,copy=stops[position[0]]
            text.configure(text=f'{position[0]+1} / {len(stops)}   {title}\n\n{copy}')
            self.set_group(g);self.select(oid)
        def advance(offset):
            position[0]=(position[0]+offset)%len(stops);review()
        self.button(panel,'Previous',lambda:advance(-1)).pack(side='left',padx=4)
        self.button(panel,'Next',lambda:advance(1),True).pack(side='left',padx=4)
        self.button(panel,'Explore this stop',win.destroy).pack(side='right');review()

def main():
    root=tk.Tk();Orbitarium(root);root.mainloop()

if __name__=='__main__':main()
