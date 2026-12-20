import React, { useCallback, useEffect, useState } from 'react'
import { ChildCard, CoinAdjustmentManager, POOL_TARGET, RewardUnitManager, TodaySummary } from './coins'
import { GifKeptReview, GifPendingReview, GifStats, GiphyKeywords, GiphyKeywordsManager, fetchGifStats, fetchGiphyKeywords, resetGiphyKeywords, saveGiphyKeywords } from './gifs'
import { Bonus, BonusManager, COMMON_BUCKET_ID, Countdown, CountdownManager, Reward, SuperStopOption, RewardsManager, createReward, deleteRewardRequest, fetchBonuses, fetchCountdowns, fetchRewards, fetchSuperStopOptions, moveRewardRequest, redeemRewardRequest, undoRedeemRewardRequest, updateReward } from './incentives'
import OfflineExportSection from './offline_export'
import { ListsSection } from './lists'
import { ScreenTimeManager } from './screen_time'
import { SteamPlaytimeManager } from './steam'
import { FamilyLinkScheduleManager } from './familylink'
import { DebugSection, LanguageSection, SettingsSection } from './system'
import type { Language } from '@kids-tada/i18n'
import { ListComplianceBanner, ListIssue, TASKS_POLL_INTERVAL_MS, Task, TodaysTasks, fetchTasksForChild } from './tasks'
import { API, ChildSummary, SuperHeroImages, useRewardUnitIcon } from '../shared'
import { TabBar } from '../ui'

// The main module (kids-tada-backend): coins, incentives, GIFs, tasks and system settings.

export const MAIN_SUBS = [
  { id: 'coins', label: 'Pièces', icon: '🪙', hint: 'Soldes, ajustements, icône' },
  { id: 'incentives', label: 'Incitations', icon: '🎯', hint: "Bonus, temps d'écran, récompenses, minuteurs" },
  { id: 'gifs', label: 'GIFs', icon: '🎞️', hint: 'Mots-clés et validation' },
  { id: 'tasks', label: 'Tâches', icon: '✅', hint: 'Tâches du jour, listes Google' },
  { id: 'lists', label: 'Listes', icon: '📋', hint: 'Les listes de tâches, Google ou Kids-TaDa' },
  { id: 'system', label: 'Système', icon: '⚙️', hint: 'Réglages, base de données, debug' },
] as const

export type MainSub = (typeof MAIN_SUBS)[number]['id']

export default function MainModule({ children, sub, onSubChange, onRewardUnitSaved, onLanguageSaved }: {
  children: ChildSummary[]
  sub: MainSub
  onSubChange: (sub: MainSub) => void
  onRewardUnitSaved: (unit: string) => void
  onLanguageSaved: (language: Language) => void
}) {
  const [tasks, setTasks] = useState<Task[]>([])
  const [coins, setCoins] = useState<Record<string, number>>({})
  const [coinsGainedToday, setCoinsGainedToday] = useState<Record<string, number>>({})
  const [coinsLostToday, setCoinsLostToday] = useState<Record<string, number>>({})
  const [listIssuesByChild, setListIssuesByChild] = useState<Record<string, ListIssue[]>>({})
  const [strictMode, setStrictMode] = useState(() => localStorage.getItem('strict_mode') === 'true')
  const rewardUnitIcon = useRewardUnitIcon()

  // Real task + coin data, one fetch per child — same endpoint the kiosk screen uses.
  const refreshTasksAndCoins = useCallback(() => {
    if (children.length === 0) return
    Promise.all(
      children.map(child =>
        fetchTasksForChild(child.id)
          .then(result => ({ childId: child.id, ...result }))
          .catch(() => ({
            childId: child.id, tasks: [] as Task[], coins: 0,
            coinsGainedToday: 0, coinsLostToday: 0, listIssues: [] as ListIssue[],
          }))
      )
    ).then(results => {
      setTasks(results.flatMap(r => r.tasks))
      setCoins(Object.fromEntries(results.map(r => [r.childId, r.coins])))
      setCoinsGainedToday(Object.fromEntries(results.map(r => [r.childId, r.coinsGainedToday])))
      setCoinsLostToday(Object.fromEntries(results.map(r => [r.childId, r.coinsLostToday])))
      setListIssuesByChild(Object.fromEntries(results.map(r => [r.childId, r.listIssues])))
    })
  }, [children])

  useEffect(() => {
    refreshTasksAndCoins()
    const id = setInterval(refreshTasksAndCoins, TASKS_POLL_INTERVAL_MS)
    return () => clearInterval(id)
  }, [refreshTasksAndCoins])

  const [bonuses, setBonuses] = useState<Bonus[]>([])
  const refreshBonuses = useCallback(() => {
    fetchBonuses().then(setBonuses).catch(() => {})
  }, [])

  useEffect(() => {
    refreshBonuses()
    const id = setInterval(refreshBonuses, TASKS_POLL_INTERVAL_MS)
    return () => clearInterval(id)
  }, [refreshBonuses])

  // Countdowns — polled faster than everything else on this page so a
  // penalty the backend applies automatically (timeout sweep) shows up here
  // promptly while a parent is watching one play out.
  const [countdowns, setCountdowns] = useState<Countdown[]>([])
  const refreshCountdowns = useCallback(() => {
    fetchCountdowns().then(setCountdowns).catch(() => {})
  }, [])

  useEffect(() => {
    refreshCountdowns()
    const id = setInterval(refreshCountdowns, 5_000)
    return () => clearInterval(id)
  }, [refreshCountdowns])

  const [stopOptions, setStopOptions] = useState<SuperStopOption[]>([])
  const refreshStopOptions = useCallback(() => {
    fetchSuperStopOptions().then(setStopOptions).catch(() => {})
  }, [])
  useEffect(() => { refreshStopOptions() }, [refreshStopOptions])

  // Rewards — one fetch per child, plus the shared common bucket once any
  // child is coin-pooled (same per-owner fan-out as refreshTasksAndCoins).
  const [rewardsByOwner, setRewardsByOwner] = useState<Record<string, Reward[]>>({})
  const refreshRewards = useCallback(() => {
    if (children.length === 0) return
    const ownerIds = [
      ...children.map(c => c.id),
      ...(children.some(c => c.coinPool) ? [COMMON_BUCKET_ID] : []),
    ]
    Promise.all(
      ownerIds.map(id => fetchRewards(id).then(r => [id, r] as const).catch(() => [id, []] as const))
    ).then(entries => setRewardsByOwner(Object.fromEntries(entries)))
  }, [children])

  useEffect(() => {
    refreshRewards()
    const id = setInterval(refreshRewards, TASKS_POLL_INTERVAL_MS)
    return () => clearInterval(id)
  }, [refreshRewards])

  // Cheap counts only (no image bytes) — feeds the badges on both GIF review
  // section headers even before either section's own click-to-load happens.
  const [gifStats, setGifStats] = useState<GifStats>({
    pendingCount: 0, approvedCount: 0, giphyMaxKeptOnDisk: 300, dailyDownloadHour: 3, timezone: 'Europe/Paris',
  })
  const refreshGifStats = useCallback(() => {
    fetchGifStats().then(setGifStats).catch(() => {})
  }, [])

  useEffect(() => {
    refreshGifStats()
    const id = setInterval(refreshGifStats, TASKS_POLL_INTERVAL_MS)
    return () => clearInterval(id)
  }, [refreshGifStats])

  // Giphy keywords — one fetch per child, same pattern as refreshTasksAndCoins.
  const [giphyKeywords, setGiphyKeywords] = useState<Record<string, GiphyKeywords>>({})
  const refreshGiphyKeywords = useCallback(() => {
    if (children.length === 0) return
    Promise.all(children.map(child => fetchGiphyKeywords(child.id).catch(() => null))).then(results => {
      setGiphyKeywords(Object.fromEntries(
        results.filter((r): r is GiphyKeywords => r !== null).map(r => [r.childId, r])
      ))
    })
  }, [children])

  useEffect(() => {
    refreshGiphyKeywords()
  }, [refreshGiphyKeywords])

  const handleSaveGiphyKeywords = (childId: string, text: string) => {
    const keywords = text.split(/\s+/).filter(Boolean)
    saveGiphyKeywords(childId, keywords).then(refreshGiphyKeywords).catch(() => {})
  }

  const handleResetGiphyKeywords = (childId: string) => {
    resetGiphyKeywords(childId).then(refreshGiphyKeywords).catch(() => {})
  }

  const handleCreateBonus = (childId: string, amount: number, timeBand: string, message: string) => {
    fetch(`${API}/children/${childId}/bonuses`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ amount, time_band: timeBand, message: message || null }),
    }).then(refreshBonuses).catch(() => {})
  }

  const handleRevokeBonus = (bonusId: number) => {
    return fetch(`${API}/bonuses/${bonusId}/revoke`, { method: 'POST' })
      .then(() => { refreshBonuses(); refreshTasksAndCoins() })
      .catch(() => {})
  }

  const handleStartCountdown = (target: string, label: string, minutes: number, penaltyCoins: number) => {
    const isPool = target === POOL_TARGET
    fetch(`${API}/countdowns`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        child_id: isPool ? null : target, pool: isPool,
        label, duration_seconds: minutes * 60, penalty_coins: penaltyCoins,
        mode: 'stop', source: 'admin',
      }),
    }).then(refreshCountdowns).catch(() => {})
  }

  const handleCancelCountdown = (countdownId: number) => {
    return fetch(`${API}/countdowns/${countdownId}/cancel`, { method: 'POST' }).then(refreshCountdowns).catch(() => {})
  }

  // Applies the penalty immediately, regardless of whether the child already
  // acknowledged — also moves coins, so the balance display needs refreshing too.
  const handleEnforceCountdown = (countdownId: number, cheat: boolean) => {
    return fetch(`${API}/countdowns/${countdownId}/enforce${cheat ? '?cheat=true' : ''}`, { method: 'POST' })
      .then(() => { refreshCountdowns(); refreshTasksAndCoins() })
      .catch(() => {})
  }

  const handleUpdateCountdown = (countdownId: number, changes: { minutes?: number; penaltyCoins?: number }) => {
    return fetch(`${API}/countdowns/${countdownId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        duration_seconds: changes.minutes !== undefined ? changes.minutes * 60 : undefined,
        penalty_coins: changes.penaltyCoins,
      }),
    }).then(refreshCountdowns).catch(() => {})
  }

  const handleAddStopOption = (childId: string, label: string) => {
    fetch(`${API}/super-stop-options`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ child_id: childId, label }),
    }).then(refreshStopOptions).catch(() => {})
  }

  // The kiosk's superhero picker per child — local overrides on top of
  // /config so a toggle shows at once (App only reads /config on load).
  const [superHeroOverrides, setSuperHeroOverrides] = useState<Record<string, boolean>>({})
  const handleToggleSuperHero = (childId: string, enabled: boolean) => {
    setSuperHeroOverrides(o => ({ ...o, [childId]: enabled }))
    fetch(`${API}/children/${childId}/super-hero`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enabled }),
    }).then(r => { if (!r.ok) throw new Error(String(r.status)) })
      .catch(() => setSuperHeroOverrides(o => ({ ...o, [childId]: !enabled })))
  }

  // Picture per child and superhero ('none' = text only) — same local-override
  // pattern as the picker toggle above.
  const [superHeroImageOverrides, setSuperHeroImageOverrides] = useState<Record<string, Partial<SuperHeroImages>>>({})
  const handleSetSuperHeroImage = (childId: string, mode: keyof SuperHeroImages, image: string, previous: string) => {
    const setTo = (value: string) =>
      setSuperHeroImageOverrides(o => ({ ...o, [childId]: { ...o[childId], [mode]: value } }))
    setTo(image)
    fetch(`${API}/children/${childId}/super-hero-image`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode, image }),
    }).then(r => { if (!r.ok) throw new Error(String(r.status)) })
      .catch(() => setTo(previous))
  }

  const handleDeleteStopOption = (optionId: number) => {
    fetch(`${API}/super-stop-options/${optionId}`, { method: 'DELETE' }).then(refreshStopOptions).catch(() => {})
  }

  const handleCreateReward = (ownerId: string, title: string, coinCost: number) => {
    createReward(ownerId, title, coinCost).then(refreshRewards).catch(() => {})
  }

  const handleAdjustCoins = (
    childId: string, amount: number, reason: string, when: 'today' | 'yesterday'
  ) => {
    return fetch(`${API}/children/${childId}/coins/adjust`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ amount, reason: reason || null, when }),
    }).then(res => {
      if (!res.ok) throw new Error(`adjust failed: ${res.status}`)
      refreshTasksAndCoins()
    })
  }

  const handleUpdateReward = (id: number, title: string, coinCost: number) => {
    updateReward(id, title, coinCost).then(refreshRewards).catch(() => {})
  }

  const handleDeleteReward = (id: number) => {
    if (!confirm('Supprimer cette récompense ?')) return
    deleteRewardRequest(id).then(refreshRewards).catch(() => {})
  }

  const handleMoveReward = (id: number, direction: 'up' | 'down') => {
    moveRewardRequest(id, direction).then(refreshRewards).catch(() => {})
  }

  // Redeeming/undoing also affects the balance shown elsewhere on the page.
  const handleRedeemReward = (id: number) => {
    redeemRewardRequest(id).then(() => { refreshRewards(); refreshTasksAndCoins() }).catch(() => {})
  }

  const handleUndoRedeemReward = (id: number) => {
    undoRedeemRewardRequest(id).then(() => { refreshRewards(); refreshTasksAndCoins() }).catch(() => {})
  }

  // Reverses a mistaken completion — reclaims the coin via a new negative ledger
  // row, never deletes history (ADR-0014).
  const handleUndo = (task: Task) => {
    fetch(`${API}/children/${task.childId}/tasks/${task.id}/uncomplete`, { method: 'POST' })
      .then(refreshTasksAndCoins)
      .catch(() => {})
  }

  const toggleStrictMode = (val: boolean) => {
    setStrictMode(val)
    localStorage.setItem('strict_mode', val ? 'true' : 'false')
  }

  // Debug-only resets (app/api/debug.py) — never used in normal day-to-day use.
  const handleResetTasks = () => {
    if (!confirm(
      'Réinitialiser TOUTES les tâches de TOUS les enfants ? (debug)\n\n' +
      'Elles redeviendront "non complétées". Les pièces déjà gagnées ne seront pas retirées.'
    )) return
    fetch(`${API}/debug/reset-tasks`, { method: 'POST' }).then(refreshTasksAndCoins).catch(() => {})
  }

  const handleResetCoins = () => {
    if (!confirm(
      'Réinitialiser le compteur de pièces de TOUS les enfants à zéro ? (debug)\n\n' +
      'Cette action est irréversible.'
    )) return
    fetch(`${API}/debug/reset-coins`, { method: 'POST' }).then(refreshTasksAndCoins).catch(() => {})
  }

  const childrenWithCoins: ChildSummary[] = children.map(c => ({
    ...c, coins: coins[c.id] ?? 0,
    coinsGainedToday: coinsGainedToday[c.id] ?? 0, coinsLostToday: coinsLostToday[c.id] ?? 0,
  }))
  const pooledChildren = childrenWithCoins.filter(c => c.coinPool)
  const individualChildren = childrenWithCoins.filter(c => !c.coinPool)
  const familyCoins = pooledChildren[0]?.coins ?? 0
  const familyCoinsGainedToday = pooledChildren[0]?.coinsGainedToday ?? 0
  const familyCoinsLostToday = pooledChildren[0]?.coinsLostToday ?? 0

  const sections: { id: MainSub; node: React.ReactNode }[] = [
    {
      id: 'coins',
      node: (
        <>
          {/* Children overview — pooled children share one card (ADR-0013) */}
          <section className="mb-8">
            <h2 className="text-lg font-semibold text-white mb-3">Solde des pièces</h2>
            <div className="grid grid-cols-2 gap-4">
              {pooledChildren.length > 0 && (
                <div
                  className="rounded-2xl p-5 shadow flex flex-col gap-2 col-span-2"
                  style={{ borderLeft: '6px solid #a855f7', background: '#fff' }}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xl font-bold">
                      👨‍👩‍👧‍👦 Cagnotte familiale
                      <span className="ml-2 text-xs font-normal text-gray-400">
                        ({pooledChildren.map(c => c.name).join(', ')})
                      </span>
                    </span>
                    <span className="text-2xl font-semibold">{rewardUnitIcon} {familyCoins}</span>
                  </div>
                  <span className="text-xs text-gray-400">
                    <TodaySummary gained={familyCoinsGainedToday} lost={familyCoinsLostToday} /> {rewardUnitIcon} aujourd'hui
                  </span>
                </div>
              )}
              {individualChildren.map(c => <ChildCard key={c.id} child={c} />)}
            </div>
          </section>

          {/* Direct coin add/remove — no claim step */}
          <CoinAdjustmentManager children={childrenWithCoins} onAdjust={handleAdjustCoins} />

          {/* Reward-unit icon — coin/star/heart/poop or custom emoji, shown throughout the kiosk and Admin (ADR-0036) */}
          <RewardUnitManager onSaved={onRewardUnitSaved} />
        </>
      ),
    },
    {
      id: 'incentives',
      node: (
        <>
          {/* Coin bonuses */}
          <BonusManager
            children={childrenWithCoins}
            bonuses={bonuses}
            onCreate={handleCreateBonus}
            onRevoke={handleRevokeBonus}
          />

          {/* Screen-time rewards earned by finishing a whole Google Tasks list (ADR-0046) */}
          <ScreenTimeManager children={childrenWithCoins} pollMs={TASKS_POLL_INTERVAL_MS} />

          {/* Steam playtime limits, managed here instead of in Steam (ADR-0048 follow-up) */}
          <SteamPlaytimeManager children={childrenWithCoins} />

          {/* Family Link daily limits per weekday, managed here (ADR-0046 follow-up) */}
          <FamilyLinkScheduleManager children={childrenWithCoins} />

          {/* Rewards (recompensations) management — numbered per-child + common bucket lists */}
          <RewardsManager
            children={childrenWithCoins}
            rewardsByOwner={rewardsByOwner}
            onCreate={handleCreateReward}
            onUpdate={handleUpdateReward}
            onDelete={handleDeleteReward}
            onMove={handleMoveReward}
            onRedeem={handleRedeemReward}
            onUndoRedeem={handleUndoRedeemReward}
          />

          {/* Super stop & Super j'écoute (superhero countdowns) */}
          <CountdownManager
            children={childrenWithCoins.map(c => ({
              ...c,
              superHeroEnabled: superHeroOverrides[c.id] ?? c.superHeroEnabled,
              superHeroImages: { ...c.superHeroImages, ...superHeroImageOverrides[c.id] },
            }))}
            countdowns={countdowns}
            stopOptions={stopOptions}
            onStart={handleStartCountdown}
            onCancel={handleCancelCountdown}
            onEnforce={handleEnforceCountdown}
            onUpdate={handleUpdateCountdown}
            onAddOption={handleAddStopOption}
            onDeleteOption={handleDeleteStopOption}
            onToggleSuperHero={handleToggleSuperHero}
            onSetSuperHeroImage={handleSetSuperHeroImage}
          />
        </>
      ),
    },
    {
      id: 'gifs',
      node: (
        <>
          {/* Giphy keywords — per-child, admin-editable, DB-backed so it survives a restart */}
          <GiphyKeywordsManager
            children={childrenWithCoins}
            keywordsByChild={giphyKeywords}
            onSave={handleSaveGiphyKeywords}
            onReset={handleResetGiphyKeywords}
          />

          {/* Celebration GIFs — daily download + parent review (keep/discard) */}
          <GifPendingReview
            children={childrenWithCoins}
            pendingCount={gifStats.pendingCount}
            dailyDownloadHour={gifStats.dailyDownloadHour}
            timezone={gifStats.timezone}
            onDecided={refreshGifStats}
          />
          <GifKeptReview
            children={childrenWithCoins}
            approvedCount={gifStats.approvedCount}
            giphyMaxKeptOnDisk={gifStats.giphyMaxKeptOnDisk}
            onDecided={refreshGifStats}
          />
        </>
      ),
    },
    {
      id: 'tasks',
      node: (
        <>
          {/* Today's tasks — real data from GET /children/{id}/tasks, polled every 60s */}
          <TodaysTasks tasks={tasks} children={childrenWithCoins} onUndo={handleUndo} />
        </>
      ),
    },
    {
      id: 'lists',
      node: (
        <>
          {/* Where the task lists come from, and the built-in list editor (ADR-0063) */}
          <ListsSection children={children} />
        </>
      ),
    },
    {
      id: 'system',
      node: (
        <>
          {/* Settings */}
          <SettingsSection strictMode={strictMode} onToggle={toggleStrictMode} />

          {/* Household language for the kiosk and Admin (ADR-0051) */}
          <LanguageSection onSaved={onLanguageSaved} />

          {/* Offline kiosk export (ADR-0045) — a holiday-without-internet package */}
          <OfflineExportSection children={children} />

          {/* Debug */}
          <DebugSection onResetTasks={handleResetTasks} onResetCoins={handleResetCoins} />
        </>
      ),
    },
  ]

  const tabs = MAIN_SUBS.map(s => ({
    ...s,
    badge: s.id === 'gifs' ? gifStats.pendingCount : undefined,
  }))

  return (
    <div>
      <div className="mb-4 rounded-2xl bg-white/10 px-4 py-3 text-sm text-white/90">
        <span className="font-bold text-white">Module principal</span>{' '}
        <code className="font-mono text-xs bg-black/25 px-1.5 py-0.5 rounded">kids-tada-backend</code>
        <span className="text-white/80">
          {' '}— le cœur de Kids Tada, toujours actif : il gère les pièces, les incitations (bonus, temps d'écran,
          récompenses, minuteurs), les GIFs de célébration et les tâches du jour.
        </span>
      </div>

      {/* A warning about the Google Tasks lists concerns the whole module, so it sits above the sub-tabs */}
      <ListComplianceBanner children={children} issuesByChild={listIssuesByChild} />

      <div className="mb-5">
        <TabBar tabs={tabs} active={sub} onChange={onSubChange} size="sub" label="Sections du module principal" />
      </div>

      {/* Every section stays mounted (only hidden) so a half-typed form and the polling survive a tab change */}
      {sections.map(s => (
        <div key={s.id} className={s.id === sub ? '' : 'hidden'}>{s.node}</div>
      ))}
    </div>
  )
}
