export interface Account {
  broker: string;
  account: string;
  asOf: string;
  value: string | null;
  valueEur: string | null;
  realized: string;
  appValue: string | null;
  initialCapital: { date: string; amount: string } | null;
  netPutIn: string;
  result: string | null;
  return: string | null;
  approximate: boolean;
  difference: string | null;
  matches: boolean | null;
  components: {
    realized: string;
    unrealized: string | null;
    dividendAccrual: string | null;
    interestAccrual: string | null;
    revaluation: string | null;
  };
  borrow: { fees: string; charged: string };
  problems: string[];
}

export interface CashItem {
  id: string | null;
  broker: string;
  account: string;
  kind: string;
  day: string;
  amount: string;
  currency: string;
  /** null when there is no exchange rate */
  usd: string | null;
  source: string;
  note: string;
  symbol: string;
  voided: boolean;
  counted: boolean;
}

export interface Question {
  manualId: string;
  reference: string;
  item: CashItem;
}

export interface AccountState {
  accounts: Account[];
  items: CashItem[];
  questions: Question[];
}

export type CashValues = Pick<
  CashItem,
  'broker' | 'account' | 'kind' | 'day' | 'amount' | 'currency' | 'note'
>;
