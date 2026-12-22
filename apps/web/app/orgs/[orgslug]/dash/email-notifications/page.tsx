// Fork: organization settings for community and assignment emails.
import { Metadata } from 'next'
import { getOrgOr404 } from '@/lib/org.server'
import EmailNotificationSettings from '@components/EmailNotifications/EmailNotificationSettings'

type PageParams = Promise<{ orgslug: string }>

export async function generateMetadata({ params }: { params: PageParams }): Promise<Metadata> {
  const { orgslug } = await params
  const org = await getOrgOr404(orgslug)
  return {
    title: 'Email notifications | ' + (org?.name || 'Organization'),
    robots: { index: false, follow: false },
  }
}

export default function Page() {
  return <EmailNotificationSettings />
}
