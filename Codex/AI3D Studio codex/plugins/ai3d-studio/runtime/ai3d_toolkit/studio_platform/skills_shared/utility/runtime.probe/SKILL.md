# Runtime lifecycle diagnostic probe

This is **not a modeling Skill**. It exists only to verify AI3D Studio's job/worker protocol: isolated directories, fixed executable, logs, exit code, operation artifact, checkpoints, cancellation, timeout and failure classification.

Inputs are typed by the invoking contract. Allowed `inputs.params`: `mode` = `echo|sleep|fail`, `delay_sec` in [0,30], `marker` string ≤256 chars. No scripts, commands, paths or environment overrides are accepted. It never invokes Blender or creates geometry. Passing it says nothing about modeling quality.
