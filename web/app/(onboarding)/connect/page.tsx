import type { Metadata } from "next";

import { RepoPicker } from "./repo-picker";

export const metadata: Metadata = { title: "Connect repositories · Veylith" };

export default function ConnectPage() {
  return <RepoPicker />;
}
