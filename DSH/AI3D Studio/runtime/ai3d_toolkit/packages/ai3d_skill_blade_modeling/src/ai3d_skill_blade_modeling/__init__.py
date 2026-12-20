"""AI3D Toolkit professional Skill (experimental): Blade Modeling.

Generic section-driven turbomachinery/fan blade master geometry. This package does not
contain an engine generator or any Reference-2-specific scene. Project recipes live with
the project; reusable methods, contracts and quality checks live here.
"""
__version__ = "0.1.0a0"
SKILL_ID = "blade.modeling"
STATUS = "EXPERIMENTAL_PILOT"
from .methods import BladeSpec, SectionRule, build_naca_section_loft, build_joukowski_guide_loft, METHODS
__all__=["BladeSpec","SectionRule","build_naca_section_loft","build_joukowski_guide_loft","METHODS","__version__","SKILL_ID","STATUS"]
