import { test } from '@e2e-dev/web'
import { writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { out } from './results'

test('sizes', async ({ app, screen }) => {
  await app.open('/big')
  const text = await screen.tree()
  writeFileSync(join(out, 'sizes.json'), JSON.stringify({
    bytes: { snapshot: Buffer.byteLength(text) },
    complete: { snapshot: ['Part 001', 'Part 150', 'Part 300'].every(row => text.includes(row)) },
  }))
})
