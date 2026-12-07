import type { components } from "./schema";

type Schemas = components["schemas"];

export type Counts = Schemas["Counts"];
export type Finding = Schemas["Finding"];
export type Repo = Schemas["Repo"];
export type Scan = Schemas["Scan"];
export type Summary = Schemas["Summary"];
export type TrendPoint = Schemas["TrendPoint"];

export type Severity = Finding["severity"];
export type ScannerName = Finding["scanner"];
export type FindingState = Finding["state"];

export type Branch = Schemas["Branch"];
export type Disconnected = Schemas["Disconnected"];
export type Me = Schemas["Me"];
export type ScanAllResult = Schemas["ScanAllResult"];

export type Confidence = Finding["confidence"];
export type TriageStatus = NonNullable<Finding["triage"]>["status"];
