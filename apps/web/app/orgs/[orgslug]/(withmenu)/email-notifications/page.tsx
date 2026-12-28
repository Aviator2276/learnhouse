import { redirect } from 'next/navigation'
import { getServerSession } from '@/lib/auth/server'
import { EMAIL_PREFERENCES_PATH } from '@services/notifications/emailNotifications'

// Previously sent messages link here. Keep the section through sign-in, too.
export default async function Page() {
  const session = await getServerSession()
  redirect(session ? EMAIL_PREFERENCES_PATH : `/login?next=${encodeURIComponent(EMAIL_PREFERENCES_PATH)}`)
}
