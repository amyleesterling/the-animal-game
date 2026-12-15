"""Blender 4.3. Run blender -b -t 4 -P raptor_rig.py -- /path/to/work.
Reads models/{name}/{name}.glb from work. Write packed .blend and animated GLBs.
Landmarks in standing heights, Z forward, Y up. Blender uses -Y forward, Z up.
"""
import sys
from pathlib import Path
from math import sin,cos,pi,atan2,hypot,acos
import bpy
import numpy as np
from mathutils import Vector, Quaternion

folder=Path(sys.argv[sys.argv.index('--')+1]).resolve()
fps=40
# height (m), body center, throat and atlas, tail root, thigh / knee / hock / ankle
fits={
 'sorrel':(1.15,.225,(.45,.627),(.616,.833),(-.055,.59),
           [(.227,.307,.245,.372),(.183,.234,.100,.119)]),
 'pip':(.365,.436,(.655,.52),(.883,.724),(.118,.525),
           [(.464,.565,.515,.64),(.386,.479,.36,.437)]),
 'fern':(.428,.299,(.432,.582),(.513,.797),(.017,.57),
           [(.341,.433,.37,.474),(.263,.318,.146,.172)])
}
# (toe release in seconds, duration of aerial phase)
leaps={'sorrel':[], 'pip':[(1.2,.3),(3.9,.375),(6.5,.325)], 'fern':[(2.45,.225),(5.25,.275),(6.55,.3)]}

def smooth(x,a,b):
    f=np.clip((x-a)/(b-a),0.,1.)
    return f*f*(3-2*f)

def rig(name):
    adult=name=='sorrel'
    spread=name=='pip'
    height,hip,neck,atlas,tail,legs=fits[name]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.render.fps=fps
    scene.frame_start=1
    scene.frame_end=1+8*fps
    bpy.ops.import_scene.gltf(filepath=str(folder/'models'/name/(name+'.glb')))
    mesh=next(o for o in scene.objects if o.type=='MESH')
    mesh.name=name.title()
    coords=np.array([v.co[:] for v in mesh.data.vertices])
    coords[:,2]-=coords[:,2].min()
    coords/=coords[:,2].max()
    coords[:,1]+=hip
    mesh.data.vertices.foreach_set('co',coords.astype('f').ravel())
    mesh.data.update()
    x,y,z=coords[:,0],coords[:,2],hip-coords[:,1]
    arm=bpy.data.armatures.new(name.title()+' skeleton')
    obj=bpy.data.objects.new(name.title()+' rig',arm)
    scene.collection.objects.link(obj)
    obj.show_in_front=True
    arm.display_type='STICK'
    mesh.parent=obj
    mesh.modifiers.new('Skin','ARMATURE').object=obj
    bpy.context.view_layer.objects.active=obj
    bpy.ops.object.mode_set(mode='EDIT')
    def point(z,y,x=0):return Vector((x,hip-z,y))
    def chain(parent,labels,points):
        for key,a,b in zip(labels,points,points[1:]):
            bone=arm.edit_bones.new(key)
            bone.head=point(*a)
            bone.tail=point(*b)
            if parent:bone.parent=arm.edit_bones[parent]
            parent=key
    top,knee,hock,foot=(.465,.33,.218,.065) if adult else (.40,.287,.19,.052)
    chain(None,['Pelvis','Neck','UpperNeck','Skull'],[(hip,top),neck,
          tuple(np.mean([neck,atlas],axis=0)),atlas,(atlas[0]+.236,atlas[1]-.07)])
    chain('Pelvis',['Tail','TailTip'],[tail,(-.38,.67 if spread else .565),
          (float(z.min()),.913 if spread else .55)])
    # Blend along the cervical axis while retaining rigid skull and beak.
    t=(z-neck[0])+.69*(y-neck[1])
    end=atlas[0]-neck[0]+.69*(atlas[1]-neck[1])
    a,b,c=[smooth(t,d-.078,d+.05) for d in (0,end*.44,end*.83)]
    w={'Neck':a-b,'UpperNeck':b-c,'Skull':c}
    tailw=1-smooth(z,tail[0]-.09,tail[0]+.1)
    w['Pelvis']=(1-a)*(1-tailw)
    w['TailTip']=(1-a)*tailw*(1-smooth(z,-.55,-.27))
    w['Tail']=(1-a)*tailw-w['TailTip']
    def overlay(m,weights):
        for key in w:w[key]*=1-m
        for key,v in weights.items():w[key]=v*m
    sides=[]
    for i,(h,k,r,f) in enumerate(legs):
        side='L' if i==0 else 'R'
        sign=i*2-1
        lateral=float(np.median(x[(abs(y-hock)<.035)&(x*sign>0)]))
        levels=[(h,top),(k,knee),(r,hock),(f,foot),(f+.082,.024),(f+.14,.018)]
        sides.append((side,sign,levels))
        chain('Pelvis',[side+s for s in ['Thigh','Shin','Hock','Foot','Toes']],[(u,v,lateral) for u,v in levels])
        blend=smooth(y,top-.128,top-.04)
        mask=(sign*x>0)*(1-blend)*(1-smooth(y,knee-.044,top-.04)*(1-smooth(abs(x),.014,.098)))
        high=smooth(y,knee-.04,knee+.04)
        mid=smooth(y,hock-.034,hock+.035)
        low=(1-smooth(y,foot-.012,foot+.04))
        low=np.maximum(low,smooth(z,f+.025,f+.073)*(1-smooth(y,.1,.14)))
        digit=low*smooth(z,f+.054,f+.11)
        overlay(mask,{side+'Thigh':high,side+'Shin':mid-high,side+'Hock':1-mid-low,side+'Foot':low-digit,side+'Toes':digit})
        shoulder=(hip+.135,.571,sign*.142)
        if spread:
            elbow=(.46,.656,.405*sign)
            wrist=(.422,.695,.718*sign)
            tip=(.345,.714,1.11*sign)
            wing=smooth(abs(x),.159,.306)*smooth(y,.318,.455)
            q=abs(x)
            u,v=smooth(q,.34,.48),smooth(q,.64,.79)
        else:
            elbow=(hip,.55,.189*sign)
            wrist=(hip-.09,.57,.19*sign)
            tip=(hip-.222,.59,.142*sign)
            wing=smooth(abs(x),.118,.219)*smooth(y,.373,.48)*(1-smooth(y,.633,.758))
            u,v=1-smooth(z,hip-.032,hip+.055),1-smooth(z,hip-.147,hip-.055)
        chain('Pelvis',[side+s for s in ('Wing','Forearm','Fan')],[shoulder,elbow,wrist,tip])
        overlay(wing*(sign*x>0),{side+'Wing':1-u,side+'Forearm':u-v,side+'Fan':v})
    bpy.ops.object.mode_set(mode='OBJECT')
    groups=[mesh.vertex_groups.new(name=k) for k in w]
    matrix=np.stack(list(w.values()),axis=1)
    assert matrix.min()>-1e-5 and np.allclose(matrix.sum(1),1)
    for i,row in enumerate(matrix):
        idx=np.argsort(row)[-4:]
        total=row[idx].sum()
        for j in idx:
            if row[j]>1e-6:groups[j].add([i],float(row[j]/total),'REPLACE')
    # Rotate in common anatomical axes, converted into each bone's rest frame.
    bones=obj.pose.bones
    rest={b.name:b.bone.matrix_local.to_quaternion() for b in bones}
    def rotate(key,pitch=0,yaw=0,roll=0):
        basis=rest[key]
        q=Quaternion((0,0,1),yaw)@Quaternion((1,0,0),pitch)@Quaternion((0,-1,0),roll)
        b=bones[key]
        b.rotation_quaternion=basis.inverted()@q@basis
        b.keyframe_insert('rotation_quaternion',frame=frame,group=key)
    def angle(a,b):return atan2(b[0]-a[0],a[1]-b[1])
    def dist(a,b):return hypot(b[0]-a[0],a[1]-b[1])
    def cosine(x):return acos(max(-1,min(x,1)))
    for frame in range(1,scene.frame_end+1):
        t=(frame-1)/fps
        phase=t*pi/4
        load=tuck=air=absorb=0.
        for start,flight in leaps[name]:
            dt=t-start
            if not -.47<=dt<=flight+.33:continue
            # Spring extension and landing compression meet the speed of
            # a 9.81 m/s² ballistic arc. Feet stay planted during loading.
            push=.09*height*3/(4.905*flight)
            load=smooth(dt,-.46,-push-.06)-np.clip(1+dt/push,0,1)**3
            absorb=1-(1-np.clip((dt-flight)/push,0,1))**3-smooth(dt,flight+push,flight+.33)
            f=np.clip(dt/flight,0,1)
            air=4.905*flight**2*f*(1-f)/height
            tuck=sin(pi*f)**2
        drop=.09*(load+absorb)+.005*(1-cos(phase*4))
        pelvis=bones['Pelvis']
        pelvis.location=rest['Pelvis'].inverted()@Vector((0,0,air-drop))
        pelvis.keyframe_insert('location',frame=frame,group='Pelvis')
        if adult:
            dip=.195+.16*sin(phase*2-.85)+.068*cos(phase*5)
            look=.26+.24*sin(phase*2)+.105*cos(phase*3)
        else:
            dip=(.066 if not spread else -.16)+.19*load+.12*absorb-.125*tuck+.067*cos(phase*5)
            look=.29*sin(phase*3+int(spread))+.091*cos(phase*7)
        rotate('Neck',dip*.38,look*.33)
        rotate('UpperNeck',dip*.31,look*.33)
        rotate('Skull',dip*.31+.029*sin(phase*9),look*.34,.125*sin(phase*3))
        rotate('Tail',(-.22 if spread else 0)+.11*load-.093*tuck,.105*sin(phase*2))
        rotate('TailTip',.043*cos(phase*4),.09*sin(phase*2-1))
        for side,sign,levels in sides:
            h,k,r,f=levels[:4]
            # Solve hip to hock and hock to pad, then the internal knee.
            m,n,b=dist(h,k),dist(k,r),dist(r,f)
            reach=f[0]-h[0]-.046*tuck
            depth=top-foot-drop-tuck*(.067+sign*.013)
            d=hypot(reach,depth)
            a=max(abs(m-n)+.003,abs(d-b),dist(h,r)-.415*max(0,dist(h,f)-d))
            hipangle=atan2(reach,depth)-cosine((a*a+d*d-b*b)/(2*a*d))
            thigh=angle(h,k)-hipangle-cosine((m*m+a*a-n*n)/(2*m*a))
            shin=angle(k,r)-hipangle+cosine((n*n+a*a-m*m)/(2*n*a))
            ankle=angle(r,f)-atan2(reach,depth)-cosine((b*b+d*d-a*a)/(2*b*d))
            rotate(side+'Thigh',thigh)
            rotate(side+'Shin',shin-thigh)
            rotate(side+'Hock',ankle-shin)
            rotate(side+'Foot',.31*tuck-ankle)
            rotate(side+'Toes',.255*tuck)
            flap=(.33*tuck-.24*load-.16*absorb+.048*sin(phase*6)-.1) if spread else .025*cos(phase*4)+.113*tuck
            rotate(side+'Wing',0,0,sign*flap)
            rotate(side+'Forearm',0,-sign*.03*sin(phase*4),sign*flap*.47)
            rotate(side+'Fan',.035*sin(phase*5),0,sign*flap*.24)
    obj.animation_data.action.name=name.title()+' | Jump school'
    scene.frame_set(1)
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/(name+'.blend')),compress=True)
    bpy.ops.export_scene.gltf(filepath=str(folder/(name+'.glb')),export_format='GLB',
        export_image_format='JPEG',export_jpeg_quality=91,export_animations=True,
        export_force_sampling=True,export_animation_mode='ACTIVE_ACTIONS',export_optimize_animation_size=True)
for name in fits:rig(name)
