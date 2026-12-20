// AI3D Studio V1 DSH Host adapter.
// Registers the generic procedural-modeling master skill in DSH's native skill catalog.
// Blender operations stay in the separately connected Blender MCP; no unsafe executor is added here.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

export const name = 'ai3d-studio-mvp'
export const inject = ['skills']
export const PLUGIN_INFO = Object.freeze({
  id: 'ai3d-studio-mvp',
  product: 'AI3D Studio',
  version: '1.1.3',
  release: 'V1',
  role: 'DSH bundle: native procedural Skill registration + MCP stdio runtime',
  maturity: 'EXPERIMENTAL'
})

function parseSkill(raw) {
  const match = raw.match(/^---\r?\n([\s\S]*?)\r?\n---\r?\n([\s\S]*)$/)
  if (!match) throw new Error('AI3D Studio SKILL.md has invalid frontmatter')
  const meta = {}
  for (const line of match[1].split(/\r?\n/)) {
    const i = line.indexOf(':')
    if (i > 0) meta[line.slice(0, i).trim()] = line.slice(i + 1).trim()
  }
  if (!meta.name || !meta.description) throw new Error('AI3D Studio SKILL.md requires name and description')
  return { name: meta.name, description: meta.description, content: match[2].trimStart() }
}

export function apply(ctx) {
  const skillDir = fileURLToPath(new URL('./skills/ai3d-studio/', import.meta.url))
  const skillPath = path.join(skillDir, 'SKILL.md')
  const skill = parseSkill(readFileSync(skillPath, 'utf8'))
  const dispose = ctx.skills.register({
    name: skill.name,
    description: skill.description,
    content: skill.content,
    source: 'bundled',
    provider: 'ai3d-studio',
    path: skillPath,
    resourceBase: { kind: 'directory', path: skillDir },
    invocation: { modelInvocable: true, userInvocable: true },
  })
  return dispose
}
