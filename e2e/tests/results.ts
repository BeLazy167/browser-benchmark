import { copyFileSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

export const out = process.env.BENCH_E2E_OUT!

// One worker runs the tests in order. Preserve earlier answers even if a test fails.
export function save(values: Record<string, string | null>) {
  const path = join(out, 'answers.json')
  const answers = JSON.parse(readFileSync(path, 'utf8'))
  writeFileSync(path, JSON.stringify({ ...answers, ...values }, null, 2))
}

export function screenshot(path: string) {
  const screenshot_file = join(out, 'shot.png')
  copyFileSync(path, screenshot_file)
  save({ screenshot_file })
}
