"""Recursive structure decomposition for the DSH MVP engine project."""
from __future__ import annotations
from datetime import datetime, timezone


def utc_now():
    return datetime.now(timezone.utc).isoformat()


STRUCTURE_REQUIRED = (
    "module_id", "name", "type", "parent_module_id", "reference_roi", "relative_position",
    "size_ratio", "material_requirements", "modeling_requirements", "connections",
    "is_movable", "responsible_skill", "prerequisites", "acceptance_criteria", "epistemic_status",
)


def _node(**kw):
    missing = [k for k in STRUCTURE_REQUIRED if k not in kw]
    if missing:
        raise ValueError("structure node missing " + ",".join(missing))
    return kw


def decompose_structure(bundle):
    if bundle.get("profile") == "terran_mining_drone_v1":
        from .drone_structure import decompose_drone_structure
        return decompose_drone_structure(bundle)
    if bundle.get("profile") != "engine_cutaway_v1" or not bundle.get("part_rois"):
        raise ValueError("MVP structure profile requires an engine_cutaway_v1 ReferenceBundle with part ROIs")
    parts = bundle["part_rois"]
    roi = {p["node_id"]: p["roi_norm"] for p in parts}
    criteria = {p["node_id"]: p["visual_acceptance_criteria"] for p in parts}
    nodes = [
        _node(
            module_id="r2.engine.assembly", name="Reference-2 industrial turbine/compressor engine (MVP scope)",
            type="total_assembly", parent_module_id=None, reference_roi=bundle["subject_bounds"]["main_view_roi_norm"],
            relative_position=[0.0, 0.0, 0.0], size_ratio={"design_bbox_m_approx": [7.4, 3.0, 3.2], "basis": "design relative, not measured CAD"},
            material_requirements="Mixed dark forged alloy, gunmetal/cast steel, painted casing, rubber/orange/copper harness, amber emissive/paint markers",
            modeling_requirements="Assemble only accepted immutable modules on shared X-axis design frame at nominal centre z=1.75 m; keep blade master instancing and rotor control explicit.",
            connections=["r2.front.rotor mounted coaxially in r2.front.housing_core", "r2.external.piping routed externally on housing", "r2.support.skid supports casing/core from below"],
            is_movable=False, responsible_skill="mvp.assembly", prerequisites=["r2.front.rotor.blade.master", "r2.front.rotor.hub_spinner", "r2.front.housing_core", "r2.external.piping", "r2.support.skid"],
            acceptance_criteria=["Final .blend reopens with every accepted module version recorded and preview rendered", "Rotor group mechanically parented separately from fixed casing/support", "Overall technical QA passes while visual review remains explicitly NOT_REVIEWED until a human/agent records it"],
            epistemic_status="INFERRED_TOTAL_ASSEMBLY_FROM_VISIBLE_REFERENCE", buildable=False, children=["r2.front.rotor", "r2.front.housing_core", "r2.external.piping", "r2.support.skid", "r2.front.rotor.motion_group", "r2.material.blade_alloy", "r2.material.casing_steel", "r2.material.harness_elastomer"],
        ),
        _node(
            module_id="r2.front.rotor", name="Front fan rotor sub-assembly", type="sub_assembly", parent_module_id="r2.engine.assembly",
            reference_roi=roi["r2.front.rotor.blade.master"], relative_position={"from_assembly_origin_m": [-3.14, 0.0, 1.75], "frame": "shared X-axis design frame"},
            size_ratio={"fan_tip_diameter_to_housing_outer_diameter": "about 2.33 / 2.97 design units", "basis": "reference-relative estimate"},
            material_requirements="Dark forged blade alloy, dark forged hub alloy, satin forged spinner alloy, selective machined highlights",
            modeling_requirements="Rotor members are separate accepted modules: single master blade then coaxial arrangement; hub/spinner builder does not duplicate blade geometry.",
            connections=["blade roots emerge from hub collar behind spinner", "hub/spinner and blade array share main X axis through (y=0,z=1.75)"],
            is_movable="YES_RIGID_ROTATION_HYPOTHESIS", responsible_skill=None, prerequisites=["r2.front.rotor.blade.master", "r2.front.rotor.hub_spinner"],
            acceptance_criteria=["Blade array is radially symmetric and shares coaxial rotor control", "No drive speed/direction/bearing kinematics claimed from single image"],
            epistemic_status="INFERRED_FROM_VISIBLE_COAXIAL_GEOMETRY", buildable=False, children=["r2.front.rotor.blade.master", "r2.front.rotor.hub_spinner", "r2.front.rotor.motion_group"],
        ),
        _node(
            module_id="r2.front.rotor.blade.master", name="Fan blade master (single closed twisted blade)", type="modeling_part", parent_module_id="r2.front.rotor",
            reference_roi=roi["r2.front.rotor.blade.master"], relative_position={"root_radius_m_design": 0.405, "tip_radius_m_design": 1.165, "base_angle_rad": 0.0, "axis": "main X"},
            size_ratio={"radial_span_m_design": [0.405, 1.165], "max_chord_m_design": 0.169, "nominal_count": 30, "count_epistemic": "estimated 28-32 periodicity, 30 nominal"},
            material_requirements="Dark forged titanium/refractory-like alloy; subdued faces, selective lighter edge response; exact alloy unknown",
            modeling_requirements="Build one closed, manifold, finite-thickness twisted NACA-like section loft from 14 radial sections; no casing/spinner/hose geometry in this module; Assembly instances linked copies around rotor X axis.",
            connections=["root sits in hub root-seat annulus at r≈0.405 m design", "tip approaches casing inner envelope at r≈1.165 m design; clearance inferred"],
            is_movable=True, responsible_skill="mvp.blade_master", prerequisites=[],
            acceptance_criteria=criteria["r2.front.rotor.blade.master"],
            epistemic_status="VISIBLE_OUTLINE_OBSERVED_SECTION_VALUES_INFERRED", buildable=True, source_roi_views=["fan_main", "fan_detail_inset"],
        ),
        _node(
            module_id="r2.front.rotor.hub_spinner", name="Forged fan hub and pointed satin spinner", type="modeling_part", parent_module_id="r2.front.rotor",
            reference_roi=roi["r2.front.rotor.hub_spinner"], relative_position={"axis": "main X", "nose_tip_x_m_design": -4.33, "hub_rear_x_m_design": -2.875, "centre_z_m_design": 1.75},
            size_ratio={"spinner_max_radius_m_design": 0.443, "hub_max_radius_m_design": 0.456, "radial_root_seat_design_m": 0.454},
            material_requirements="Satin/metallic dark alloy spinner with broad soft highlights; darker forged hub and machined steel lands",
            modeling_requirements="Build coaxial lathed hub body, machined lands, root-seat ring copies and pointed smooth ogive spinner with backing flange; do not build blades or casing.",
            connections=["coaxial with blade master at x≈-3.14", "front-facing spinner extends forward of fan plane", "root seats represent inferred blade insertion locations"],
            is_movable=True, responsible_skill="mvp.rotor_hub_spinner", prerequisites=[],
            acceptance_criteria=criteria["r2.front.rotor.hub_spinner"], epistemic_status="VISIBLE_SILHOUETTE_OBSERVED_ROOT_SEATS_INFERRED", buildable=True,
        ),
        _node(
            module_id="r2.front.housing_core", name="Front inlet housing, layered casing bands and rear core drum", type="modeling_part", parent_module_id="r2.engine.assembly",
            reference_roi=roi["r2.front.housing_core"], relative_position={"axis": "main X", "front_ring_x_m_design": -3.56, "rear_drum_end_x_m_design": 3.66, "centre_z_m_design": 1.75},
            size_ratio={"max_outer_radius_m_design": 1.485, "front_ring_axial_width_m_design": 0.40, "overall_axial_extent_m_design": 7.3},
            material_requirements="Cast gunmetal core, blue-gray painted outer ring/bands, dark inlet/back tunnel, machined steel accents, warm amber emissive inserts",
            modeling_requirements="Build fixed housing assembly: revolved casing core, thick chamfered front outer ring, selected raised bands, dark fan back tunnel, rear drum/rim/plug and emissive inlet lamp cassettes. No blades/spinner/pipes/skid.",
            connections=["front ring surrounds rotor tip radius with inferred clearance", "pipes must remain outside outer envelope", "supports attach beneath casing/core"],
            is_movable=False, responsible_skill="mvp.housing_core", prerequisites=[],
            acceptance_criteria=criteria["r2.front.housing_core"], epistemic_status="VISIBLE_SILHOUETTE_AND_BANDS_OBSERVED_INTERNALS_INFERRED", buildable=True,
        ),
        _node(
            module_id="r2.external.piping", name="External braided feed hose, orange return hose and rigid copper-coloured manifold", type="modeling_part", parent_module_id="r2.engine.assembly",
            reference_roi=roi["r2.external.piping"], relative_position={"route_frame": "upper/front exterior around main X axis", "centre_z_m_design": 1.75},
            size_ratio={"tube_radii_m_design": [0.060, 0.050, 0.038], "route_axial_extent_m_design": [-2.92, 0.62], "required_clearance_m": 0.035},
            material_requirements="Near-black braided/rubber feed hose, orange silicone return section, copper/bronze rigid line, optional steel collars/ends",
            modeling_requirements="Build closed mesh tubes along smooth sampled routes. v1 compact_nominal follows close casing estimate; QA must check actual route samples against housing envelope and required radial clearance. Repair uses positive clearance offset and emits new version, never overwrites v1.",
            connections=["hose/fittings connect to unseen casing ports (inferred, not modelled)", "all monitored pipes external to housing envelope with radial clearance ≥ 0.035 m design"],
            is_movable=False, responsible_skill="mvp.piping", prerequisites=[],
            acceptance_criteria=criteria["r2.external.piping"], epistemic_status="VISIBLE_EXTERNAL_LINES_OBSERVED_PORTS_AND_FLUIDS_UNCONFIRMED", buildable=True,
        ),
        _node(
            module_id="r2.support.skid", name="Heavy skid, rails, pedestals and hazard markings", type="modeling_part", parent_module_id="r2.engine.assembly",
            reference_roi=roi["r2.support.skid"], relative_position={"ground_z_m_design": 0.0, "engine_axis_z_m_design": 1.75},
            size_ratio={"skid_length_m_design": 7.0, "skid_width_m_design": 1.95, "skid_base_height_m_design": 0.20},
            material_requirements="Dark blue-gray painted steel base/pedestals, cast gunmetal rails/caps, darker foot pads, amber hazard paint",
            modeling_requirements="Build wide low fabricated skid, lengthwise rails, paired pedestals with caps and amber hazard stripes; fixed structure only, not part of rotating control.",
            connections=["supports bottom of housing/core at front and mid-rear stations", "fixed relative to rotor group"],
            is_movable=False, responsible_skill="mvp.support_skid", prerequisites=[],
            acceptance_criteria=criteria["r2.support.skid"], epistemic_status="VISIBLE_SUPPORT_SILHOUETTE_OBSERVED_HIDDEN_FEET_AND_LOADS_UNKNOWN", buildable=True,
        ),
        _node(
            module_id="r2.front.rotor.motion_group", name="Coaxial rigid rotor motion hypothesis", type="motion_structure", parent_module_id="r2.front.rotor",
            reference_roi=roi["r2.front.rotor.blade.master"], relative_position={"pivot_world_m":[0.0,0.0,1.75], "axis_local":[1.0,0.0,0.0]},
            size_ratio={"group": "blades+hubs+spinner", "independent_dof": 1},
            material_requirements="Not a material-bearing part", modeling_requirements="Assembly creates ctrl empty and parents blades/hub/spinner only. Rotation is a testable design hypothesis, not proven operational drive.",
            connections=["children: r2.front.rotor.blade.master instances and r2.front.rotor.hub_spinner"], is_movable="YES_RIGID_ROTATION_HYPOTHESIS",
            responsible_skill=None, prerequisites=["r2.front.rotor.blade.master", "r2.front.rotor.hub_spinner"],
            acceptance_criteria=["Rotor members share parent ctrl about X; housing/piping/support stay fixed", "Any rotation smoke is geometric only, not CFD/strength/operational certification"],
            epistemic_status="INFERRED_MOTION_HYPOTHESIS_NEEDS_REVIEW", buildable=False,
        ),
        _node(
            module_id="r2.material.blade_alloy", name="Dark forged alloy material region (blades/hub/spinner)", type="material_region", parent_module_id="r2.front.rotor.blade.master",
            reference_roi=roi["r2.front.rotor.blade.master"], relative_position="surface material assignment", size_ratio={"affected": "blade faces, hub, spinner optional variants"},
            material_requirements="Preliminary procedural dark forged titanium-like PBR; metallic .5-.9, roughness .25-.42, subtle noise bump",
            modeling_requirements="Not a separate geometry producer. Applied by responsible modeling Skills as preliminary PBR slots; exact alloy not confirmed.",
            connections=["blade master material slot", "hub/spinner material slots"], is_movable="FOLLOWS_ATTACHED_PART", responsible_skill=None, prerequisites=["r2.front.rotor.blade.master"],
            acceptance_criteria=["Material response remains subordinate to geometry; dark satin vs brighter forged highlights visibly distinct"], epistemic_status="INFERRED_APPEARANCE_NOT_ALLOY_IDENTIFICATION", buildable=False,
        ),
        _node(
            module_id="r2.material.casing_steel", name="Cast/painted casing and dark structural steel material regions", type="material_region", parent_module_id="r2.front.housing_core",
            reference_roi=roi["r2.front.housing_core"], relative_position="surface material assignment", size_ratio={"affected": "outer ring/bands/core/rear drum/skid"},
            material_requirements="Gunmetal cast roughness ~.43 with noise/bump; blue-gray painted metal; dark oxide recesses; lighter machined edges",
            modeling_requirements="Not separate geometry. PBR slots owned by housing/support builders.", connections=["housing slots", "support slots"], is_movable=False, responsible_skill=None, prerequisites=["r2.front.housing_core", "r2.support.skid"],
            acceptance_criteria=["Cast vs painted vs machined regions distinguishable under studio lights"], epistemic_status="INFERRED_APPEARANCE", buildable=False,
        ),
        _node(
            module_id="r2.material.harness_elastomer", name="Rubber/braided/orange-copper harness materials", type="material_region", parent_module_id="r2.external.piping",
            reference_roi=roi["r2.external.piping"], relative_position="external harness surface assignment", size_ratio={"affected": "feed hose, return hose, manifold line"},
            material_requirements="Near-black braided/rubber micro-bump, orange silicone low metallic, copper/bronze metallic accents",
            modeling_requirements="Not separate geometry. Applied by piping builder.", connections=["piping material slots"], is_movable="FLEXIBLE_HYPOTHESIS_NOT_VERIFIED", responsible_skill=None, prerequisites=["r2.external.piping"],
            acceptance_criteria=["Three harness materials visibly differentiate under studio lights"], epistemic_status="INFERRED_APPEARANCE_ELASTOMER_FLEX_NOT_SIMULATED", buildable=False,
        ),
    ]
    index = {n["module_id"]: n for n in nodes}
    for n in nodes:
        p = n["parent_module_id"]
        if p is not None and p not in index:
            raise ValueError("unknown parent " + p)
        if n["responsible_skill"] and n.get("buildable") and n["module_id"] not in {p["node_id"] for p in parts}:
            raise ValueError("buildable part lacks ROI " + n["module_id"])
    roots = [n["module_id"] for n in nodes if n["parent_module_id"] is None]
    return {
        "schema_version": "ai3d.structure.tree.v1",
        "project_id": bundle["project_id"],
        "created_utc": utc_now(),
        "reference_sha256": bundle["source"]["sha256"],
        "reference_bundle_id": bundle["bundle_id"],
        "root_ids": roots,
        "strategy": "recursive_assembly_subassembly_parts_with_material_and_motion_views",
        "epistemic_legend": {"OBSERVED": "visible in supplied image", "INFERRED": "engineering hypothesis from visible evidence", "NEEDS_REVIEW": "not confirmed; must not be treated as fact"},
        "nodes": nodes,
        "edges": [
            {"type": "contains", "source": n["parent_module_id"], "target": n["module_id"], "epistemic_state": n["epistemic_status"]}
            for n in nodes if n["parent_module_id"] is not None
        ],
        "notes": ["This is a compact DSH-MVP structure tree, not the historical full 81-node M0 and not a claim of exhaustive decomposition.", "Material regions and motion group are views/roles; only nodes with buildable=true are sent to modeling Skills."],
    }
