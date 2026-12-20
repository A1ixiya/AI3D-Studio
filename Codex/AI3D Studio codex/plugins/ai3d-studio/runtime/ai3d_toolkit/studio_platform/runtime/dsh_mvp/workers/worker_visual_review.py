"""mvp.visual_review experimental worker: side-by-side render/reference packet, deterministic image probes and finding adjudication.

Semantic observations are explicitly supplied by the DSH multimodal reviewer through MCP.
The pure-stdlib probes are measurements, not a learned aesthetic score and not photo-level acceptance.
"""
from pathlib import Path
import argparse
import datetime
import hashlib
import json
import math
import struct
import sys
import zlib

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1] / "src"))
from ai3d_dsh_mvp.visual_rules import ALLOWED_VISUAL_ACTIONS, MIN_REWORK_ROUNDS_BEFORE_DELIVERY, VISUAL_REVIEW_SCHEMA, validate_submission


def sha_bytes(data): return hashlib.sha256(data).hexdigest()


def read_png(path):
    data = Path(path).read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n": raise ValueError("not a PNG: " + str(path))
    pos = 8; idat = bytearray(); header = None
    while pos + 12 <= len(data):
        n = struct.unpack(">I", data[pos:pos+4])[0]; typ = data[pos+4:pos+8]; chunk = data[pos+8:pos+8+n]; pos += 12 + n
        if typ == b"IHDR": header = struct.unpack(">IIBBBBB", chunk[:13])
        elif typ == b"IDAT": idat.extend(chunk)
        elif typ == b"IEND": break
    if header is None: raise ValueError("PNG missing IHDR")
    w,h,depth,ctype,comp,flt,interlace = header
    if depth != 8 or interlace != 0 or ctype not in (0,2,4,6): raise ValueError(f"unsupported PNG encoding depth={depth} type={ctype} interlace={interlace}: {path}")
    ch = {0:1,2:3,4:2,6:4}[ctype]; stride = w*ch
    raw = zlib.decompress(bytes(idat)); prev = bytearray(stride); rows = []; rp = 0
    for _ in range(h):
        ft = raw[rp]; src = raw[rp+1:rp+1+stride]; rp += 1 + stride; cur = bytearray(stride)
        if ft == 0: cur[:] = src
        elif ft == 1:
            for i in range(stride): cur[i] = (src[i] + (cur[i-ch] if i >= ch else 0)) & 255
        elif ft == 2:
            for i in range(stride): cur[i] = (src[i] + prev[i]) & 255
        elif ft == 3:
            for i in range(stride):
                a = cur[i-ch] if i >= ch else 0
                cur[i] = (src[i] + ((a + prev[i]) >> 1)) & 255
        elif ft == 4:
            for i in range(stride):
                a = cur[i-ch] if i >= ch else 0; b = prev[i]; c = prev[i-ch] if i >= ch else 0
                p = a + b - c; pa = abs(p-a); pb = abs(p-b); pc = abs(p-c)
                pr = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                cur[i] = (src[i] + pr) & 255
        else: raise ValueError("unknown PNG filter " + str(ft))
        if ch == 3: rows.append(cur)
        elif ch == 4:
            rgb = bytearray(w*3)
            for x in range(w):
                rgb[x*3:x*3+3] = cur[x*4:x*4+3]
            rows.append(rgb)
        elif ch == 1: rows.append(bytearray(v for px in cur for v in (px,px,px)))
        else:
            rgb = bytearray(w*3)
            for x in range(w):
                v=cur[x*2]; rgb[x*3:x*3+3]=bytes((v,v,v))
            rows.append(rgb)
        prev = cur
    return {"width":w,"height":h,"rows":rows,"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data)}


def write_png(path,w,h,rows):
    def chunk(t,d): return struct.pack(">I",len(d))+t+d+struct.pack(">I",zlib.crc32(t+d)&0xffffffff)
    raw=b"".join(b"\x00"+bytes(r) for r in rows)
    data=b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(raw,7))+chunk(b"IEND",b"")
    Path(path).write_bytes(data); return hashlib.sha256(data).hexdigest()


def resize_nn(img,nw,nh):
    w,h=img["width"],img["height"]; rows=[]
    xmap=[min(w-1,int((x+.5)*w/nw))*3 for x in range(nw)]
    for y in range(nh):
        sy=min(h-1,int((y+.5)*h/nh)); src=img["rows"][sy]; row=bytearray(nw*3)
        for x,ix in enumerate(xmap): row[x*3:x*3+3]=src[ix:ix+3]
        rows.append(row)
    return rows


def side_by_side(ref,render,path,panel_w=600,panel_h=338,gap=12,bg=(15,21,29)):
    W=panel_w*2+gap*3; H=panel_h+gap*2; rows=[bytearray(bytes(bg)*W) for _ in range(H)]
    for idx,img in enumerate((ref,render)):
        rr=resize_nn(img,panel_w,panel_h); x0=gap+idx*(panel_w+gap); y0=gap
        for y,row in enumerate(rr): rows[y0+y][x0*3:(x0+panel_w)*3]=row
    return write_png(path,W,H,rows)


def image_metrics(img,step=4):
    w,h=img["width"],img["height"]; samples=[]; lum=[]; sr=0; sg=0; sb=0; sat=0.0; warm=0; n=0; shadows=0; highlights=0
    for y in range(0,h,step):
        row=img["rows"][y]
        for x in range(0,w,step):
            r,g,b=row[x*3],row[x*3+1],row[x*3+2]; n+=1; sr+=r; sg+=g; sb+=b
            Y=0.2126*r+0.7152*g+0.0722*b; lum.append(Y)
            mx=max(r,g,b); mn=min(r,g,b); sat+=(mx-mn)/mx if mx else 0.0
            if Y < 0.18*255: shadows+=1
            if Y > 0.80*255: highlights+=1
            if r > g*1.10 and r > b*1.32 and r > 55 and (r-g) > 10: warm+=1
    lum.sort(); q=lambda p: lum[min(len(lum)-1,int(p*(len(lum)-1)))]
    # Luminance gradient magnitude on a sparse regular grid measures visible micro-contrast/detail energy, not aesthetic quality.
    edges=[]; grad=0.0
    for y in range(step,h-step,step*2):
        ry=img["rows"][y]; rup=img["rows"][y-step]; rdn=img["rows"][y+step]
        for x in range(step,w-step,step*2):
            def Y(row,xx): return 0.2126*row[xx*3]+0.7152*row[xx*3+1]+0.0722*row[xx*3+2]
            gx=abs(Y(ry,x+step)-Y(ry,x-step)); gy=abs(Y(rdn,x)-Y(rup,x)); grad+=math.hypot(gx,gy)/2; edges.append(1)
    return {
        "width":w,"height":h,"aspect":round(w/h,6),
        "mean_rgb_srgb8":[round(sr/n,3),round(sg/n,3),round(sb/n,3)],
        "mean_luma_srgb8":round(sum(lum)/n,3),"luma_p05":round(q(.05),3),"luma_p50":round(q(.50),3),"luma_p95":round(q(.95),3),
        "shadow_fraction_luma_below_18pct":round(shadows/n,5),"highlight_fraction_luma_above_80pct":round(highlights/n,5),
        "mean_saturation_hsv":round(sat/n,5),"warm_pixel_fraction_probe":round(warm/n,5),"microcontrast_gradient_probe":round(grad/max(1,len(edges)),4),
        "probe_sample_step_px":step,"scope":"objective global sRGB/luminance/color/gradient probes; no semantic or photoreal score",
    }


def main():
    args=sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:]
    ap=argparse.ArgumentParser(); ap.add_argument("--mode",choices=["packet","adjudicate"],required=True); ap.add_argument("--out",required=True)
    ap.add_argument("--round",type=int,default=0); ap.add_argument("--reference"); ap.add_argument("--preview"); ap.add_argument("--submission"); ap.add_argument("--packet")
    a=ap.parse_args(args); out=Path(a.out); out.mkdir(parents=True,exist_ok=True)
    if a.mode=="packet":
        ref=read_png(a.reference); render=read_png(a.preview)
        cmp_path=out/"comparison.png"; cmp_sha=side_by_side(ref,render,cmp_path)
        mr=image_metrics(ref); mv=image_metrics(render)
        delta={k:round(mv[k]-mr[k],5) for k in ("mean_luma_srgb8","shadow_fraction_luma_below_18pct","highlight_fraction_luma_above_80pct","mean_saturation_hsv","warm_pixel_fraction_probe","microcontrast_gradient_probe")}
        metrics={"schema_version":"ai3d.dsh_mvp.image_probes.v1","round":a.round,"reference":{"file":Path(a.reference).name,"sha256":ref["sha256"],"bytes":ref["bytes"],**mr},"render":{"file":Path(a.preview).name,"sha256":render["sha256"],"bytes":render["bytes"],**mv},"render_minus_reference":delta,"note":"Global probes expose tonal/detail differences only. They do not decide whether the render looks like the reference and never auto-approve visual quality."}
        (out/"image_metrics.json").write_text(json.dumps(metrics,ensure_ascii=False,indent=2),encoding="utf-8")
        packet={"schema_version":"ai3d.dsh_mvp.visual_review_packet.v1","created_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"round":a.round,"skill_id":"mvp.visual_review","reference":{"path":str(Path(a.reference).resolve()),"sha256":ref["sha256"]},"render":{"path":str(Path(a.preview).resolve()),"sha256":render["sha256"]},"comparison":{"path":cmp_path.name,"width":1236,"height":362,"sha256":cmp_sha},"metrics_file":"image_metrics.json","metrics":metrics,"semantic_review":{"required":True,"reviewer":"DSH multimodal agent","protocol":"Call mvp_submit_visual_review with bounded findings. Evidence here is image-only; no automatic PASS exists.","hard_policy":{"min_rework_rounds_before_delivery":MIN_REWORK_ROUNDS_BEFORE_DELIVERY,"rule":f"Acceptance/delivery is blocked until at least {MIN_REWORK_ROUNDS_BEFORE_DELIVERY} completed reference-comparison rework iterations exist. Early accept submissions are rejected. In each review round before that minimum is reached, submit assessment=rework with at least one bounded improvement finding; only a later round after {MIN_REWORK_ROUNDS_BEFORE_DELIVERY} completed rework rounds may be accepted."},"allowed_targets":"ALLOWED_VISUAL_ACTIONS","instruction":"Compare the actual render with the supplied reference. Route only observed, high-value gaps to the responsible Skill using the bounded action vocabulary. Each mandatory rework iteration should address concrete remaining fidelity gaps."},"allowed_actions":ALLOWED_VISUAL_ACTIONS,"packet_body_sha256":None}
        raw=json.dumps(packet,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode("utf-8"); packet["packet_body_sha256"]=sha_bytes(raw)
        (out/"review_packet.json").write_text(json.dumps(packet,ensure_ascii=False,indent=2),encoding="utf-8")
        print("AI3D_VISUAL_REVIEW_PACKET "+json.dumps({"round":a.round,"comparison_sha256":cmp_sha,"reference_luma":mr["mean_luma_srgb8"],"render_luma":mv["mean_luma_srgb8"],"delta":delta},ensure_ascii=False)); return
    # adjudicate submitted DSH findings into canonical review report
    submission=json.loads(Path(a.submission).read_text(encoding="utf-8")); packet=json.loads(Path(a.packet).read_text(encoding="utf-8"))
    raw_findings=[dict(x,_round=a.round) for x in submission.get("findings",[])]
    valid=validate_submission(submission.get("reviewer"),submission.get("assessment"),submission.get("summary"),raw_findings)
    report={"schema_version":VISUAL_REVIEW_SCHEMA,"review_id":f"visual.{packet['round']:02d}.{sha_bytes(json.dumps(valid,sort_keys=True).encode())[:10]}","round":a.round,"created_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"reviewer":valid["reviewer"],"assessment":valid["assessment"],"summary":valid["summary"],"skill":{"id":"mvp.visual_review","version":"0.2.0","maturity":"EXPERIMENTAL"},"evidence":{"reference_sha256":packet["reference"]["sha256"],"render_sha256":packet["render"]["sha256"],"comparison_sha256":packet["comparison"]["sha256"],"metric_probe_summary":packet["metrics"]["render_minus_reference"]},"findings":valid["findings"],"visual_status_after":("PASS_WITH_NOTES" if valid["summary"] else "PASS") if valid["assessment"]=="accept" else "NEEDS_REWORK","limitations":["DSH multimodal semantic observations are agent-in-the-loop, not a standalone trained aesthetic critic.","Image probes measure global tone/color/gradient only and cannot certify photo-level identity or geometric correctness.","Only bounded pre-reviewed repair actions are accepted; this is not arbitrary code generation."]}
    (out/"visual_review_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print("AI3D_VISUAL_REVIEW_ADJUDICATED "+json.dumps({"round":a.round,"assessment":valid["assessment"],"findings":len(valid["findings"]),"report":str(out/"visual_review_report.json")},ensure_ascii=False))


if __name__=="__main__":
    try: main()
    except Exception:
        import traceback; traceback.print_exc(); sys.exit(1)
