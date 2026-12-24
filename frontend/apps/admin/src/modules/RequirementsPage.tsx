import type { ReactNode } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { Section } from '../ui'
import { formatBytes } from '../shared'
import { useT } from '../i18n'
import { memorySize, type Point } from './chart'
import { useHistory } from './history'
import { NAS_AVAILABLE } from './ModulesPanel'

// Système → 📏 Prérequis: what Kids-TaDa needs, next to what this NAS has. The same figures are in the
// README (« System requirements »), which also says how they were measured: change both.

type Memory = { total_mib: number | null; containers: { container: string; points: Point[] }[] }
type Disk = { lines: { container: string; item: string; points: [at: number, bytes: number][] }[] }

const last = <P,>(points: P[]): P | undefined => points[points.length - 1]

function Need({ icon, title, value, children }: { icon: string; title: string; value?: string; children: ReactNode }) {
  return (
    <li className="py-3 flex gap-3">
      <span aria-hidden="true" className="text-xl">{icon}</span>
      <div className="flex-1 min-w-0">
        <h3 className="text-base font-bold">{title}</h3>
        {value && <p className="font-semibold">{value}</p>}
        <div className="text-sm text-gray-700">{children}</div>
      </div>
    </li>
  )
}

function Here({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} className="mt-2 flex items-center gap-2 min-h-[2.75rem] rounded-lg bg-gray-100 px-3 py-1.5 font-semibold text-gray-900">
      <span className="flex-1 min-w-0">{children}</span>
      <span aria-hidden="true" className="text-lg text-gray-500">›</span>
    </a>
  )
}

export default function RequirementsPage() {
  const t = useT()
  const locale = useLocale()
  const memory = useHistory<Memory>('/memory/history', 1)
  const disk = useHistory<Disk>('/disk/history', 30)

  const available = last(memory.data?.containers.find(c => c.container === NAS_AVAILABLE)?.points ?? [])?.[2]
  const used = (memory.data?.containers ?? []).filter(c => c.container !== NAS_AVAILABLE).reduce((sum, c) => sum + (last(c.points)?.[2] ?? 0), 0)
  const lines = disk.data?.lines ?? []
  const free = last(lines.find(l => l.container === 'nas' && l.item === 'free')?.points ?? [])?.[1]
  const taken = lines.filter(l => l.container !== 'nas').reduce((sum, l) => sum + (last(l.points)?.[1] ?? 0), 0)
  const mib = (value: number) => memorySize(value, t, locale)
  const bytes = (value: number) => formatBytes(value, t, locale)

  return (
    <div ref={memory.box}>
      <div ref={disk.box}>
        <Section icon="🖥️" title={t('requirements.server')}>
          <ul className="card divide-y divide-gray-200 !py-0">
            <Need icon="🗄️" title={t('requirements.machine')} value={t('requirements.machineValue')}>{t('requirements.machineText')}</Need>
            <Need icon="🧠" title={t('requirements.memory')} value={t('requirements.memoryValue')}>
              {t('requirements.memoryText')}
              {available !== undefined && <Here href="#system/memory">{t('requirements.memoryHere', { free: mib(available), used: mib(used) })}</Here>}
            </Need>
            <Need icon="💾" title={t('requirements.disk')} value={t('requirements.diskValue')}>
              {t('requirements.diskText')}
              {free !== undefined && <Here href="#system/data">{t('requirements.diskHere', { free: bytes(free), used: bytes(taken) })}</Here>}
            </Need>
            <Need icon="🌐" title={t('requirements.network')}>{t('requirements.networkText')}</Need>
          </ul>
        </Section>
        <Section icon="📺" title={t('requirements.screens')}>
          <ul className="card divide-y divide-gray-200 !py-0">
            <Need icon="🖼️" title={t('requirements.kiosk')} value={t('requirements.kioskValue')}>{t('requirements.kioskText')}</Need>
            <Need icon="📱" title={t('requirements.admin')}>{t('requirements.adminText')}</Need>
          </ul>
        </Section>
      </div>
    </div>
  )
}
