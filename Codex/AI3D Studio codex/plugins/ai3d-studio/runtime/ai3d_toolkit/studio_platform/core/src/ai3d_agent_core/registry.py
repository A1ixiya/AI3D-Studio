"""Discover/query canonical shared Skill manifests. Presence or registration never implies quality/dispatch."""
from pathlib import Path
import json,hashlib
from .contracts import default_schemas,ContractError
class RegistryError(ValueError): pass
class SharedSkillRegistry:
    def __init__(self,roots=None,schemas=None):
        self.schemas=schemas or default_schemas(); self._entries={}; self.errors=[]; self.roots=[Path(x).resolve() for x in (roots or [])]
    def load(self):
        self._entries={}; self.errors=[]
        for root in self.roots:
            if not root.exists(): self.errors.append({"path":str(root),"error":"skill root missing"}); continue
            for p in sorted(root.rglob("skill.json")):
                try:
                    raw=p.read_bytes(); doc=json.loads(raw); self.schemas.validate("skill-manifest-v1",doc); doc=dict(doc); doc["_manifest_sha256"]=hashlib.sha256(raw).hexdigest(); doc["_manifest_path"]=str(p.resolve())
                    if doc["id"] in self._entries: raise RegistryError("duplicate Skill id "+doc["id"])
                    self._entries[doc["id"]]=doc
                except Exception as e: self.errors.append({"path":str(p),"error":str(e)})
        return {"loaded":sorted(self._entries),"errors":self.errors}
    def query(self,skill_type=None,capability=None,domain=None,maturity=None):
        out=[]
        for m in self._entries.values():
            if skill_type and m["skill_type"]!=skill_type: continue
            if capability and capability not in m["capabilities"]: continue
            if domain and domain not in m["domains"]: continue
            if maturity and m["maturity"]!=maturity: continue
            out.append(m["id"])
        return sorted(out)
    def get(self,skill_id):
        if skill_id not in self._entries: raise RegistryError("unknown Skill "+str(skill_id))
        return dict(self._entries[skill_id])
    def public_entry(self,skill_id):
        d=self.get(skill_id); d.pop("_manifest_path",None); return d
