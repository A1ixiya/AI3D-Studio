"""Formal JSON Schema loading and versioned validation for shared core boundaries."""
from pathlib import Path
import json
from jsonschema import Draft202012Validator
class ContractError(ValueError): pass
class SchemaRegistry:
    def __init__(self,schema_dir):
        self.dir=Path(schema_dir); self._validators={}
        for p in sorted(self.dir.glob("*.schema.json")):
            name=p.name[:-len(".schema.json")]; schema=json.loads(p.read_text(encoding="utf-8"))
            Draft202012Validator.check_schema(schema); self._validators[name]=Draft202012Validator(schema)
    def validate(self,schema_name,obj):
        if schema_name not in self._validators: raise ContractError("unknown schema "+schema_name)
        errs=sorted(self._validators[schema_name].iter_errors(obj),key=lambda e:list(e.path))
        if errs:
            msgs=[]
            for e in errs[:8]:
                where="/".join(str(x) for x in e.path) or "<root>"; msgs.append(f"{where}: {e.message}")
            raise ContractError("schema "+schema_name+" invalid: "+" | ".join(msgs))
        return True
def default_schemas():
    return SchemaRegistry(Path(__file__).resolve().parents[2]/"schemas")
