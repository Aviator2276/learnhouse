// Usage: node email-preferences.cjs <LH_IP> <signed-in member storage state>
// Stub the email API so this never changes the member's delivery settings.
const { chromium } = require('playwright')
const assert = require('node:assert/strict')
const [ip, storageState] = process.argv.slice(2)

async function check(page) {
  let prefs = {
    available: true, level: 'highlights', default_level: 'highlights', uses_default: true,
    digest_available: true, weekly_digest: false, digest_weekday: 0,
    communities: [{ community_uuid: 'community_a', name: 'Showcase', muted: false }],
    labels: [{ id: 'idea', name: 'Ideas', muted: false }],
    assignments_available: true, assignment_updates: true, assignment_reminders: false,
    assignment_reminder_days: 3, can_manage: false,
  }
  let fail = true
  const writes = []
  await page.route('**/email-notifications/org/*/preferences', async route => {
    if (fail) {
      fail = false
      return route.fulfill({ status: 500, json: {} })
    }
    if (route.request().method() === 'PUT') {
      const body = route.request().postDataJSON()
      writes.push(body)
      prefs = {
        ...prefs, ...body, uses_default: false,
        communities: prefs.communities.map(c => ({ ...c, muted: body.muted_community_uuids.includes(c.community_uuid) })),
        labels: prefs.labels.map(l => ({ ...l, muted: body.muted_labels.includes(l.id) })),
      }
    }
    await route.fulfill({ json: prefs })
  })
  await page.goto('http://learn.localhost/account/notifications')
  await page.getByRole('tab', { name: 'Email alerts' }).click()
  await page.getByRole('button', { name: /retry|try again/i }).click()
  const panel = page.getByTestId('email-notifications-body')
  await panel.waitFor()
  assert.equal(await panel.getByRole('link').count(), 0)
  assert.ok(await panel.evaluate(el => el.scrollWidth <= el.clientWidth))
  const toggle = name => panel.getByRole('switch', { name }).click()
  await toggle('Weekly community digest')
  await toggle('Showcase')
  await panel.getByRole('button', { name: 'Ideas' }).click()
  await toggle('Due date reminders')
  await panel.getByLabel('Remind me').selectOption('7')
  await panel.getByLabel('Community activity').selectOption('off')
  await panel.locator('fieldset[aria-busy=false]').waitFor()
  assert.equal(writes.length, 6)
  assert.deepEqual(writes.at(-1), {
    level: 'off', weekly_digest: true, muted_community_uuids: ['community_a'],
    muted_labels: ['idea'], assignment_updates: true, assignment_reminders: true,
    assignment_reminder_days: 7,
  })
  fail = true
  await toggle('New assignments and due dates')
  await panel.locator('fieldset[aria-busy=false]').waitFor()
  assert.ok(await panel.getByRole('switch', { name: 'New assignments and due dates' }).isChecked())
  await page.reload()
  await panel.waitFor()
  assert.equal(await panel.getByLabel('Remind me').inputValue(), '7')
}

async function main() {
  const browser = await chromium.launch({ args: ['--no-proxy-server', `--host-resolver-rules=MAP learn.localhost ${ip}`] })
  try {
    for (const width of [1280, 375]) {
      const page = await browser.newPage({ storageState, viewport: { width, height: 860 } })
      await check(page)
      await page.close()
    }
  } finally {
    await browser.close()
  }
}

if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1 })
module.exports = check
