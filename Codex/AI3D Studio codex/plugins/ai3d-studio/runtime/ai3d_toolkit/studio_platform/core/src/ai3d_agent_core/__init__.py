"""Shared AI3D Studio core. Agent-neutral, no bpy, no UI, no host-specific plugin imports."""
from .version import __version__, CORE_API_VERSION, CORE_LICENSE
from .contracts import SchemaRegistry, ContractError
from .registry import SharedSkillRegistry, RegistryError
from .artifacts import ArtifactStore, ArtifactError
from .jobs import JobManager, RuntimeLayout, EventLog, JobError
from .modules import ModuleArtifactError, validate_module_artifact
from .locks import collect_runtime_dependencies, runtime_adapter_identity, skill_lock_entries, release_lock_document
__all__=["__version__","CORE_API_VERSION","CORE_LICENSE","SchemaRegistry","ContractError","SharedSkillRegistry","RegistryError","ArtifactStore","ArtifactError","JobManager","RuntimeLayout","EventLog","JobError","ModuleArtifactError","validate_module_artifact","collect_runtime_dependencies","runtime_adapter_identity","skill_lock_entries","release_lock_document"]
