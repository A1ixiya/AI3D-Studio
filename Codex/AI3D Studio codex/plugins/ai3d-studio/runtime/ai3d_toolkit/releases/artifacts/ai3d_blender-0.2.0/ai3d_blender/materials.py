"""PBR material templates for the P2 power-module pilot. No external texture dependency."""
from __future__ import annotations
import bpy


def pbr_material(name, base_color, metallic, roughness, *, rough_variation=0.12, noise_scale=9.0, noise_detail=4.0,
                 bump_strength=0.16, bump_distance=0.015, emission=None, emission_strength=0.0, coat=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = float(metallic)
    bsdf.inputs["Roughness"].default_value = float(roughness)
    bsdf.inputs["Coat Weight"].default_value = float(coat)
    bsdf.inputs["Coat Roughness"].default_value = 0.12
    if rough_variation > 0 or bump_strength > 0:
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.name = "MicroVariation"
        noise.inputs["Scale"].default_value = noise_scale
        noise.inputs["Detail"].default_value = noise_detail
        noise.inputs["Roughness"].default_value = 0.62
        if rough_variation > 0:
            ramp = nt.nodes.new("ShaderNodeValToRGB")
            ramp.name = "RoughnessRange"
            lo = max(0.02, roughness - rough_variation / 2)
            hi = min(1.0, roughness + rough_variation / 2)
            ramp.color_ramp.elements[0].position = 0.28
            ramp.color_ramp.elements[1].position = 0.72
            ramp.color_ramp.elements[0].color = (lo, lo, lo, 1)
            ramp.color_ramp.elements[1].color = (hi, hi, hi, 1)
            nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
            nt.links.new(ramp.outputs["Color"], bsdf.inputs["Roughness"])
        if bump_strength > 0:
            bump = nt.nodes.new("ShaderNodeBump")
            bump.name = "MicroBump"
            bump.inputs["Strength"].default_value = bump_strength
            bump.inputs["Distance"].default_value = bump_distance
            nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    if emission is not None:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = float(emission_strength)
    return mat


def power_module_materials():
    return {
        "gunmetal": pbr_material("MAT_Gunmetal_Titanium", (0.085, 0.105, 0.135), 0.92, 0.29, rough_variation=0.14, noise_scale=11.0, bump_strength=0.22, bump_distance=0.018),
        "black_coat": pbr_material("MAT_Black_CeramicCoat", (0.018, 0.023, 0.032), 0.58, 0.36, rough_variation=0.18, noise_scale=13.0, bump_strength=0.24, bump_distance=0.022),
        "steel": pbr_material("MAT_Polished_Steel", (0.46, 0.50, 0.56), 0.98, 0.19, rough_variation=0.10, noise_scale=17.0, bump_strength=0.10, bump_distance=0.008),
        "dark": pbr_material("MAT_Cavity_Graphite", (0.012, 0.015, 0.021), 0.42, 0.50, rough_variation=0.15, noise_scale=15.0, bump_strength=0.18, bump_distance=0.02),
        "rubber": pbr_material("MAT_Epdm_Cable", (0.007, 0.009, 0.012), 0.05, 0.57, rough_variation=0.10, noise_scale=26.0, bump_strength=0.32, bump_distance=0.025),
        "copper": pbr_material("MAT_Titanium_Bronze", (0.24, 0.155, 0.095), 0.92, 0.26, rough_variation=0.12, noise_scale=12.0, bump_strength=0.16, bump_distance=0.012),
        "cyan": pbr_material("MAT_Emit_Cyan", (0.015, 0.11, 0.16), 0.05, 0.23, rough_variation=0.0, bump_strength=0.0, emission=(0.025, 0.72, 1.0), emission_strength=4.5),
        "amber": pbr_material("MAT_Emit_Amber", (0.22, 0.065, 0.012), 0.05, 0.25, rough_variation=0.0, bump_strength=0.0, emission=(1.0, 0.31, 0.035), emission_strength=4.0),
    }
