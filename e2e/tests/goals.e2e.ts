import { test } from '@e2e-dev/web'
import { z } from 'zod'
import { save, screenshot } from './results'

const base = process.env.BENCH_E2E_BASE!

test('read', async ({ app, agent }) => {
  await app.open('/')
  save(await agent.extract(`Open ${base}/ and find the price of the Bracket in the catalog.`, {
    schema: z.object({ read_price: z.string() }),
  }))
})

test('navigate', async ({ app, agent }) => {
  await app.open('/')
  await agent.act(`Open ${base}/, follow the Docs link, then follow the Changelog link on that page. Find the latest release version. Reach the changelog by clicking the two links, not by typing its address.`)
  save(await agent.extract('Find the latest release version.', {
    schema: z.object({ navigate_release: z.string() }),
  }))
})

test('form', async ({ app, agent }) => {
  await app.open('/order')
  await agent.act(`Open ${base}/order. Place an order with full name "Ada Lovelace", email "ada@example.com", size Medium, gift wrap on, and Express shipping.`)
  save(await agent.extract('Find the order number in the confirmation.', {
    schema: z.object({ form_order: z.string().describe('The values here show the format only. {"form_order": "#12345"}') }),
  }))
})

test('wait', async ({ app, agent }) => {
  await app.open('/inventory')
  await agent.act(`Open ${base}/inventory and load more items once. Find the name of the last item in the list after the new items arrive.`)
  save(await agent.extract('Find the name of the last item in the list after the new items arrive.', {
    schema: z.object({ wait_last_item: z.string() }),
  }))
})

test('dialog', async ({ app, agent }) => {
  await app.open('/account')
  await agent.act(`Open ${base}/account and show the recovery code.`)
  save(await agent.extract('the recovery code', { schema: z.object({ dialog_code: z.string() }) }))
  await agent.act('Close the dialog, enter the code in the confirmation field, and confirm.')
  save(await agent.extract('Note whether the page says the code was accepted.', {
    schema: z.object({ dialog_result: z.enum(['accepted', 'not accepted']) }),
  }))
})

test('screenshot', async ({ app }) => {
  await app.open('/visual')
  screenshot(await app.screenshot('viewport'))
})

test('embed', async ({ app, agent }) => {
  await app.open('/embed')
  save(await agent.extract(`Open ${base}/embed and find the frame token and the shadow token.`, {
    schema: z.object({ embed_frame: z.string().nullable(), embed_shadow: z.string().nullable() }),
  }))
})
