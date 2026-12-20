"""Immutable content-addressed Artifact Store. Local P0/A1 foundation; no destructive overwrite API."""
from pathlib import Path
import json,os,hashlib,shutil,datetime,uuid
from .contracts import default_schemas,ContractError
from .version import __version__ as CORE_VERSION
from .locks import collect_runtime_dependencies, release_lock_document
class ArtifactError(ValueError): pass
def _utc(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def _sha_bytes(b): return hashlib.sha256(b).hexdigest()
def _sha_file(p):
    h=hashlib.sha256()
    with open(p,"rb") as f:
        for chunk in iter(lambda:f.read(1<<20),b""): h.update(chunk)
    return h.hexdigest()
class ArtifactStore:
    def __init__(self,home,schemas=None):
        self.home=Path(home).resolve(); self.schemas=schemas or default_schemas(); self.blobs=self.home/"blobs"/"sha256"; self.manifests=self.home/"manifests"; self.blobs.mkdir(parents=True,exist_ok=True); self.manifests.mkdir(parents=True,exist_ok=True)
    def _manifest_path(self,aid,ver): return self.manifests/self._safe_id(aid)/(self._safe_version(ver)+".json")
    @staticmethod
    def _safe_id(s):
        if not s or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789._-" for c in s): raise ArtifactError("artifact_id must match lower-case id pattern")
        return s
    @staticmethod
    def _safe_version(s):
        if not s or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._+-" for c in s): raise ArtifactError("version contains unsafe characters")
        return s
    def _put_blob(self,data):
        sha=_sha_bytes(data); target=self.blobs/sha[:2]/sha; target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists():
            if target.stat().st_size!=len(data) or _sha_file(target)!=sha: raise ArtifactError("existing content-addressed blob corrupted: "+sha)
            return sha,target,False
        tmp=target.with_suffix(".tmp."+uuid.uuid4().hex)
        with open(tmp,"wb") as f: f.write(data); f.flush(); os.fsync(f.fileno())
        try: os.link(tmp,target); created=True
        except FileExistsError: created=False
        except OSError:
            # Windows filesystems without hardlink support: exclusive create fallback.
            try:
                with open(target,"xb") as f: f.write(data); f.flush(); os.fsync(f.fileno())
                created=True
            except FileExistsError: created=False
        tmp.unlink(missing_ok=True)
        if _sha_file(target)!=sha: raise ArtifactError("blob verification failed after write")
        return sha,target,created
    def put_bytes(self,artifact_id,version,kind,data,media_type,metadata=None,producer=None):
        if not isinstance(data,(bytes,bytearray)): raise TypeError("data must be bytes")
        aid=self._safe_id(artifact_id); ver=self._safe_version(version); sha,target,created=self._put_blob(bytes(data))
        m={"schema_version":"1.0","artifact_id":aid,"version":ver,"kind":kind,"sha256":sha,"bytes":len(data),"created_utc":_utc(),"producer":producer or {"component":"ai3d_agent_core","version":CORE_VERSION,"agent_profile":"unspecified"},"media_type":media_type,"immutable":True,"metadata":metadata or {}}
        self.schemas.validate("artifact-manifest-v1",m); mp=self._manifest_path(aid,ver); mp.parent.mkdir(parents=True,exist_ok=True)
        if mp.exists():
            old=json.loads(mp.read_text(encoding="utf-8"))
            if old["sha256"]==sha and old["bytes"]==len(data): return old,False
            raise ArtifactError(f"immutable version conflict {aid}@{ver}: new version required")
        tmp=mp.with_suffix(".tmp."+uuid.uuid4().hex); tmp.write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding="utf-8"); os.replace(tmp,mp); return m,True
    def put_file(self,artifact_id,version,kind,path,media_type=None,metadata=None,producer=None):
        p=Path(path); return self.put_bytes(artifact_id,version,kind,p.read_bytes(),media_type or "application/octet-stream",metadata,producer)
    def get(self,artifact_id,version=None):
        aid=self._safe_id(artifact_id)
        if version is None:
            d=self.manifests/aid; files=sorted(d.glob("*.json"),key=lambda p:p.stat().st_mtime_ns) if d.exists() else []
            if not files: raise ArtifactError("unknown artifact "+aid)
            mp=files[-1]
        else: mp=self._manifest_path(aid,version)
        if not mp.exists(): raise ArtifactError(f"unknown artifact/version {aid}@{version}")
        return json.loads(mp.read_text(encoding="utf-8"))
    def list(self,kind=None,artifact_id=None):
        out=[]
        for mp in sorted(self.manifests.rglob("*.json")):
            try:
                m=json.loads(mp.read_text(encoding="utf-8")); self.schemas.validate("artifact-manifest-v1",m)
                if kind and m["kind"]!=kind: continue
                if artifact_id and m["artifact_id"]!=artifact_id: continue
                m=dict(m); m["_manifest_relpath"]=mp.relative_to(self.home).as_posix(); out.append(m)
            except Exception as e: raise ArtifactError("invalid stored manifest "+str(mp)+": "+str(e))
        return out
    def blob_path(self,manifest):
        sha=manifest["sha256"]; return self.blobs/sha[:2]/sha
    def read_bytes(self,artifact_id,version=None):
        m=self.get(artifact_id,version); p=self.blob_path(m)
        if not p.exists(): raise ArtifactError("missing blob for "+artifact_id)
        b=p.read_bytes()
        if _sha_bytes(b)!=m["sha256"]: raise ArtifactError("blob hash mismatch "+artifact_id)
        return b
    def verify_all(self):
        ms=self.list(); checked=0
        for m in ms:
            p=self.blob_path(m)
            if not p.exists() or p.stat().st_size!=m["bytes"] or _sha_file(p)!=m["sha256"]: raise ArtifactError("artifact verification failed: "+m["artifact_id"]+"@"+m["version"])
            checked+=1
        return {"ok":True,"manifests":checked,"blobs":len({m["sha256"] for m in ms})}
    def build_runtime_lock(self,*,agent_profile,channel,adapter,runtime_dependencies=None,skills=None):
        deps=list(runtime_dependencies) if runtime_dependencies is not None else collect_runtime_dependencies()
        lock=release_lock_document(self,agent_profile=agent_profile,channel=channel,adapter=adapter,runtime_dependencies=deps,skills=list(skills or []))
        return lock
    def write_runtime_lock(self,path,*,agent_profile,channel,adapter,runtime_dependencies=None,skills=None):
        lock=self.build_runtime_lock(agent_profile=agent_profile,channel=channel,adapter=adapter,runtime_dependencies=runtime_dependencies,skills=skills)
        p=Path(path); p.parent.mkdir(parents=True,exist_ok=True); tmp=p.with_name(p.name+".tmp."+uuid.uuid4().hex)
        with open(tmp,"w",encoding="utf-8") as f:
            json.dump(lock,f,ensure_ascii=False,indent=2); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,p); return lock
