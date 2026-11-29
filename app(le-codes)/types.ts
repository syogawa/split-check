import type { Item, Person } from "../content/demo";

export type BillState = {
  merchant: string;
  items: Item[];
  people: Person[];
  tip: number;
  discount: number;
  roundMode: "exact" | "rub";
  paidIds: string[];
  payee: string;
  sbp: string;
};

export type StoredBill = {
  id: string;
  title: string;
  date: string;
  total: number;
  status: "active" | "closed";
  people: number;
  paid: number;
  state: BillState;
};

export type Recognized = {
  merchant: string;
  items: { id?: string; name: string; qty: number; price: number }[];
};
