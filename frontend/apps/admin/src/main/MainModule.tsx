import React, { useCallback, useEffect, useState } from 'react'
import { CoinBalances, GiveCoins, POOL_TARGET, RewardUnitManager } from './coins'
import { ChildrenPage } from './children'
import { CoinValues, TimeZoneLine } from './values'
import { GifKeptReview, GifPendingReview, GifStats, GiphyConnection, GiphyKeywords, GiphyKeywordsManager, fetchGifStats, fetchGiphyKeywords, resetGiphyKeywords, saveGiphyKeywords } from './gifs'
import { Countdown, NewMission, SuperHeroesPage, SuperStopOption, fetchCountdowns, fetchSuperStopOptions, isRunning } from './heroes'
import { Bonus, BonusList, COMMON_BUCKET_ID, Reward, RewardsManager, createReward, deleteRewardRequest, fetchBonuses, fetchRewards, moveRewardRequest, redeemRewardRequest, undoRedeemRewardRequest, updateReward } from './incentives'
import OfflineExportSection from './offline_export'
import { ListsSection } from './lists'
import { ScreenTimeManager, ToGrant, useScreenTimeRewards } from './screen_time'
import { ScreensPage } from './screens'
import { UsagePage } from './usage'
import { ConnectionsPage } from './connections'
import { SteamPlaytimeManager } from './steam'
import { systemControl } from './managed_by'
import { FamilySafetyManager } from './family_safety'
import { FamilyLinkScheduleManager } from './familylink'
import { StatsSection } from './stats'
import { TodayPage } from './today'
import { DebugSection, LanguageSection } from './system'
import type { Language } from '@kids-tada/i18n'
import { useT } from '../i18n'
import { ListComplianceBanner, ListIssue, TASKS_POLL_INTERVAL_MS, Task, TodaysTasks, fetchTasksForChild } from './tasks'
import { API, ChildSummary, SuperHeroImages, sendDelete } from '../shared'
import { ask } from '../dialog'
import { LockSection } from '../lock'
import { LeftoverCard, type Leftovers } from '../modules/leftovers'

// The main module (kids-tada-backend), as the sections it gives the Admin: « Aujourd'hui », the
// household under « Famille », and the settings that concern all of Kids Tada under « Système ».
// One hook, so they share its state and its polling.

// In the order a parent needs them; the tiles show all eight at once (ADR-0067).
// « Non merci » to the GIFs, on this phone or computer.
const GIPHY_LATER = 'admin.giphy.later'

export const FAMILY_SUBS = ['lists', 'tasks', 'screen', 'gifs', 'incentives', 'coins', 'stats', 'heroes'] as const
export type FamilySub = (typeof FAMILY_SUBS)[number]
// Their order on screen is in App.tsx.
export type MainSystemSub = 'children' | 'security' | 'language' | 'connections' | 'offline' | 'debug'

export const SUB_ICONS: Record<FamilySub | MainSystemSub, string> = {
  tasks: '✅', heroes: '🦸', screen: '📱', incentives: '🎁', coins: '🪙', lists: '📋', stats: '📊', gifs: '🎞️',
  connections: '🔌', children: '👧', security: '🔒', language: '🌐', offline: '🧳', debug: '🐞',
}

export function useMainModule({ children, leftovers, onChildrenChanged, onRewardUnitSaved, onLanguageSaved, onOpen }: {
  onChildrenChanged: () => void
  children: ChildSummary[]
  leftovers: Leftovers
  onRewardUnitSaved: (unit: string) => void
  onLanguageSaved: (language: Language) => void
  // Goes to another part of « Famille », from « Aujourd'hui ».
  onOpen: (sub: FamilySub) => void
}): {
  family: { id: FamilySub; node: React.ReactNode }[]
  system: { id: MainSystemSub; node: React.ReactNode }[]
  today: React.ReactNode
  // How many things wait for a parent, for « Aujourd'hui », and per sub-section for its tile.
  waiting: number
  badges: Partial<Record<string, number>>
} {
  const t = useT()
  const [tasks, setTasks] = useState<Task[]>([])
  const [coins, setCoins] = useState<Record<string, number>>({})
  const [coinsGainedToday, setCoinsGainedToday] = useState<Record<string, number>>({})
  const [coinsLostToday, setCoinsLostToday] = useState<Record<string, number>>({})
  const [listIssuesByChild, setListIssuesByChild] = useState<Record<string, ListIssue[]>>({})

  // Real task + coin data, one fetch per child — same endpoint the kiosk screen uses.
  const refreshTasksAndCoins = useCallback(() => {
    if (children.length === 0) return Promise.resolve()
    return Promise.all(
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
    perDownload: 15, perDownloadMax: 100, childrenWithKeywords: 1, giphy: 'ok',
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
    saveGiphyKeywords(childId, keywords).then(() => { refreshGiphyKeywords(); refreshGifStats() }).catch(() => {})
  }

  const handleResetGiphyKeywords = (childId: string) => {
    resetGiphyKeywords(childId).then(() => { refreshGiphyKeywords(); refreshGifStats() }).catch(() => {})
  }

  const handleCreateBonus = (childId: string, amount: number, timeBand: string, message: string) => {
    return fetch(`${API}/children/${childId}/bonuses`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ amount, time_band: timeBand, message: message || null }),
    }).then(res => {
      if (!res.ok) throw new Error(`bonus failed: ${res.status}`)
      refreshBonuses()
    })
  }

  const handleRevokeBonus = (bonusId: number) => {
    return fetch(`${API}/bonuses/${bonusId}/revoke`, { method: 'POST' })
      .then(() => { refreshBonuses(); refreshTasksAndCoins() })
      .catch(() => {})
  }

  const handleStartCountdown = (target: string, mission: NewMission) => {
    const isPool = target === POOL_TARGET
    return fetch(`${API}/countdowns`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        child_id: isPool ? null : target, pool: isPool, source: 'admin',
        mode: mission.mode, label: mission.label,
        duration_seconds: mission.minutes * 60, penalty_coins: mission.penaltyCoins,
        listen_tasks: mission.tasks.map(task => ({ child_id: task.childId, task_id: task.id, summary: task.title, list_label: task.sectionLabel ?? '' })),
        extra_tasks: mission.extras,
      }),
    }).then(res => {
      if (!res.ok) throw new Error(`countdown ${res.status}`)
      refreshCountdowns()
    })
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
  const superHeroOn = (c: ChildSummary) => superHeroOverrides[c.id] ?? c.superHeroEnabled
  // Two pages have this switch: Super-héros and Système → Enfants. Rejects when it wasn't saved.
  const handleToggleSuperHero = (childId: string, enabled: boolean) => {
    setSuperHeroOverrides(o => ({ ...o, [childId]: enabled }))
    return fetch(`${API}/children/${childId}/super-hero`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enabled }),
    }).then(r => { if (!r.ok) throw new Error(String(r.status)) })
      .catch(e => { setSuperHeroOverrides(o => ({ ...o, [childId]: !enabled })); throw e })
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

  const handleDeleteReward = async (id: number) => {
    if (!await ask(t('rewards.confirmDelete'), { yes: t('common.delete'), danger: true })) return
    deleteRewardRequest(id).then(refreshRewards).catch(() => {})
  }

  // The 🗑 already asked once more. Its coins stay spent (ADR-0067).
  const handleDeleteUsedReward = (id: number) => {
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
    return undoRedeemRewardRequest(id).then(() => { refreshRewards(); refreshTasksAndCoins() }).catch(() => {})
  }

  // Ticks a task for the child, as if they had tapped it on the kiosk (same coin), or takes a tick
  // back: the coin goes with a new negative ledger row, history is never deleted (ADR-0014).
  const handleToggleTask = async (task: Task) => {
    const res = await fetch(`${API}/children/${task.childId}/tasks/${task.id}/${task.completed ? 'uncomplete' : 'complete'}`, { method: 'POST' })
    // 409: the child, or the other parent, was faster. The list just needs reading again.
    if (!res.ok && res.status !== 409) throw new Error(`task ${res.status}`)
    await refreshTasksAndCoins()
  }

  // Debug-only resets (app/api/debug.py) — never used in normal day-to-day use.
  const handleResetTasks = async () => {
    if (!await ask(t('debug.confirmTasks'), { yes: t('debug.reset'), danger: true })) return
    fetch(`${API}/debug/reset-tasks`, { method: 'POST' }).then(refreshTasksAndCoins).catch(() => {})
  }

  const handleResetCoins = async () => {
    if (!await ask(t('debug.confirmCoins'), { yes: t('debug.reset'), danger: true })) return
    fetch(`${API}/debug/reset-coins`, { method: 'POST' }).then(refreshTasksAndCoins).catch(() => {})
  }

  const childrenWithCoins: ChildSummary[] = children.map(c => ({
    ...c, coins: coins[c.id] ?? 0,
    coinsGainedToday: coinsGainedToday[c.id] ?? 0, coinsLostToday: coinsLostToday[c.id] ?? 0,
  }))
  const loaded = Object.keys(coins).length > 0
  const screenTime = useScreenTimeRewards(TASKS_POLL_INTERVAL_MS)
  const banner = <ListComplianceBanner children={children} issuesByChild={listIssuesByChild} />

  const family: { id: FamilySub; node: React.ReactNode }[] = [
    {
      id: 'coins',
      node: (
        <>
          {/* Children overview — pooled children share one card (ADR-0013) */}
          <CoinBalances loaded={loaded} children={childrenWithCoins} />

          {/* Give or take coins: at once, or as a surprise to tap on the kiosk */}
          <GiveCoins children={childrenWithCoins} onAdjust={handleAdjustCoins} onSurprise={handleCreateBonus} />

          {/* The surprises offered, today's and before */}
          <BonusList
            children={childrenWithCoins}
            bonuses={bonuses}
            onRevoke={handleRevokeBonus}
            onDelete={id => sendDelete(`/bonuses/${id}`).catch(() => {}).finally(refreshBonuses)}
          />

          <CoinValues />

          {/* Reward-unit icon — coin/star/heart/poop or custom emoji, shown throughout the kiosk and Admin (ADR-0036) */}
          <RewardUnitManager onSaved={onRewardUnitSaved} />
        </>
      ),
    },
    {
      id: 'incentives',
      node: (
        <>
          {/* Rewards (recompensations) management — numbered per-child + common bucket lists */}
          <RewardsManager
            children={childrenWithCoins}
            rewardsByOwner={rewardsByOwner}
            onCreate={handleCreateReward}
            onUpdate={handleUpdateReward}
            onDelete={handleDeleteReward} onDeleteUsed={handleDeleteUsedReward}
            onMove={handleMoveReward}
            onRedeem={handleRedeemReward}
            onUndoRedeem={handleUndoRedeemReward}
          />
        </>
      ),
    },
    {
      id: 'screen',
      // Today and the rewards first (ADR-0046), then the limits: a page per system (ADR-0082)
      node: (
        <ScreensPage
          today={<ScreenTimeManager children={childrenWithCoins} tasks={tasks} rewards={screenTime} pollMs={TASKS_POLL_INTERVAL_MS} />}
          stats={<UsagePage children={childrenWithCoins} />}
          systems={[
            {
              id: 'familylink', name: 'Family Link', icon: '📱', on: screenTime.isOn('family_link'),
              node: <FamilyLinkScheduleManager children={childrenWithCoins} control={systemControl(screenTime, 'family_link', 'Family Link')} />,
            },
            {
              id: 'family-safety', name: 'Family Safety', icon: '💻', on: screenTime.isOn('family_safety'),
              node: <FamilySafetyManager children={childrenWithCoins} control={systemControl(screenTime, 'family_safety', 'Family Safety')} />,
            },
            {
              id: 'steam', name: 'Steam', icon: '🎮', on: screenTime.isOn('steam'),
              node: <SteamPlaytimeManager children={childrenWithCoins} control={systemControl(screenTime, 'steam', 'Steam')} />,
            },
          ]}
        />
      ),
    },
    {
      id: 'heroes',
      node: (
        <>
          {/* Super stop & Super j'écoute (superhero countdowns) */}
          <SuperHeroesPage
            children={childrenWithCoins.map(c => ({
              ...c,
              superHeroEnabled: superHeroOn(c),
              superHeroImages: { ...c.superHeroImages, ...superHeroImageOverrides[c.id] },
            }))}
            tasks={tasks}
            countdowns={countdowns}
            stopOptions={stopOptions}
            onStart={handleStartCountdown}
            onCancel={handleCancelCountdown}
            onEnforce={handleEnforceCountdown}
            onUpdate={handleUpdateCountdown}
            onDelete={id => sendDelete(`/countdowns/${id}`).catch(() => {}).finally(refreshCountdowns)}
            onAddOption={handleAddStopOption}
            onDeleteOption={handleDeleteStopOption}
            onToggleSuperHero={(id, on) => { handleToggleSuperHero(id, on).catch(() => {}) }}
            onSetSuperHeroImage={handleSetSuperHeroImage}
          />
        </>
      ),
    },
    {
      id: 'gifs',
      node: (
        <>
          {/* Giphy is optional: its steps come first until it is connected, then what to look for does */}
          {gifStats.giphy && gifStats.giphy !== 'ok' && gifStats.giphy !== 'paused' && <GiphyConnection state={gifStats.giphy} onChanged={refreshGifStats} />}
          <GiphyKeywordsManager
            children={childrenWithCoins}
            keywordsByChild={giphyKeywords}
            onSave={handleSaveGiphyKeywords}
            onReset={handleResetGiphyKeywords}
            stats={gifStats}
            onStatsChanged={refreshGifStats}
          />

          {/* Celebration GIFs — daily download + parent review (keep/discard) */}
          <GifPendingReview
            children={childrenWithCoins}
            connected={gifStats.giphy === 'ok'}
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
          {(gifStats.giphy === 'ok' || gifStats.giphy === 'paused') && <GiphyConnection state={gifStats.giphy} onChanged={refreshGifStats} />}
        </>
      ),
    },
    {
      id: 'tasks',
      node: (
        <>
          {/* Today's tasks — real data from GET /children/{id}/tasks, polled every 60s */}
          <TodaysTasks loaded={loaded} tasks={tasks} children={childrenWithCoins} onToggle={handleToggleTask} onRefresh={refreshTasksAndCoins} />
        </>
      ),
    },
    {
      id: 'lists',
      node: (
        <>
          {banner}
          {/* Where the task lists come from, and the built-in list editor (ADR-0063) */}
          <ListsSection children={children} />
        </>
      ),
    },
    {
      id: 'stats',
      // The incentives over time (ADR-0064): read-only figures, a period next to the one before.
      node: <StatsSection children={children} />,
    },
  ]

  const system: { id: MainSystemSub; node: React.ReactNode }[] = [
    // What the kiosk's ⚙️ shows, each leading to where it is set up
    { id: 'connections', node: <ConnectionsPage children={children} /> },
    { id: 'children', node: <ChildrenPage onChanged={onChildrenChanged} noHero={children.filter(c => !superHeroOn(c)).map(c => c.id)} onHero={handleToggleSuperHero} /> },
    {
      id: 'language',
      node: (
        <>
          {/* Household language for the kiosk and Admin (ADR-0051) */}
          <LanguageSection onSaved={onLanguageSaved} />
          <TimeZoneLine />
        </>
      ),
    },
    { id: 'security', node: <LockSection /> },
    // Offline kiosk export (ADR-0045) — a holiday-without-internet package
    { id: 'offline', node: <OfflineExportSection children={children} /> },
    { id: 'debug', node: <DebugSection onResetTasks={handleResetTasks} onResetCoins={handleResetCoins} /> },
  ]

  const [giphyLater, setGiphyLater] = useState(() => localStorage.getItem(GIPHY_LATER) === '1')
  const toGrant = screenTime.toGrant.length
  const running = countdowns.filter(isRunning).length
  // Celebration GIFs are optional: offered until somebody connects Giphy, or says no.
  const giphy = gifStats.giphy === 'refused' ? 'broken' : gifStats.giphy === 'not_set' && !giphyLater ? 'offer' : null
  const undecided = leftovers.list.filter(l => !l.kept)
  const waiting = toGrant + running + (gifStats.pendingCount > 0 ? 1 : 0) + (giphy ? 1 : 0) + undecided.length

  return {
    family,
    system,
    today: (
      <TodayPage
        children={childrenWithCoins} tasks={tasks} countdowns={countdowns} gifsPending={gifStats.pendingCount} giphy={giphy}
        onGiphyLater={() => { localStorage.setItem(GIPHY_LATER, '1'); setGiphyLater(true) }} waitingCount={waiting} loaded={loaded}
        toGrant={toGrant > 0 ? <ToGrant children={children} rewards={screenTime} /> : null}
        leftovers={undecided.length > 0 ? undecided.map(l => <LeftoverCard key={l.container} container={l.container} onDone={leftovers.refresh} />) : null}
        banner={banner} onOpen={onOpen}
      />
    ),
    waiting,
    badges: { screen: toGrant, heroes: running, gifs: gifStats.pendingCount },
  }
}
