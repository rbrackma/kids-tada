export type ChildId = string;

export interface Child {
  id: ChildId;
  name: string;
  /** Hex color for the child's column */
  color: string;
  coins: number;
}

export interface TaskOccurrence {
  /** Format: {google_event_id}_{YYYY-MM-DD} */
  id: string;
  childId: ChildId;
  title: string;
  scheduledAt: string;
  completed: boolean;
  completedAt?: string;
  coinValue: number;
}

export interface Reward {
  id: string;
  name: string;
  coinCost: number;
  emoji?: string;
}

export type RedemptionStatus = "pending" | "approved" | "denied";

export interface Redemption {
  id: string;
  childId: ChildId;
  rewardId: string;
  rewardName: string;
  coinCost: number;
  status: RedemptionStatus;
  requestedAt: string;
  resolvedAt?: string;
}

export interface CoinTransaction {
  id: string;
  childId: ChildId;
  amount: number;
  reason: string;
  createdAt: string;
}
