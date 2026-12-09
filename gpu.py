"""Native pyglet OpenGL viewport controlled by an Orbitarium document."""
import json
import math
from pathlib import Path
import random
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parent/'vendor'))
import pyglet
from pyglet import gl
from pyglet.graphics.shader import Shader, ShaderProgram

VERT='''#version 330 core
in vec3 point;
in vec3 normal;
in vec4 shade;
in vec2 texCoord;
out vec4 color;
out vec3 vertexNormal;
out vec2 uv;
uniform vec2 az;
uniform vec2 tilt;
uniform float factor;
uniform float aspect;
void main(){
 float x=point.x*az.x-point.y*az.y;
 float y=point.x*az.y+point.y*az.x;
 float y2=y*tilt.x-point.z*tilt.y;
 float z=y*tilt.y+point.z*tilt.x;
 float d=clamp(1.0+0.025*z,0.5,1.7);
 gl_Position=vec4(x*factor/aspect,-y2*factor,clamp(z/55.0,-0.95,0.95)*d,d);
 color=shade;
 vertexNormal=normal;
 uv=texCoord;
}'''
FRAG='''#version 330 core
in vec4 color;
in vec3 vertexNormal;
in vec2 uv;
uniform sampler2D surface;
uniform int textured;
out vec4 frag;
void main(){
 float n=length(vertexNormal);
 float light=n>0.1 ? 0.36+0.64*max(0.0,dot(normalize(vertexNormal),normalize(vec3(-0.8,-0.6,1.0)))) : 1.0;
 vec3 base=textured==1 ? texture(surface,uv).rgb : color.rgb;
 frag=vec4(base*light,color.a);
}'''

def circle(r):
    return [(r*math.cos(a*math.tau/96),r*math.sin(a*math.tau/96),0) for a in range(97)]

def rgb(code):
    return tuple(int(code[a:a+2],16)/255 for a in (1,3,5))+(1.,)

def unit(theta,phi):
    return math.cos(theta)*math.cos(phi),math.sin(theta)*math.cos(phi),math.sin(phi)

def mesh():
    points=[];uv=[]
    for i in range(14):
        f1=math.pi*(i/14-.5);f2=math.pi*((i+1)/14-.5)
        for j in range(24):
            a,b=math.tau*j/24,math.tau*(j+1)/24
            v1,v2,v3,v4=unit(a,f1),unit(a,f2),unit(b,f2),unit(b,f1)
            points.extend((v1,v2,v3,v1,v3,v4))
            s,t=j/24,(j+1)/24; u,v=i/14,(i+1)/14
            uv.extend(((s,u),(s,v),(t,v),(s,u),(t,v),(t,u)))
    return points,uv
SPHERE, UV=mesh()

class View(pyglet.window.Window):
    def __init__(self,path):
        conf=gl.Config(double_buffer=True,depth_size=24,major_version=3,minor_version=3)
        super().__init__(width=1130,height=780,caption='Orbitarium · OpenGL viewport',config=conf,resizable=True)
        self.path=path;self.yaw=.38;self.tilt=.85;self.zoom=1;self.gpu_lists=[]
        self.markers=[];self.state={};self.stamp=None
        self.surfaces={};self.textured=[]
        self.assets=Path(__file__).resolve().parent/'assets'
        self.surface_meta=json.loads((self.assets/'textures.json').read_text(encoding='utf-8'))
        self.shader=ShaderProgram(Shader(VERT,'vertex'),Shader(FRAG,'fragment'))
        self.batch=None
        self.hud=pyglet.text.Label('',x=15,y=12,anchor_y='bottom',font_size=12,color=(172,193,227,255))
        self.heading=pyglet.text.Label('',x=15,y=40,anchor_y='top',font_size=16,color=(137,243,212,255))
        rnd=random.Random(170);self.stars=[(rnd.random(),rnd.random(),rnd.choice([.65,.8,1.4])) for _ in range(190)]
        self.background=None
        pyglet.clock.schedule_interval(self.sync,.11)
        self.sync(0)
    def sync(self,dt):
        try:
            stamp=self.path.stat().st_mtime_ns
            if stamp==self.stamp:return
            state=json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError,ValueError):
            if not self.path.parent.exists():self.close()
            return
        self.stamp=stamp
        if self.state.get('label')!=state.get('label'):
            self.zoom=1;self.yaw=.38;self.tilt=.85
        self.state=state
        self.update_meshes()
    def attach(self,points,normals,colors,kind,tex=None):
        if not points:return
        v=self.shader.vertex_list(len(points),kind,batch=self.batch if tex is None else None,
            point=('f',tuple(x for v in points for x in v)),
            normal=('f',tuple(x for v in normals for x in v)),
            shade=('f',tuple(x for v in colors for x in v)),
            texCoord=('f',tuple(x for uv in (UV if tex is not None else [(0,0)]*len(points)) for x in uv)))
        self.gpu_lists.append(v)
        if tex is not None:self.textured.append((v,tex))
    def update_meshes(self):
        for item in self.gpu_lists:item.delete()
        self.gpu_lists=[];self.textured=[];self.batch=pyglet.graphics.Batch()
        lp=[];lc=[]
        for color,points in self.state.get('lines',[]):
            if len(points)<2:continue
            for a,b in zip(points,points[1:]):
                lp.extend((a,b));lc.extend((rgb(color),rgb(color)))
        self.attach(lp,[(0,0,0)]*len(lp),lc,gl.GL_LINES)
        sp=[];sn=[];sc=[]
        for name,pos,scale,color in self.state.get('bodies',[]):
            col=rgb(color)
            if name in self.surface_meta:
                if name not in self.surfaces:
                    try:self.surfaces[name]=pyglet.image.load(str(self.assets/self.surface_meta[name]['file'])).get_texture()
                    except Exception:self.surfaces[name]=None
                tex=self.surfaces[name]
                if tex is not None:
                    self.attach([tuple(a+scale*b for a,b in zip(pos,normal)) for normal in SPHERE],SPHERE,[col]*len(SPHERE),gl.GL_TRIANGLES,tex)
                    continue
            for n in SPHERE:
                sp.append(tuple(a+scale*b for a,b in zip(pos,n)));sn.append(n);sc.append(col)
        self.attach(sp,sn,sc,gl.GL_TRIANGLES)
        self.hud.text='Drag: orbit   •   Wheel: zoom   •   R: reset   |   '+self.state.get('note','')
        self.heading.text=self.state.get('label','Orbitarium')
    def on_resize(self,w,h):
        super().on_resize(w,h)
        if hasattr(self,'stars'):
            self.background=None
    def on_draw(self):
        gl.glClearColor(.022,.037,.077,1);self.clear()
        if not self.batch:return
        gl.glEnable(gl.GL_DEPTH_TEST)
        self.shader.use()
        self.shader['az']=(math.cos(self.yaw),math.sin(self.yaw))
        self.shader['tilt']=(math.cos(self.tilt),math.sin(self.tilt))
        self.shader['aspect']=max(.2,self.width/max(1,self.height))
        self.shader['factor']=.205*self.zoom
        self.shader['textured']=0
        self.batch.draw()
        self.shader.use()
        self.shader['textured']=1
        self.shader['surface']=0
        gl.glActiveTexture(gl.GL_TEXTURE0)
        for v,tex in self.textured:
            gl.glBindTexture(tex.target,tex.id)
            v.draw(gl.GL_TRIANGLES)
        self.shader.stop()
        gl.glDisable(gl.GL_DEPTH_TEST)
        self.heading.y=self.height-12;self.heading.draw();self.hud.draw()
    def on_mouse_drag(self,x,y,dx,dy,buttons,mods):
        self.yaw+=dx*.009;self.tilt=max(-1.56,min(1.56,self.tilt+dy*.009))
    def on_mouse_scroll(self,x,y,dx,dy):
        self.zoom=max(.45,min(14,self.zoom*(1.14**dy)))
    def on_key_press(self,key,mods):
        if key==pyglet.window.key.R:self.yaw,self.tilt,self.zoom=.38,.85,1
        if key==pyglet.window.key.ESCAPE:self.close()

def main():
    v=View(Path(sys.argv[1]))
    if '--smoke' in sys.argv:
        from pyglet.gl import gl_info
        print('OpenGL',gl_info.get_version(),gl_info.get_renderer(),flush=True)
        pyglet.clock.schedule_once(lambda _:v.close(),.55)
    pyglet.app.run()
if __name__=='__main__':main()
