'use client'

import React from 'react'
import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BookOpen, ChatsCircle, Check, GearSix } from '@phosphor-icons/react'
import toast from 'react-hot-toast'
import { Panel, Skeleton, ToolbarSelect } from '@/design'
import { Switch } from '@components/ui/switch'
import { useOrg } from '@components/Contexts/OrgContext'
import { getUriWithOrg } from '@services/config/config'
import {
  getPreferences, savePreferences, toInput, LEVELS, REMINDER_DAYS,
  type Level, type Preferences, type ReminderDays,
} from '@services/notifications/emailNotifications'
import { reminderLabel, useLevelText, weekdayName } from './shared'

function Setting({ title, hint, children, stacked = false }: {
  title: string
  hint: string
  children: React.ReactNode
  stacked?: boolean
}) {
  return (
    <div className={`flex gap-3 px-5 py-3.5 ${stacked ? 'flex-col sm:flex-row sm:items-center' : 'items-center'}`}>
      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold text-neutral-900">{title}</p>
        <p className="mt-0.5 text-xs text-neutral-500">{hint}</p>
      </div>
      {children}
    </div>
  )
}

type Props = { orgId: number; userId: number; token: string; orgslug: string }

export default function EmailPreferences({ orgId, userId, token, orgslug }: Props) {
  const { t, i18n } = useTranslation()
  const org = useOrg()
  const levels = useLevelText()
  const client = useQueryClient()
  const key = ['email-notifications', orgId, userId]
  const query = useQuery({
    queryKey: key,
    queryFn: () => getPreferences(orgId, token),
    retry: false,
  })
  // The API replaces the entire preference record. Show the pending choice
  // immediately, but never send a second snapshot based on stale data.
  const save = useMutation({
    mutationFn: (next: Preferences) => savePreferences(orgId, toInput(next), token),
    onMutate: () => client.cancelQueries({ queryKey: key }),
    onSuccess: (fresh) => {
      client.setQueryData(key, fresh)
      toast.success(t('notifications.settings_saved'), { id: 'email-prefs' })
    },
    onError: () => toast.error(t('notifications.settings_error'), { id: 'email-prefs' }),
  })
  const prefs = save.isPending ? save.variables : query.data
  if (!prefs) {
    if (!query.isError) return <Skeleton className="h-72 w-full" />
    return (
      <Panel padded>
        <p role="alert" className="text-sm text-neutral-600">
          {t('email_notifications.load_failed', { defaultValue: 'Could not load email alerts.' })}
        </p>
        <button type="button" className="mt-2 text-sm font-semibold underline" onClick={() => query.refetch()}>
          {t('common.retry', { defaultValue: 'Try again' })}
        </button>
      </Panel>
    )
  }

  const update = (change: Partial<Preferences>) => save.mutate({ ...prefs, ...change })
  const off = prefs.level === 'off'
  const activity = t('email_notifications.activity', { defaultValue: 'Community activity' })
  const digest = t('email_notifications.digest', { defaultValue: 'Weekly community digest' })
  const updates = t('email_notifications.assignment_updates', { defaultValue: 'New assignments and due dates' })
  const reminders = t('email_notifications.assignment_reminders', { defaultValue: 'Due date reminders' })
  const timing = t('email_notifications.remind_me', { defaultValue: 'Remind me' })

  return (
    <div className="flex flex-col gap-4" data-testid="email-notifications-body">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-neutral-500">
        <p className="min-w-0 flex-1 [overflow-wrap:anywhere]">
          {t('email_notifications.scope', {
            defaultValue: 'These emails from {{org}} are separate from your inbox digest.',
            org: org?.name || orgslug,
          })}
        </p>
        {prefs.can_manage && (
          <Link href={getUriWithOrg(orgslug, '/dash/email-notifications')}
            className="inline-flex items-center gap-1.5 font-semibold text-neutral-700 hover:underline">
            <GearSix size={15} />
            {t('email_notifications.org_settings', { defaultValue: 'Organization settings' })}
          </Link>
        )}
      </div>
      {!prefs.available && (
        <p role="status" className="text-sm text-neutral-600">
          {t('email_notifications.unavailable', { defaultValue: 'This organization has paused email alerts. You can still save your preferences.' })}
        </p>
      )}
      <fieldset disabled={save.isPending} aria-busy={save.isPending} className="flex min-w-0 flex-col gap-4">
        <Panel as="section" divided>
          <h3 className="flex items-center gap-2 px-5 py-4 text-sm font-semibold text-neutral-900">
            <ChatsCircle size={17} className="text-neutral-500" />
            {t('email_notifications.communities', { defaultValue: 'Communities' })}
          </h3>
          <Setting title={activity} hint={levels[prefs.level].hint} stacked>
            <ToolbarSelect
              ariaLabel={activity}
              value={prefs.level}
              options={LEVELS.map((level) => ({
                value: level,
                label: level === prefs.default_level
                  ? t('email_notifications.default_option', { defaultValue: '{{level}} (default)', level: levels[level].label })
                  : levels[level].label,
              }))}
              onChange={(level) => update({ level: level as Level })}
            />
          </Setting>
          {prefs.digest_available && (
            <Setting title={digest} hint={t('email_notifications.digest_hint', {
              defaultValue: 'A roundup of active discussions every {{day}}.',
              day: weekdayName(prefs.digest_weekday, i18n.language),
            })}>
              <Switch aria-label={digest} disabled={off} checked={!off && prefs.weekly_digest}
                onCheckedChange={(weekly_digest) => update({ weekly_digest })} />
            </Setting>
          )}
          {!off && prefs.communities.length > 0 && (
            <div className="px-5 py-3.5">
              <p className="text-sm font-semibold text-neutral-900">
                {t('email_notifications.which_communities', { defaultValue: 'Communities to follow' })}
              </p>
              <p className="mt-0.5 text-xs text-neutral-500">
                {t('email_notifications.which_communities_hint', { defaultValue: 'Turn off a community to mute all its emails, including mentions.' })}
              </p>
              <div className="mt-2 max-h-48 divide-y divide-neutral-100 overflow-y-auto">
                {prefs.communities.map((community) => (
                  <label key={community.community_uuid} className="flex items-center justify-between gap-3 py-2 text-sm text-neutral-700">
                    <span className="min-w-0 [overflow-wrap:anywhere]">{community.name}</span>
                    <Switch aria-label={community.name} checked={!community.muted}
                      onCheckedChange={(on) => update({
                        communities: prefs.communities.map((c) => c === community ? { ...c, muted: !on } : c),
                      })} />
                  </label>
                ))}
              </div>
            </div>
          )}
          {!off && prefs.labels.length > 0 && (
            <div className="px-5 py-3.5">
              <p className="text-sm font-semibold text-neutral-900">
                {t('email_notifications.post_types', { defaultValue: 'Post types' })}
              </p>
              <p className="mt-0.5 text-xs text-neutral-500">
                {t('email_notifications.post_types_hint', { defaultValue: 'Filter new posts and the weekly digest. Mentions and replies are unaffected.' })}
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                {prefs.labels.map((label) => (
                  <button type="button" key={label.id} aria-pressed={!label.muted}
                    className="inline-flex min-h-8 items-center gap-1 rounded-lg px-2.5 text-xs font-semibold text-neutral-600 ring-1 ring-inset ring-neutral-200 hover:bg-neutral-50 aria-pressed:bg-neutral-900 aria-pressed:text-white aria-pressed:ring-transparent"
                    onClick={() => update({ labels: prefs.labels.map((l) => l === label ? { ...l, muted: !l.muted } : l) })}>
                    {!label.muted && <Check size={13} weight="bold" />}
                    {t(`email_notifications.label_${label.id}`, { defaultValue: label.name })}
                  </button>
                ))}
              </div>
            </div>
          )}
        </Panel>
        <Panel as="section" divided>
          <div className="px-5 py-4">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-neutral-900">
              <BookOpen size={17} className="text-neutral-500" />
              {t('email_notifications.assignments', { defaultValue: 'Assignments' })}
            </h3>
            {prefs.available && !prefs.assignments_available && (
              <p className="mt-1 text-xs text-neutral-500">
                {t('email_notifications.assignments_unavailable', { defaultValue: 'Assignment emails are turned off for this organization.' })}
              </p>
            )}
          </div>
          <Setting title={updates} hint={t('email_notifications.assignment_updates_hint', { defaultValue: 'When a course publishes an assignment or sets or changes its due date.' })}>
            <Switch aria-label={updates} checked={prefs.assignment_updates}
              onCheckedChange={(assignment_updates) => update({ assignment_updates })} />
          </Setting>
          <Setting title={reminders} hint={t('email_notifications.assignment_reminders_hint', { defaultValue: 'Only for assignments you haven’t submitted yet.' })}>
            <Switch aria-label={reminders} checked={prefs.assignment_reminders}
              onCheckedChange={(assignment_reminders) => update({ assignment_reminders })} />
          </Setting>
          {prefs.assignment_reminders && (
            <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-3.5">
              <p className="text-sm font-semibold text-neutral-900">{timing}</p>
              <ToolbarSelect ariaLabel={timing} value={String(prefs.assignment_reminder_days)}
                options={REMINDER_DAYS.map((days) => ({ value: String(days), label: reminderLabel(days, t) }))}
                onChange={(days) => update({ assignment_reminder_days: Number(days) as ReminderDays })} />
            </div>
          )}
        </Panel>
      </fieldset>
    </div>
  )
}
