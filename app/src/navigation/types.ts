import type { OrganizerSession } from "../store/roomStore";

export type RootStackParamList = {
  Home: undefined;
  Receipt: OrganizerSession;
  Items: OrganizerSession;
  Payment: OrganizerSession;
};
