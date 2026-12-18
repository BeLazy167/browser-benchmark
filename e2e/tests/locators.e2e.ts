import { test } from '@e2e-dev/web'
import { expect, type Screen } from 'e2e'
import { appendFileSync } from 'node:fs'
import { join } from 'node:path'
import { out, save, screenshot } from './results'

// Keep the same observations as adapters/common.py. Only the tree supplies answers.
async function snapshot(screen: Screen) {
  const tree = await screen.tree()
  appendFileSync(join(out, 'trees.jsonl'), JSON.stringify(tree) + '\n')
  return tree
}

test('read', async ({ app, screen }) => {
  await app.open('/')
  await expect(screen.getByRole('cell', 'Bracket')).toBeVisible()
  const text = await snapshot(screen)
  save({ read_price: text.match(/Bracket[\s\S]{0,400}?(\$\d+\.\d\d)/)?.[1] ?? null })
})

test('navigate', async ({ app, screen }) => {
  await app.open('/')
  await snapshot(screen)
  await screen.getByRole('link', 'Docs').tap()
  await expect(screen.getByText('Guides for the parts catalog.')).toBeVisible()
  await screen.getByRole('link', 'Changelog').tap()
  await expect(screen.getByText(/Latest release/)).toBeVisible()
  const text = await snapshot(screen)
  save({ navigate_release: text.match(/Latest release[\s\S]{0,400}?(v\d+\.\d+\.\d+)/)?.[1] ?? null })
})

test('form', async ({ app, screen }) => {
  await app.open('/order')
  await snapshot(screen)
  await screen.getByRole('textbox', 'Full name').fill('Ada Lovelace')
  await screen.getByRole('textbox', 'Email').fill('ada@example.com')
  await screen.getByLabel('Size').selectOption('Medium')
  await screen.getByRole('checkbox', 'Gift wrap').check()
  await screen.getByRole('radio', 'Express').check()
  await screen.getByRole('button', 'Place order').tap()
  await expect(screen.getByRole('status')).toContainText('confirmed')
  const text = await snapshot(screen)
  save({ form_order: text.match(/Order (#\d+) confirmed/)?.[1] ?? null })
})

test('wait', async ({ app, screen }) => {
  await app.open('/inventory')
  await snapshot(screen)
  await screen.getByRole('button', 'Load more').tap()
  await expect(screen.getByRole('status')).toHaveText('Loaded 5 more')
  const text = await snapshot(screen)
  save({ wait_last_item: text.match(/Item [A-Z]{6}/g)?.at(-1) ?? null })
})

test('dialog', async ({ app, screen }) => {
  await app.open('/account')
  await snapshot(screen)
  await screen.getByRole('button', 'Show recovery code').tap()
  await expect(screen.getByRole('dialog')).toContainText('Your recovery code is')
  const text = await snapshot(screen)
  const code = text.match(/recovery code is[\s\S]{0,400}?\b([A-Z]{6})\b/)?.[1] ?? null
  save({ dialog_code: code })
  await screen.getByRole('button', 'Close').tap()
  await screen.getByRole('textbox', 'Confirmation code').fill(code ?? '')
  await screen.getByRole('button', 'Confirm').tap()
  await expect(screen.getByRole('status')).toContainText('Code ')
  save({ dialog_result: (await snapshot(screen)).includes('Code accepted') ? 'accepted' : 'not accepted' })
})

test('screenshot', async ({ app }) => {
  await app.open('/visual')
  screenshot(await app.screenshot('viewport'))
})

test('embed', async ({ app, screen }) => {
  await app.open('/embed')
  const text = await snapshot(screen)
  save({
    embed_frame: text.match(/Frame token[\s\S]{0,400}?\b([A-Z]{8})\b/)?.[1] ?? null,
    embed_shadow: text.match(/Shadow token[\s\S]{0,400}?\b([A-Z]{8})\b/)?.[1] ?? null,
  })
})
