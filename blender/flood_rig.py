"""Blender 4.3.2 -b -t 2 -P flood_rig.py -- DIR name ...
Input DIR/models/name/name.glb. Output editable armatures and baked two-second cycles.
Dimensions normalized by standing height. +Z forward in glTF, -Y in Blender.
"""
import bpy,sys
from pathlib import Path
import numpy as np
from math import sin,cos,pi,atan2,hypot,acos
from mathutils import Vector,Quaternion

folder=Path(sys.argv[sys.argv.index('--')+1]).resolve()
# Hind attachment, shoulder, neck base and skull hinge (forward, up), tail root.
fits={
    "micro":(.09,.57,.26,(.33,.65),(.47,.62),-.02),
    "microkid":(.06,.57,.21,(.28,.65),(.39,.63),-.02),
    "theri":(.10,.48,.44,(.46,.68),(.64,.879),-.17),
    "therikid":(.01,.46,.31,(.32,.62),(.44,.83),-.19),
    "deino":(-.09,.46,.28,(.33,.63),(.53,.82),-.34),
    "spino":(.06,.45,.37,(.40,.61),(.53,.81),-.25),
    "spinokid":(.16,.46,.48,(.54,.62),(.67,.81),-.20),
    "sino":(.19,.45,.44,(.47,.63),(.59,.83),-.06),
 'anky':(-.18,.45,.55,(.68,.56),( .93,.57),-.47),
 'stego':(-.08,.39,.39,(.52,.49),(.73,.56),-.30),
 'brachio':(-.05,.31,.26,(.30,.47),(.69,.88),-.24),
 'brachiokid':(-.06,.31,.22,(.24,.45),(.50,.86),-.26),
 'maia':(.02,.54,.44,(.56,.61),(.79,.83),-.30),
 'para':(.24,.49,.51,(.49,.63),(.61,.81),.01),
 'dilo':(.14,.46,.46,(.44,.60),(.55,.81),-.09),
 'psitta':(.32,.49,.71,(.71,.68),(.84,.79),-.01),
 'psittakid':(.14,.46,.49,(.46,.65),(.59,.78),-.12),
 'pachy':(.17,.49,.51,(.54,.62),(.68,.79),-.10),
 'pachykid':(.14,.48,.43,(.44,.62),(.53,.79),-.14),
}
def smooth(x,a,b):
 f=np.clip((x-a)/(b-a),0.,1.)
 return f*f*(3-2*f)
def rig(name):
    key=name.removesuffix('kid')
    quad=key in ('anky','stego','maia','brachio')
    flyer=key=='micro'
    hip,top,shoulder,neck,atlas,tail=fits.get(name) or fits[key]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.render.fps=24
    scene.frame_start=1
    scene.frame_end=49
    bpy.ops.import_scene.gltf(filepath=str(folder/'models'/name/(name+'.glb')))
    mesh=next(o for o in scene.objects if o.type=='MESH')
    mesh.name=name.title()
    coords=np.array([v.co[:] for v in mesh.data.vertices])
    coords[:,2]-=coords[:,2].min()
    coords/=coords[:,2].max()
    if flyer:
        coords[:,0]+=.29 if name=="micro" else .35
    center=(hip+shoulder)*.5 if quad else hip
    coords[:,1]+=center
    mesh.data.vertices.foreach_set('co',coords.astype('f').ravel())
    mesh.data.update()
    x,y,z=coords[:,0],coords[:,2],center-coords[:,1]
    arm=bpy.data.armatures.new(name.title()+' skeleton')
    obj=bpy.data.objects.new(name.title()+' rig',arm)
    scene.collection.objects.link(obj)
    obj.show_in_front=True
    arm.display_type='STICK'
    mesh.parent=obj
    mesh.modifiers.new('Skin','ARMATURE').object=obj
    bpy.context.view_layer.objects.active=obj
    bpy.ops.object.mode_set(mode='EDIT')
    def point(z,y,x=0):return Vector((x,center-z,y))
    def chain(parent,labels,points):
        for key,a,b in zip(labels,points,points[1:]):
            bone=arm.edit_bones.new(key)
            bone.head=point(*a)
            bone.tail=point(*b)
            if parent:bone.parent=arm.edit_bones[parent]
            parent=key
    chain(None,['Pelvis','Neck','UpperNeck','Skull'],[(hip,top),neck,
          tuple(np.mean([neck,atlas],axis=0)),atlas,(atlas[0]+.18,atlas[1])])
    mid=(tail+z.min())*.5
    chain('Pelvis',['Tail','TailTip'],[(tail,top+.06),(mid,top+.08),(float(z.min()),top+.065)])
    # Weight the crest to the skull, keeping motion at the cervical joints.
    slope=.28 if quad and key!='brachio' else .72
    t=z-neck[0]+slope*(y-neck[1])
    end=atlas[0]-neck[0]+slope*(atlas[1]-neck[1])
    if key=='stego':t-=np.maximum(0,y-.63)*.53
    if key=='para':t=np.maximum(t,(y-.70)*2.1)
    if key=='spino':t-=np.maximum(0,y-.66)*1.35
    a,b,c=[smooth(t,end*(v-.24),end*(v+.25)) for v in (0,.37,.78)]
    u=1-smooth(z,tail-.12,tail+.085)
    v=1-smooth(z,mid-.14,mid+.14)
    w={'Pelvis':(1-a)*(1-u),'Neck':a-b,'UpperNeck':b-c,'Skull':c,
       'Tail':(1-a)*u*(1-v),'TailTip':(1-a)*u*v}
    def overlay(mask,weights):
        for k in w:w[k]*=1-mask
        for k,val in weights.items():w[k]=val*mask
    legs=[]
    for sign,side in [(-1,'L'),(1,'R')]:
        right=sign*x>0
        if flyer:
            for j,stem in enumerate(['Wing','Hind']):
                start=shoulder if not j else hip
                reach=np.max(abs(x[right]))*(.95 if not j else .39)
                chain('Pelvis',[side+stem,side+stem+'Tip'],[(start,top,.07*sign),
                  (start-.08,top,sign*reach*.55),(start-.17,top,sign*reach)])
                mask=smooth(abs(x),.09,.25)*right
                m=smooth(z+np.maximum(0,abs(x)-.23)*.53,(hip+shoulder)/2-.07,(hip+shoulder)/2+.07)
                m=np.maximum(m,smooth(abs(x),.33,.55)*smooth(y,.30,.57))
                blend=smooth(abs(x)/reach,.41,.62)
                overlay(mask*(1-m if j else m),{side+stem:1-blend,side+stem+'Tip':blend})
            continue
        if not quad:
            t0=.55 if key=='theri' else top+.10
            sleeve=right*smooth(z,shoulder-.18,shoulder-.015)*(1-smooth(y,t0-.06,t0+.055))
            sleeve*=smooth(abs(x),.03,.13)
            lo=t0-(.37 if key in ('theri','deino') else .21)
            chain('Pelvis',[side+'Arm',side+'Hand'],[(shoulder,t0,sign*.12),
              (shoulder+.04,(t0+lo)*.5,sign*.16),(shoulder+.08,lo,sign*.14)])
            v=1-smooth(y,(t0+lo)*.5-.05,(t0+lo)*.5+.05)
            overlay(sleeve,{side+'Arm':1-v,side+'Hand':v})
        split=(hip+shoulder)/2
        for fore in range(2 if quad else 1):
            label=('Fore' if fore else 'Hind')+side
            base=shoulder if fore else hip
            domain=right & (abs(z-base)<(.37 if quad else .28))
            if quad:domain &= (z>split)==fore
            foot=domain & (y<.095)
            assert foot.any(),(name,label)
            fx=float(np.median(x[foot]))
            fz=float(np.percentile(z[foot],32))
            pad=min(.065,top*.16)
            # Two-link IK to the hock. A separate metatarsal holds the pad level.
            depth=top-pad
            direction=-1 if fore else 1
            h=(base,top,fx)
            k=(base+direction*depth*(.22 if quad else .31),top-depth*.41,fx)
            r=(fz-depth*(.015 if quad else .16),pad+depth*.32,fx)
            f=(fz,pad,fx)
            chain('Pelvis',[label+s for s in ['Thigh','Shin','Hock','Foot','Toes']],
                  [h,k,r,f,(fz+.07,pad*.51,fx),(fz+.14,pad*.38,fx)])
            legs.append((label,h,k,r,f,sign,fore))
            radius=.29 if key=='anky' else .20 if quad else .17
            axis=base+(fz-base)*np.clip((top-y)/depth,0,1)
            mask=right*(1-smooth(abs(z-axis),radius,radius+.085))*(1-smooth(y,top*.59,top*1.13))
            if quad:
                m=smooth(z,split-.035,split+.035)
                mask*=m if fore else 1-m
            else:mask*=1-smooth(z,shoulder-.13,shoulder-.025)
            u,v,q=[1-smooth(y,p-.082*depth,p+.09*depth) for p in (k[1],r[1],pad)]
            toe=smooth(z,fz+.032,fz+.096)
            overlay(mask,{label+'Thigh':1-u,label+'Shin':u-v,label+'Hock':v-q,
                          label+'Foot':q*(1-toe),label+'Toes':q*toe})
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
        t=(frame-1)/48
        phase=2*pi*t
        small=key in ('anky','stego','brachio')
        stride=.28 if small else .42
        dip=(.047 if small else .101)*sin(phase)
        if key=='deino':dip+=.14*(1+cos(phase))
        if key=='theri':dip-=.084*(1+sin(phase))
        rotate('Neck',dip*.47,.053*sin(phase))
        rotate('UpperNeck',dip*.33,.061*sin(phase))
        rotate('Skull',dip*.2+.027*cos(phase*2),.079*sin(phase),.074*cos(phase))
        rotate('Tail',.033*sin(phase),.072*cos(phase))
        rotate('TailTip',.029*sin(phase-.5),.08*cos(phase-.6))
        for side,sign in [('L',-1),('R',1)]:
            if flyer:
                for j,stem in enumerate(['Wing','Hind']):
                    rotate(side+stem,0,.046*sin(phase),sign*(.16 if j==0 else .064)*cos(phase))
                    rotate(side+stem+'Tip',0,0,sign*.09*cos(phase-.74))
            elif not quad:
                reach=.32*(1+sin(phase)) if key=='theri' else .082*sign*sin(phase)
                rotate(side+'Arm',-reach,0,sign*.034*cos(phase))
                rotate(side+'Hand',-.35*reach)
        for label,h,k,r,f,sign,fore in legs:
            u=(t+.5*(sign>0)+.25*fore)%1
            swing=max(0,2*u-1)
            dx=stride*(.25-u+.5*(1-cos(pi*swing)))
            lift=(.039 if small else .057)*sin(pi*swing)**2
            reach=r[0]-h[0]+dx
            down=h[1]-r[1]-lift
            d=hypot(reach,down)
            a,b=dist(h,k),dist(k,r)
            bend=-1 if fore else 1
            middle=atan2(reach,down)
            thigh=angle(h,k)-middle-bend*cosine((a*a+d*d-b*b)/(2*a*d))
            shin=angle(k,r)-middle+bend*cosine((b*b+d*d-a*a)/(2*b*d))
            rotate(label+'Thigh',thigh)
            rotate(label+'Shin',shin-thigh)
            rotate(label+'Hock',-shin)
            rotate(label+'Foot',.14*sin(2*pi*swing)*sin(pi*swing))
            rotate(label+'Toes',-.102*sin(pi*swing)**2)
    obj.animation_data.action.name=name.title()+(' | Glide' if flyer else ' | Stride')
    scene.frame_set(1)
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/(name+'.blend')),compress=True)
    bpy.ops.export_scene.gltf(filepath=str(folder/(name+'.glb')),export_format='GLB',
        export_image_format='JPEG',export_jpeg_quality=91,export_animations=True,
        export_force_sampling=True,export_animation_mode='ACTIVE_ACTIONS',export_optimize_animation_size=True)
for name in sys.argv[sys.argv.index('--')+2:]:rig(name)
