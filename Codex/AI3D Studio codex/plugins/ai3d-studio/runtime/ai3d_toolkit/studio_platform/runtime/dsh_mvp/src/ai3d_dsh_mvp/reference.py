"""Reference Analysis v1: deterministic image facts + DSH multimodal agent observations.

This is an experimental agent-in-the-loop analyzer, not a claim of generic automatic CV.
Photo-derived geometry is always marked inferred/uncertain rather than measured fact.
"""
from __future__ import annotations
import hashlib
import re
import struct
from datetime import datetime, timezone
from pathlib import Path


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _image_size(data, suffix):
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        return list(struct.unpack(">II", data[16:24]))
    if suffix.lower() in (".jpg", ".jpeg"):
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return [w, h]
            if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                i += 2
            else:
                seglen = struct.unpack(">H", data[i + 2:i + 4])[0]
                i += 2 + seglen
    raise ValueError("MVP reference analyzer supports PNG/JPEG dimensions; unsupported image: " + suffix)


def _roi_px(box, width, height):
    return [round(box[0] / width, 6), round(box[1] / height, 6), round(box[2] / width, 6), round(box[3] / height, 6)]


def _observation(oid, statement, kind="OBSERVED_VISIBLE_IMAGE", confidence="MEDIUM", source="DSH multimodal observation of supplied image"):
    return {"id": oid, "statement": statement, "epistemic_state": kind, "confidence": confidence, "source": source}


def _engine_profile(width, height, description):
    def roi(x0, y0, x1, y1):
        return _roi_px([x0, y0, x1, y1], width, height)

    fan_main = roi(0, 80, 590, 900)
    fan_inset = roi(1400, 0, 1672, 230)
    return {
        "subject_bounds": {"main_view_roi_norm": roi(12, 30, 1374, 919), "main_view_pixels": [12, 30, 1374, 919],
                           "note": "Approximate visible hero-engine bounds in the main view; right-side detail insets excluded. Not a calibrated segmentation."},
        "observations": [
            _observation("OBS-001", "The reference is one multi-panel sheet: a large oblique hero view of an exposed industrial turbine/compressor engine on the left and four narrow right-side detail inset panels.", "OBSERVED_VISIBLE_IMAGE", "HIGH"),
            _observation("OBS-002", "The hero view shows a large circular front fan opening at left with many dark twisted radial blades, a pointed metallic spinner at centre, and layered rings around the lip.", "OBSERVED_VISIBLE_IMAGE", "HIGH"),
            _observation("OBS-003", "The front casing is dark cast/painted steel with lighter machined bands, bolts, and amber/orange glowing rectangular inserts around the inlet ring.", "OBSERVED_VISIBLE_IMAGE", "HIGH"),
            _observation("OBS-004", "A long core housing extends rearward to the right, with external dark hoses, rigid metal tubes, orange/amber elastomer sections, copper-coloured fittings, filters/canisters and a box-like gearbox cover on the near side.", "OBSERVED_VISIBLE_IMAGE", "HIGH"),
            _observation("OBS-005", "The engine is carried on a heavy dark fabricated skid with sloping pedestals, feet, braces and amber hazard markings.", "OBSERVED_VISIBLE_IMAGE", "HIGH"),
            _observation("INF-001", "A coaxial front rotor group (blades, hub, spinner) is inferred to rotate together around the engine main X axis; speed, drive, direction and bearing internals are not observed.", "INFERRED_FROM_VISIBLE_GEOMETRY", "MEDIUM"),
            _observation("INF-002", "Blade count is estimated from visible radial periodicity at about 28-32; design nominal 30 is an assumption, not a measured count.", "MODEL_INFERENCE", "LOW_MEDIUM"),
            _observation("INF-003", "Absolute scale/material grades/internal flow path are not available from this single image; all model dimensions are design-relative metres.", "MODEL_INFERENCE", "HIGH_AS_LIMITATION"),
            _observation("REQ-001", "Project description scopes this DSH MVP to a traceable simplified technical candidate of the front fan, casing/core, exposed piping and skid; photo-level fidelity is not presupposed.", "DECLARED_BY_USER_PROJECT_BRIEF", "HIGH", "project_description"),
        ],
        "visible_regions": [
            {"id": "VIS-FAN", "label": "Front fan blades and inlet mouth", "roi_norm": fan_main, "coverage": "front/three-quarter visible annulus; inner roots partly hidden by spinner and shadow"},
            {"id": "VIS-SPINNER", "label": "Pointed spinner and hub root collar", "roi_norm": roi(100, 260, 430, 620), "coverage": "near-side silhouette and satin highlight visible"},
            {"id": "VIS-CASING", "label": "Front inlet ring, layered casing and rear drum silhouette", "roi_norm": roi(0, 35, 1375, 880), "coverage": "near/top/front surfaces visible; far side hidden"},
            {"id": "VIS-PIPES", "label": "External hoses, rigid lines, canisters and fittings", "roi_norm": roi(360, 35, 1320, 750), "coverage": "upper and camera-facing harness visible; attachment back sides hidden"},
            {"id": "VIS-SKID", "label": "Skid base, pedestals, braces and hazard markings", "roi_norm": roi(90, 635, 1365, 925), "coverage": "front-facing support structure visible"},
            {"id": "VIS-INSET-FAN", "label": "Top-right fan detail inset", "roi_norm": fan_inset, "coverage": "higher-contrast fan/ring detail; lighting/angle may differ"},
        ],
        "occluded_regions": [
            {"id": "OCC-REAR", "label": "Engine rear/back side and underside between skid rails", "roi_or_node": "rear hemisphere not facing camera", "state": "OCCLUDED_OR_UNOBSERVED"},
            {"id": "OCC-ROOTS", "label": "Blade root insertions into hub behind spinner shadow", "roi_or_node": fan_main, "state": "OCCLUDED_INFERRED_CONNECTION"},
            {"id": "OCC-INTERNALS", "label": "Shaft, bearings, combustor/compressor stages and internal ducts", "roi_or_node": "inside casing", "state": "UNOBSERVED_INTERNAL"},
            {"id": "OCC-PIPE-BACK", "label": "Back-side connections of external hoses/fittings", "roi_or_node": "VIS-PIPES", "state": "OCCLUDED"},
        ],
        "uncertain_regions": [
            {"id": "UNC-COUNT", "label": "Exact blade count and spacing", "reason": "oblique dark repeated blades, partial merges/occlusion", "range": "28-32 visible periodicity; nominal 30"},
            {"id": "UNC-SCALE", "label": "Absolute dimensions / material grades", "reason": "single perspective image without scale reference", "range": "design-relative only"},
            {"id": "UNC-TIP", "label": "Tip gap and root interface details", "reason": "dark compressed region behind lip / spinner", "range": "not measurable from pixels"},
            {"id": "UNC-IDENTITY", "label": "Exact unseen part identities/functions in rear harness and boxes", "reason": "shadow, overlap, generic fictional engine art", "range": "hypotheses only"},
        ],
        "subject_proportions": {
            "basis": "approximate normalized pixel extents in hero view; perspective-distorted and not calibrated",
            "hero_span": {"x_norm_approx": [0.01, 0.82], "y_norm_approx": [0.04, 0.975]},
            "fan_aperture_diameter_to_engine_length": "front opening is roughly one quarter to one third of total visible engine length in projection",
            "spinner_base_to_fan_opening_radius": "about 0.32-0.40 visually; perspective dependent",
            "fan_root_to_tip_radius": "root emerges around 0.35-0.40 of opening radius; exact root hidden",
            "skid_length_to_engine_length": "roughly comparable, skid extends slightly beyond ends",
        },
        "material_regions": [
            {"id": "MAT-BLADES", "material_hint": "dark forged titanium/refractory-like alloy; charcoal, low-sheen broad faces with edge catches", "roi_norm": fan_main, "target_on_model": "blade faces; exact alloy unknown"},
            {"id": "MAT-HUB-SPINNER", "material_hint": "dark satin forged alloy / brushed gunmetal with broad silver-gray highlights", "roi_norm": roi(100, 260, 430, 620), "target_on_model": "hub, spinner"},
            {"id": "MAT-CASING", "material_hint": "gunmetal cast and blue-gray painted steel; machined lighter bands, dark recesses", "roi_norm": roi(0, 35, 1375, 880), "target_on_model": "front ring, casing, rear drum"},
            {"id": "MAT-EMISSIVE", "material_hint": "warm amber/orange emissive rectangular inlet lamps and hazard paint", "roi_norm": roi(20, 170, 480, 820), "target_on_model": "ring lamps and skid hazard stripes"},
            {"id": "MAT-RUBBER-HOSE", "material_hint": "near-black rubber/braided sleeving with low gloss and raised weave/bump", "roi_norm": roi(380, 50, 1320, 700), "target_on_model": "feed/return hoses"},
            {"id": "MAT-ORANGE-COPPER", "material_hint": "orange silicone heat-sleeved sections and copper/bronze fittings", "roi_norm": roi(380, 50, 1320, 700), "target_on_model": "return hose and manifold line"},
            {"id": "MAT-SKID", "material_hint": "dark painted structural steel / cast gunmetal, worn edges, amber markings", "roi_norm": roi(90, 635, 1365, 925), "target_on_model": "support skid and pedestals"},
        ],
        "key_visual_features": [
            "Dominant circular front fan opening with many dense twisted dark blades and pointed central spinner",
            "Layered concentric front inlet ring with alternating dark/cast and lighter machined bands and amber lamp inserts",
            "Long heavy core silhouette tapering toward a large rear drum",
            "Dense upper/front external harness of bent dark hoses, metal lines, orange sleeves and cylindrical filters",
            "Heavy low skid frame with sloped pedestals and hazard chevrons; dark industrial blue-grey workshop backdrop",
            "Strong warm amber practical lights contrasting cool dark steel alloys",
        ],
        "part_rois": [
            {
                "node_id": "r2.front.rotor.blade.master", "name": "Master fan blade", "roi_norm": fan_main, "detail_roi_norm": fan_inset,
                "visible_features": ["dark twisted broad faces", "narrow root widening to mid/outboard chord then narrowing tip", "radial repetition around spinner", "thin bright edge catches"],
                "not_confirmed": ["exact section coordinates", "exact count", "root attachment geometry", "tip clearance"],
                "visual_acceptance_criteria": [
                    "Single closed twisted blade silhouette reads as a tapered fan blade from hero/front views, not a flat plate or primitive box",
                    "Array of 30 nominal blades establishes dense radial fan rhythm behind the inlet ring; no blade crosses the ring",
                    "Dark forged-alloy response is subdued with selective edge highlights; absence of photo-level surface fidelity is stated, not hidden",
                ],
            },
            {
                "node_id": "r2.front.rotor.hub_spinner", "name": "Hub and pointed spinner", "roi_norm": roi(100, 260, 430, 620),
                "visible_features": ["pointed axial spinner", "satin metallic highlight bands", "broad forged hub collar behind cone"],
                "not_confirmed": ["bearing/shaft internals", "rear hub interface"],
                "visual_acceptance_criteria": ["Pointed spinner silhouette is centered on fan axis with smooth ogive transition and satin metallic shading", "Hub collar and root seats visually support the blade roots without claiming observed bearing internals"],
            },
            {
                "node_id": "r2.front.housing_core", "name": "Front housing, layered inlet/casing and rear drum", "roi_norm": roi(0, 35, 1375, 880),
                "visible_features": ["concentric thick front ring", "chamfered alternating bands", "amber lamp inserts", "long dark core drum ending large rear rim"],
                "not_confirmed": ["internal stages", "far-side exact bands", "cast alloy/grade"],
                "visual_acceptance_criteria": ["Front ring visually surrounds fan with layered thickness and amber inserts", "Casing/core silhouette extends rearward to a larger rear drum and reads as heavy machined/cast housing rather than a plain cylinder", "Ring and core are fixed relative to rotor motion group"],
            },
            {
                "node_id": "r2.external.piping", "name": "External feed/return hoses and manifold", "roi_norm": roi(360, 35, 1320, 750),
                "visible_features": ["several bent dark, orange and metallic lines over upper/front casing", "braided/rubber surface variation", "copper/orange fittings"],
                "not_confirmed": ["exact unseen port locations and fluid function", "rear connections"],
                "visual_acceptance_criteria": ["At least three distinct hoses/lines are visible routing along the upper/front casing exterior with smooth bends and material differentiation", "No accepted pipe tube penetrates the housing envelope; required radial clearance is met after repair", "Unseen port/fluid functions remain labelled inferred or unknown"],
            },
            {
                "node_id": "r2.support.skid", "name": "Skid, rails and pedestals", "roi_norm": roi(90, 635, 1365, 925),
                "visible_features": ["wide dark fabricated base", "vertical/sloped support pairs under engine", "amber hazard stripes"],
                "not_confirmed": ["hidden rear feet", "load-bearing calculations"],
                "visual_acceptance_criteria": ["Wide low skid and paired pedestals ground the engine visually with dark painted/cast steel response and amber hazard accents", "Support reads as separate fixed structure below rotating group; no structural certification implied"],
            },
        ],
        "visual_acceptance_global": [
            "Hero render must be actually reviewed by DSH or user; technical success alone cannot set visual PASS",
            "Front fan/spinner/housing silhouette and warm/cool material balance should be recognizable against the reference composition",
            "This MVP is a simplified procedural technical candidate; missing fine hoses, fasteners, panel detail and photoreal wear remain limitations until visually reviewed",
        ],
        "assumptions_and_unknowns": [
            "Single sheet includes multiple insets; they are not separate engine instances",
            "All dimensions are relative design guesses, not measured CAD",
            "Internal shaft/bearings/combustor and unseen rear plumbing are not modelled or confirmed",
            "Occluded regions and low-confidence hypotheses never become OBSERVED facts",
        ],
    }


def _drone_profile(width, height, description):
    """Terran Mining Drone concept-sheet observation profile; ROIs are normalized approximations, not segmentation."""
    def roi(a,b,c,d):
        return [a,b,c,d]
    hero=roi(.37,.09,.955,.94)
    return {
        "subject_bounds": {"main_view_roi_norm": hero, "note": "Hero three-quarter drone in the right two-thirds of the supplied concept sheet. Top-left back view and bottom-left orthographic drawings are alternate views of the same object; logos/typography are sheet graphics and are not modeled."},
        "observations": [
            _observation("DRONE-OBS-001", "The sheet presents a fictional Terran Mining Drone: a large right-side three-quarter hero render, a top-left back view, and bottom-left pale orthographic views on a cool slate-grey technical sheet.", "OBSERVED_VISIBLE_IMAGE", "HIGH"),
            _observation("DRONE-OBS-002", "The rear upper-right body is a large cylindrical brown/bronze ribbed cargo container, wrapped and longitudinally caged by light grey/silver structural rails and bands, receding diagonally up-right from the front.", "OBSERVED_VISIBLE_IMAGE", "HIGH"),
            _observation("DRONE-OBS-003", "The front is dominated by a large circular dark bronze and gunmetal hatch inside a thick layered red-brown/ivory/gunmetal ring. A central dark lock assembly and four chunky radial clamp arms surround the door.", "OBSERVED_VISIBLE_IMAGE", "HIGH"),
            _observation("DRONE-OBS-004", "Light warm-grey/ivory armor shells with dark gunmetal understructure and brick-red accent stripes surround the mid-body. The shells are angular, chamfered and panelized rather than smooth spheres.", "OBSERVED_VISIBLE_IMAGE", "HIGH"),
            _observation("DRONE-OBS-005", "Two elevated white/grey sensor housings sit above the front ring; each carries a cluster of three round warm amber lenses in dark/metal bezels, with black ribbed cable/vent details.", "OBSERVED_VISIBLE_IMAGE", "HIGH"),
            _observation("DRONE-OBS-006", "Peripheral white tool pods flank the ring/body: the labelled mining laser on the left has a dark bezel with a blue-violet lens and amber status bars; the engine side on the right has warm orange emissive vents/nozzles and warning trim.", "OBSERVED_VISIBLE_IMAGE", "HIGH"),
            _observation("DRONE-OBS-007", "Four long slender dark antenna/sensor booms radiate diagonally from the front/mid body, each with a small warm amber emissive tip. Their back-view four-way symmetry is visible at upper-left.", "OBSERVED_VISIBLE_IMAGE", "HIGH"),
            _observation("DRONE-INF-001", "The object is treated as a static, hovering/displayed sci-fi mining drone with coaxial hatch, cargo drum and armor chassis. Internal hinge kinematics, thrust, laser output and cargo opening are not established by the sheet.", "INFERRED_FROM_VISIBLE_GEOMETRY", "MEDIUM"),
            _observation("DRONE-REQ-001", "The user requests a complete DSH workflow pass for this new reference with GPU rendering and a reviewable modeling-process record. This is a procedural hard-surface interpretation, not an EVE game asset rip or a claim of game-engine production topology.", "DECLARED_BY_USER_PROJECT_BRIEF", "HIGH", "project_description"),
        ],
        "visible_regions": [
            {"id":"DV-CARGO","label":"Brown ribbed cargo canister with ivory/silver cage","roi_norm":roi(.60,.12,.90,.58),"coverage":"camera-facing and upper facets visible; rear end mostly hidden"},
            {"id":"DV-FRAME","label":"Ivory armor shells, red/bronze ring, dark girder mid-frame","roi_norm":roi(.44,.25,.85,.88),"coverage":"front/upper/camera side visible; far underside occluded"},
            {"id":"DV-HATCH","label":"Front circular hatch and radial clamps","roi_norm":roi(.40,.34,.70,.92),"coverage":"large oblique near-frontal view; inner door partly shadowed"},
            {"id":"DV-SENSORS","label":"Twin elevated triple-amber lens sensor clusters","roi_norm":roi(.49,.24,.69,.45),"coverage":"three lenses per visible pod; cable backs partly hidden"},
            {"id":"DV-TOOLS","label":"Mining laser / engine tool pods and mounting shells","roi_norm":roi(.38,.43,.86,.84),"coverage":"several angled faces visible; hidden exhaust/barrel interiors inferred"},
            {"id":"DV-ANTENNAE","label":"Four slender diagonal booms with warm tips","roi_norm":roi(.40,.10,.96,.88),"coverage":"all four silhouettes visible in back view; partial overlap in hero"},
            {"id":"DV-BACKVIEW","label":"Back view: circular rear hatch, four booms, two tall amber side lights","roi_norm":roi(.075,.07,.345,.435),"coverage":"alternate view evidence only; not a second drone object"},
            {"id":"DV-ORTHO","label":"Pale orthographic front/side silhouettes","roi_norm":roi(.03,.51,.335,.97),"coverage":"shape/proportion cross-check only; not additional parts"},
        ],
        "occluded_regions": [
            {"id":"DO-REAR","label":"Far side of cargo drum and rear-most end cap","state":"OCCLUDED_IN_HERO"},
            {"id":"DO-UNDER","label":"Underside armor, lower ring clamps and hidden machinery","state":"OCCLUDED_FROM_HERO"},
            {"id":"DO-INNER","label":"Hatch interior, seals, bearings, cargo internals, laser and engine guts","state":"UNOBSERVED_INTERNAL"},
            {"id":"DO-MOUNT","label":"Exact hidden mounting interfaces between pods, cage, antennas and hull","state":"OCCLUDED_INFERRED_CONNECTIONS"},
        ],
        "uncertain_regions": [
            {"id":"DU-COUNT","label":"Exact number of cargo panels, bolts and panel seams","reason":"stylized concept detail partly hidden/shadowed","range":"approximate design counts only"},
            {"id":"DU-TOOLS","label":"Exact function/color assignment of every peripheral pod","reason":"only mining laser, engine, sensors and cargo container are explicitly labelled","range":"visible lens colors used as design cues; other functions inferred"},
            {"id":"DU-QR","label":"Logos, decorative microtext and hazard glyphs","reason":"sheet branding/very small stylized text not a functional geometry requirement","range":"generic industrial labels/amber warning blocks only; no brand logo copied"},
            {"id":"DU-KIN","label":"Whether hatch arms/antennae/cargo shells articulate","reason":"static sheet shows no rig; back and ortho views imply symmetric mounts only","range":"rigid parts in this MVP; kinematics outside scope"},
        ],
        "subject_proportions": {
            "basis":"approximate normalized extents from the hero concept view; perspective-distorted, not calibrated",
            "cargo_drum_diameter_to_hero_body_length":"roughly 0.36-0.42 of visible main body length",
            "front_hatch_outer_ring_diameter_to_cargo_diameter":"roughly 1.15-1.35 in perspective",
            "antenna_span_to_ring_diameter":"roughly 1.8-2.2 including four diagonal booms",
            "hatch_center_to_cargo_axis_offset":"hatch ring dominates the front-left; brown cargo canister is behind it and tilted up-right by the hero view",
        },
        "material_regions": [
            {"id":"DM-IVORY","material_hint":"warm light grey/ivory painted armor with soft matte metallic response and chipped dark edges","target":"sensor pods, tool shells, cargo cage, armor covers"},
            {"id":"DM-RED","material_hint":"muted brick/oxide red painted bands and warning trim","target":"outer front ring collar, shell stripes"},
            {"id":"DM-GUNMETAL","material_hint":"dark gunmetal/blackened forged hardware, deep shadows, satin edges","target":"hatch interior, clamps, understructure, antenna booms"},
            {"id":"DM-BRONZE","material_hint":"brown-bronze aged hatch metal and caramel/rust-brown cargo panels","target":"hatch door, cargo drum"},
            {"id":"DM-SENSOR-EMISSIVE","material_hint":"warm golden amber circular lenses and narrow status strips","target":"six sensor lenses, pod status bars, antenna tips"},
            {"id":"DM-LASER-EMISSIVE","material_hint":"cool blue-violet glassy lens with restrained glow","target":"mining laser aperture"},
            {"id":"DM-ENGINE-EMISSIVE","material_hint":"hot orange/amber vents and exhaust glow","target":"engine pod"},
            {"id":"DM-CABLE","material_hint":"black ribbed rubber/braided cable","target":"sensor/pod harness around frame"},
        ],
        "key_visual_features": [
            "Large dark bronze/gunmetal circular front hatch with layered rim and chunky radial clamps",
            "Thick muted-red outer ring band contrasting warm ivory armor shells",
            "Oversized brown panelized cargo canister with pale/silver longitudinal cage rails",
            "Twin white elevated sensor pods with three golden round lenses each",
            "White peripheral tool pods: one blue-violet mining laser aperture, one hot-orange engine vent side",
            "Four radiating long dark antenna booms with amber emissive tips",
            "Dense hard-surface panel gaps, fasteners, cables, industrial warning blocks and layered angular armor",
            "Cool slate-grey studio sheet background with restrained luminance; object is darker gunmetal/brown with sparse warm lights",
        ],
        "part_rois": [
            {"node_id":"drone.terran.cargo_drum","name":"Rear cargo container and pale truss cage","roi_norm":roi(.61,.12,.895,.56),
             "visible_features":["large brown cylindrical faceted canister","dark seams/ribs","warm ivory/silver longitudinal cage rails and circular bands","rear end cap and silver rims"],
             "not_confirmed":["exact panel count","internal cargo structure"],
             "visual_acceptance_criteria":["Oversized rust-brown cylindrical cargo shell dominates rear/up-right silhouette and reads as panelized container rather than plain smooth tank","Pale ivory/silver cage rails and bands visibly wrap and frame the drum; rear end is closed","Warm brown remains distinct from dark gunmetal and cold background"]},
            {"node_id":"drone.terran.armored_chassis","name":"Mid-body armored chassis, red ring and understructure","roi_norm":roi(.44,.25,.86,.86),
             "visible_features":["thick brick-red outer collar at front ring","ivory angular armor shells with dark joints","blackened structural barrel and rails","red warning/accent stripes"],
             "not_confirmed":["hidden underside plates","exact hinge/load paths"],
             "visual_acceptance_criteria":["Warm ivory armor forms multiple large chamfered shells around a visibly darker chassis instead of a uniform cylinder","Muted brick-red ring/stripes clearly separate from ivory and bronze","Armor reads as layered mechanical assembly with panel breaks and trim"]},
            {"node_id":"drone.terran.front_hatch","name":"Circular front hatch, lock hub and radial clamps","roi_norm":roi(.405,.335,.705,.91),
             "visible_features":["dark bronze recessed circular door","concentric dark metal rings","central gunmetal lock machinery","chunky radial clamp arms around rim with ivory/red/dark parts"],
             "not_confirmed":["exact central openings","kinematic hinge behavior"],
             "visual_acceptance_criteria":["Front view is dominated by a deep layered circular hatch with bronze-bronze/dark ring separation and central lock detail","At least four heavy clamp arms bridge rim and door with strong radial silhouette","Hatch clearly sits inside red/ivory outer collar and faces the hero camera obliquely"]},
            {"node_id":"drone.terran.sensor_clusters","name":"Twin elevated triple-lens sensor pods","roi_norm":roi(.50,.235,.69,.45),
             "visible_features":["left/right white angular sensor housings above ring","three round golden lenses per housing","dark bezels/ribs and amber accents"],
             "not_confirmed":["rear cable terminations","exact sensor function"],
             "visual_acceptance_criteria":["Two distinct pale armored sensor housings are readable above the front ring","Each presents three clearly counted warm amber round lenses with dark bezels","Dark ribbed cable/vent details visually connect pods to chassis"]},
            {"node_id":"drone.terran.tool_pods","name":"Mining laser and engine flanking tool pods","roi_norm":roi(.38,.43,.87,.85),
             "visible_features":["white/grey armored tool pods around lower/side body","blue-violet rectangular/round laser aperture and amber bars","orange engine glow/vent on opposite flank","red stripes and warning marks"],
             "not_confirmed":["internal laser/engine mechanics","exact unseen port layout"],
             "visual_acceptance_criteria":["Peripheral tool pods visibly protrude from and connect to ring/chassis","Mining laser pod presents a cool blue-violet aperture with amber status bars; engine pod presents orange emissive accents","Pods do not collapse into featureless boxes: housings have dark underbody, bevels and red trim"]},
            {"node_id":"drone.terran.antenna_booms","name":"Four radiating sensor booms with amber tips","roi_norm":roi(.40,.10,.96,.88),
             "visible_features":["four thin diagonal dark rods around body","stepped collar mounts","small bright amber emissive tips"],
             "not_confirmed":["exact articulation and electronics"],
             "visual_acceptance_criteria":["Four slender booms radiate in a balanced diagonal pattern around the hero body and remain visible against backdrop","Each boom has a thickened root collar and a small warm emissive tip","Booms do not replace or obscure the main hatch/cargo silhouette"]},
        ],
        "visual_acceptance_global": [
            "Actual render must be reviewed through mvp.visual_review; objective metrics never auto-approve.",
            "Hero composition should clearly show front hatch lower-left and cargo drum receding upper-right, with warm ivory armor, rust cargo, dark gunmetal and red ring contrast.",
            "Sparse amber lenses/tips, violet mining laser, orange engine side must stand out without tinting neutral armor brown.",
            "This is a stylized procedural hard-surface MVP; logos, exact game mesh topology, production wear and unseen mechanics remain outside scope and must be listed as limitations.",
        ],
        "assumptions_and_unknowns": [
            "Rockfish/EVE sheet logos, labels and brand ornament are documentation, not copied geometry or decals.",
            "Back and orthographic insets are same-object evidence, not separate copies.",
            "All dimensions are relative design guesses; no game asset, CAD or measured scan was supplied.",
            "Only visibly labelled cargo container, sensors, mining laser, engine and hatch are interpreted as functional cues; unseen internals are not facts.",
        ],
    }


def analyze_reference(reference_path, project_id, description, profile=None):
    path = Path(reference_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError("reference image not found: " + str(path))
    data = path.read_bytes()
    sha = _sha256(data)
    size = _image_size(data, path.suffix)
    width, height = size
    if width <= 0 or height <= 0 or width > 100000 or height > 100000:
        raise ValueError("invalid image dimensions")
    text = (description or "").lower()
    name = path.name.lower()
    drone = profile == "terran_mining_drone_v1" or any(k in text for k in ("mining drone", "terran mining", "采矿无人机", "采矿无人机", "eve", "drone")) or "terran_mining_drone" in name
    engine = (not drone) and (profile == "engine_cutaway_v1" or any(k in text for k in ("engine", "turbine", "compressor", "发动机", "风扇", "压气机", "动力舱", "航发")) or "reference2" in name)
    created = datetime.now(timezone.utc).isoformat()
    common = {
        "schema_version": "ai3d.reference.bundle.v1",
        "bundle_id": "ref." + project_id,
        "project_id": project_id,
        "created_utc": created,
        "source": {"path": str(path), "filename": path.name, "sha256": sha, "bytes": len(data), "width": width, "height": height, "format": path.suffix.lower().lstrip(".")},
        "project_description": description,
        "analysis_method": "DSH multimodal agent observation + deterministic stdlib file/header probe",
        "automatic_cv_claim": False,
    }
    if drone:
        bundle = {**common, "profile": "terran_mining_drone_v1", "epistemic_policy": "Concept-art proportions are approximate; alternate back/orthographic views corroborate symmetry; hidden mechanics/logos are not modeled as fact.", **_drone_profile(width, height, description)}
    elif engine:
        bundle = {**common, "profile": "engine_cutaway_v1", "epistemic_policy": "Photo-derived proportions are approximate; hidden structure stays inferred/unknown; user/project brief is declared.", **_engine_profile(width, height, description)}
    else:
        full = [0.0, 0.0, 1.0, 1.0]
        bundle = {**common, "profile": "generic_unstructured_v0",
                  "epistemic_policy": "No domain observation profile was supplied; the image is registered but semantic decomposition requires DSH vision review.",
                  "subject_bounds": {"main_view_roi_norm": full, "note": "unspecified; whole image fallback"},
                  "observations": [_observation("OBS-GEN", "Reference file registered; image dimensions/hash are measured. Subject contents require DSH multimodal review before modeling.", "OBSERVED_FILE_METADATA", "HIGH")],
                  "visible_regions": [], "occluded_regions": [], "uncertain_regions": [{"id": "UNC-ALL", "label": "All semantic content", "reason": "no observation profile supplied"}],
                  "subject_proportions": {"note": "not analyzed"}, "material_regions": [], "key_visual_features": [], "part_rois": [],
                  "visual_acceptance_global": ["Requires DSH/user visual review; no automatic PASS"], "assumptions_and_unknowns": ["Generic fallback is not sufficient to start domain modeling"]}
    # Deterministic bundle checksum excluding its own envelope (envelope added by caller).
    return bundle


REFERENCE_BUNDLE_REQUIRED = (
    "source", "subject_bounds", "visible_regions", "occluded_regions", "uncertain_regions",
    "subject_proportions", "material_regions", "key_visual_features", "part_rois",
)
