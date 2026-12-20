"""Two independent geometry methods for master blades, operating on supplied Blender scene.

A: explicit radial stations + NACA-style polynomial camber/thickness + cosine chordwise sampling.
B: sparse parametric guide stations -> Catmull-Rom densification + Joukowski complex-map thickness
   + circular-arc camber + swept/canted guide stacking.

Both return an actual closed bmesh solid and a parameter/manufacturing record. Neither knows
about a specific engine. Decisions such as blade count, root seat design and receiver material
belong to the invocation/assembly, not the kernel.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
import cmath, math
import bpy, bmesh

@dataclass(frozen=True)
class SectionRule:
    r: float
    chord: float
    thickness_ratio: float
    camber_ratio: float
    twist_deg: float
    sweep: float = 0.0
    rake: float = 0.0

@dataclass(frozen=True)
class BladeSpec:
    name: str
    axis_x: float
    center_z: float
    sections: tuple[SectionRule,...]
    chord_points: int = 21
    radial_subdivisions: int = 0
    handedness: str = "RIGHT"  # parameterization only; direction of rotation not asserted

def _create_mesh(name,verts,faces,material,col,smooth=True):
    mesh=bpy.data.meshes.new(name+"_Mesh"); mesh.from_pydata(verts,[],faces); mesh.update()
    obj=bpy.data.objects.new(name,mesh); col.objects.link(obj)
    if material is not None: mesh.materials.append(material)
    for p in mesh.polygons: p.use_smooth=smooth
    bm=bmesh.new(); bm.from_mesh(mesh); bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces)); bm.to_mesh(mesh); bm.free(); mesh.update()
    return obj

def _finish_solid(name,rings,material,col):
    n=len(rings[0]); verts=[p for ring in rings for p in ring]; faces=[]
    for i in range(len(rings)-1):
        for j in range(n):
            faces.append((i*n+j,i*n+(j+1)%n,(i+1)*n+(j+1)%n,(i+1)*n+j))
    faces.append(tuple(reversed(range(n)))); faces.append(tuple((len(rings)-1)*n+j for j in range(n)))
    return _create_mesh(name,verts,faces,material,col)

# ------------------------------------------------------------------ Method A
def naca_profile(chord,camber_ratio,thickness_ratio,count=21):
    """Finite-edge closed section: upper LE->TE then lower TE->LE. Polynomial thickness/camber."""
    m=camber_ratio; p=.4; t=thickness_ratio; upper=[]; lower=[]
    for j in range(count):
        xi=.5*(1-math.cos(math.pi*j/(count-1)))
        if xi<p: yc=m/p**2*(2*p*xi-xi*xi); dy=m/p**2*(2*p-2*xi)
        else: yc=m/(1-p)**2*((1-2*p)+2*p*xi-xi*xi); dy=m/(1-p)**2*(2*p-2*xi)
        yt=5*t*(.2969*math.sqrt(max(xi,0))-.1260*xi-.3516*xi*xi+.2843*xi**3-.1036*xi**4)
        yt=max(yt,.0035*(.4+.6*math.sqrt(max(0.0,1-(2*xi-1)**2))))
        th=math.atan(dy)
        upper.append((xi-yt*math.sin(th),yc+yt*math.cos(th)))
        lower.append((xi+yt*math.sin(th),yc-yt*math.cos(th)))
    # center thickness and camber about zero normal offset
    return [((x-.5)*chord,(y-.5*m)*chord) for x,y in upper+lower[::-1]]

def build_naca_section_loft(spec,material,col):
    """METHOD A: each supplied radial station has its own NACA-like polynomial ring."""
    rings=[]; records=[]
    for idx,S in enumerate(spec.sections):
        beta=math.radians(S.twist_deg); ring=[]
        for q,h in naca_profile(S.chord,S.camber_ratio,S.thickness_ratio,spec.chord_points):
            y=S.sweep+q*math.cos(beta)+h*math.sin(beta)
            x=spec.axis_x+S.rake+q*math.sin(beta)-h*math.cos(beta)
            ring.append((x,y,S.r)); 
        # duplicate polar coincident vertices at ring closure are avoided by finite edges
        rings.append(ring); records.append({"index":idx,"s_parameter_r":S.r,"chord":S.chord,"thickness_ratio":S.thickness_ratio,"camber_ratio":S.camber_ratio,"twist_deg":S.twist_deg,"sweep_tangent":S.sweep,"rake_x":S.rake,"profile_point_count":len(ring)})
    obj=_finish_solid(spec.name,rings,material,col)
    return obj,{"method":"A_polynomial_NACA_cosine_loft","section_count":len(rings),"ring_points":len(rings[0]),"parameterization":"NACA 4-digit-like thickness/camber polynomials; cosine spacing; explicit stations","stations":records}

# ------------------------------------------------------------------ Method B
def catmull_rom(points,t,closed=False):
    """Uniform Catmull-Rom scalar/vector interpolation, clamped endpoints for open guides."""
    n=len(points)
    if closed:
        u=(t%1)*n; i=int(math.floor(u))%n; f=u-math.floor(u); p0,p1,p2,p3=[points[(i+k)%n] for k in (-1,0,1,2)]
    else:
        u=max(0.0,min(1.0,t))*(n-1); i=min(n-2,int(math.floor(u))); f=u-i; p0=points[max(0,i-1)];p1=points[i];p2=points[i+1];p3=points[min(n-1,i+2)]
    return .5*((2*p1)+(-p0+p2)*f+(2*p0-5*p1+4*p2-p3)*f*f+(-p0+3*p1-3*p2+p3)*f*f*f)

def joukowski_ring(chord,tc,mc,count):
    """Joukowski complex-map thickness, normalized to target t/c, plus parabolic-arc mean camber.
    Unlike the NACA-like method, thickness comes from image of an offset circle; only one cusp TE point.
    """
    a=.25; delta=max(.0005,tc/1.2)  # calibrated starting point, then exact vertical normalization
    center=complex(-delta*a,0); R=abs(a-center); alpha=cmath.phase(a-center)
    raw=[]
    for j in range(count):
        theta=alpha+2*math.pi*j/count
        zeta=center+R*cmath.exp(1j*theta); z=zeta+a*a/zeta
        raw.append((z.real,z.imag))
    xmin=min(x for x,y in raw); xmax=max(x for x,y in raw); chord_raw=xmax-xmin
    # Symmetric about y=0 for real circle center: scale normal to requested finite maximum thickness.
    ymax=max(abs(y) for x,y in raw); thickness_raw=2*ymax
    prof=[]
    for x,y in raw:
        xi=(x-xmin)/chord_raw
        # crude estimate of thickness ratio; output normal scaling uses symmetric full range
        h=(y/thickness_raw)*tc*chord + mc*chord*4*xi*(1-xi)
        prof.append(((xi-.5)*chord,h))
    return prof

def _densify_guides(guides,subdiv):
    """Interpolate section parameter tuples through guide stations with Catmull-Rom.
    Each tuple: r,chord,tc,mc,twist_deg,sweep,rake. Parameter domain is uniform in guide-index;
    caller supplies subdiv samples per guide interval. Endpoints exact.
    """
    if subdiv<=0: return list(guides)
    cols=list(zip(*guides)); out=[]
    n=len(guides); total=(n-1)*subdiv
    for k in range(total+1):
        t=k/total; vals=[catmull_rom(c,t) for c in cols]; out.append(tuple(vals))
    return out

def build_joukowski_guide_loft(spec,material,col):
    """METHOD B: sparse guide-station parameter curves → Catmull-Rom → Joukowski-mapped rings."""
    guides=[(S.r,S.chord,S.thickness_ratio,S.camber_ratio,S.twist_deg,S.sweep,S.rake) for S in spec.sections]
    params=_densify_guides(guides,spec.radial_subdivisions) if spec.radial_subdivisions>0 else guides
    rings=[]; records=[]
    for idx,p in enumerate(params):
        r,chord,tc,mc,tw,sw,rake=p; beta=math.radians(tw); ring=[]
        for q,h in joukowski_ring(chord,tc,mc,spec.chord_points):
            y=sw+q*math.cos(beta)+h*math.sin(beta); x=spec.axis_x+rake+q*math.sin(beta)-h*math.cos(beta)
            ring.append((x,y,r))
        rings.append(ring); records.append({"index":idx,"r":r,"chord":chord,"thickness_ratio_design":tc,"camber_ratio_design":mc,"twist_deg":tw,"sweep_tangent":sw,"rake_x":rake,"profile_point_count":len(ring)})
    obj=_finish_solid(spec.name,rings,material,col)
    return obj,{"method":"B_Joukowski_complex_map_thickness_parabolic_camber_CatmullRom_guides","guide_count":len(spec.sections),"interpolated_section_count":len(rings),"ring_points":len(rings[0]),"parameterization":"sparse guides, Catmull-Rom densification, circle-image thickness with normalized finite thickness, single cusp trailing edge, parabolic-arc camber","stations":records}

METHODS={"A":{"name":"Polynomial NACA-like section loft","builder":build_naca_section_loft,"requires_radial_subdivisions":False},"B":{"name":"Joukowski guide-curve loft","builder":build_joukowski_guide_loft,"requires_radial_subdivisions":True}}
