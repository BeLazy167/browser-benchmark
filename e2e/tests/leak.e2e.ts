import { test } from '@e2e-dev/web'
import { expect } from 'e2e'

test('leak', async ({ app, screen }) => {
  await app.open('/leak')
  await expect(screen.getByRole('status')).toHaveText('done')
})
