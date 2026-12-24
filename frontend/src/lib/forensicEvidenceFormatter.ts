import type { SourceCitationItem } from "../types/intelligence";

export interface FormattedField {
  label: string;
  value: string;
}

export interface StructuredEvidenceCard {
  heading: string;
  recordType: string;
  sourceLabel: string;
  filename: string;
  recordNumber: string;
  fields: FormattedField[];
  citation: SourceCitationItem;
}

export interface CopilotReportSections {
  summaryLines: string[];
  findingLines: string[];
  limitationLines: string[];
  hasStructuredSections: boolean;
}

const MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

const MISSING_VAL = "Not available in source data";

function cleanOrMissing(raw: string | null | undefined): string {
  const val = (raw ?? "").trim();
  if (!val || val === "?" || val === "—" || val === "-" || val.toLowerCase() === "unknown") {
    return MISSING_VAL;
  }
  return val;
}

export function formatUtcDateAndTime(rawTs: string | null | undefined): {
  date: string;
  time: string;
} {
  const raw = (rawTs ?? "").trim();
  if (!raw || raw.toLowerCase().includes("unknown")) {
    return { date: MISSING_VAL, time: MISSING_VAL };
  }
  const m = /^(\d{4})-(\d{2})-(\d{2})\s+(\d{2}):(\d{2})(?::(\d{2}))?\s*(UTC)?$/i.exec(raw);
  if (!m) {
    return { date: raw, time: raw };
  }
  const year = m[1];
  const monthIdx = Number(m[2]) - 1;
  const day = m[3];
  const hour24 = Number(m[4]);
  const minute = m[5];
  const tz = m[7] ? ` (${m[7].toUpperCase()})` : " (UTC)";

  const monthName = MONTHS[monthIdx] ?? m[2];
  const dateStr = `${day} ${monthName} ${year}`;
  const period = hour24 >= 12 ? "PM" : "AM";
  const hour12 = hour24 % 12 === 0 ? 12 : hour24 % 12;
  const timeStr = `${hour12}:${minute} ${period}${tz}`;
  return { date: dateStr, time: timeStr };
}

export function formatDuration(secondsRaw: string | number | null | undefined): string {
  if (secondsRaw === null || secondsRaw === undefined) return MISSING_VAL;
  const n = typeof secondsRaw === "number" ? secondsRaw : Number(String(secondsRaw).trim());
  if (!Number.isFinite(n) || n < 0) return MISSING_VAL;
  const total = Math.round(n);
  const mins = Math.floor(total / 60);
  const secs = total % 60;
  const parts: string[] = [];
  if (mins > 0) parts.push(`${mins} ${mins === 1 ? "minute" : "minutes"}`);
  if (secs > 0 || mins === 0) parts.push(`${secs} ${secs === 1 ? "second" : "seconds"}`);
  return parts.join(" ");
}

export function formatEvidenceCategoryLabel(recordType: string | null | undefined): string {
  switch ((recordType ?? "").toLowerCase()) {
    case "cdr":
      return "Call Detail Records (CDR)";
    case "ipdr":
      return "Internet Protocol Detail Records (IPDR)";
    case "caf":
      return "Customer Application Form (CAF)";
    case "bank":
      return "Bank / UPI Transaction Records";
    case "document":
      return "Document / Extracted Text";
    default:
      return "Case Evidence Record";
  }
}

export function extractRecordNumber(rawReference: string | null | undefined): string {
  const ref = (rawReference ?? "").trim();
  if (!ref) return MISSING_VAL;
  const rowMatch = /:row:(\d+)/i.exec(ref);
  if (rowMatch) return rowMatch[1];
  const pageMatch = /:page:(\d+)/i.exec(ref);
  if (pageMatch) return `Page ${pageMatch[1]}`;
  return ref;
}

function formatCallType(rawType: string | null | undefined): string {
  const clean = cleanOrMissing(rawType);
  if (clean === MISSING_VAL) return clean;
  const upper = clean.toUpperCase();
  if (upper === "INCOMING") return "Incoming (as recorded in source)";
  if (upper === "OUTGOING") return "Outgoing (as recorded in source)";
  return `${clean.charAt(0).toUpperCase()}${clean.slice(1).toLowerCase()} (as recorded in source)`;
}

export function parseStructuredEvidenceRecord(
  citation: SourceCitationItem,
  indexWithinType: number,
): StructuredEvidenceCard {
  const rtype = (citation.record_type || "record").toLowerCase();
  const excerpt = (citation.excerpt || "").trim();
  const sourceLabel = formatEvidenceCategoryLabel(rtype);
  const filename = citation.filename || citation.raw_reference?.split(":")[0] || MISSING_VAL;
  const recordNumber = extractRecordNumber(citation.raw_reference);

  if (rtype === "cdr") {
    const m =
      /^(.+?)\s*->\s*(.+?)\s+at\s+(.+?)\s+\(([^,]+),\s*([^)]+)\)(?:\s*@\s*(.+))?$/i.exec(
        excerpt,
      );
    if (m) {
      const dt = formatUtcDateAndTime(m[3]);
      const durNum = m[4].replace(/s$/i, "").trim();
      return {
        heading: `CALL RECORD ${indexWithinType}`,
        recordType: rtype,
        sourceLabel,
        filename,
        recordNumber,
        citation,
        fields: [
          { label: "Calling Number", value: cleanOrMissing(m[1]) },
          { label: "Receiving Number", value: cleanOrMissing(m[2]) },
          { label: "Date", value: dt.date },
          { label: "Time", value: dt.time },
          { label: "Duration", value: formatDuration(durNum) },
          { label: "Call Type", value: formatCallType(m[5]) },
          { label: "Cell Tower ID", value: cleanOrMissing(m[6]) },
        ],
      };
    }
  }

  if (rtype === "ipdr") {
    const m =
      /^Src\s+(.+?)\s*->\s*Dst\s+(.+?)\s*\|\s*Public IP\s+(.+?)\s*\|\s*(.+?)\s*\|\s*(\d+)\s*B/i.exec(
        excerpt,
      );
    if (m) {
      const dt = formatUtcDateAndTime(m[4]);
      const cleanIp = (raw: string) => {
        const stripped = raw.replace(/:\?$/, "").replace(/:$/, "").trim();
        return cleanOrMissing(stripped);
      };
      return {
        heading: `IP SESSION ${indexWithinType}`,
        recordType: rtype,
        sourceLabel,
        filename,
        recordNumber,
        citation,
        fields: [
          { label: "Source IP", value: cleanIp(m[1]) },
          { label: "Destination IP", value: cleanIp(m[2]) },
          { label: "Public / NAT IP", value: cleanOrMissing(m[3]) },
          { label: "Session Date", value: dt.date },
          { label: "Session Time", value: dt.time },
          { label: "Data Volume", value: `${Number(m[5]).toLocaleString()} bytes` },
        ],
      };
    }
  }

  if (rtype === "caf") {
    const m =
      /^MSISDN\s+(.+?)\s*\|\s*Subscriber:\s*(.+?)\s*\|\s*IMEI:\s*(.+?)\s*\|\s*Operator:\s*(.+)$/i.exec(
        excerpt,
      );
    if (m) {
      return {
        heading: `SUBSCRIBER RECORD ${indexWithinType}`,
        recordType: rtype,
        sourceLabel,
        filename,
        recordNumber,
        citation,
        fields: [
          { label: "Mobile Number (MSISDN)", value: cleanOrMissing(m[1]) },
          { label: "Subscriber Name", value: cleanOrMissing(m[2]) },
          { label: "Device IMEI", value: cleanOrMissing(m[3]) },
          { label: "Telecom Operator", value: cleanOrMissing(m[4]) },
        ],
      };
    }
  }

  if (rtype === "bank") {
    const m = /^Acct\s+(.+?)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(.*)$/i.exec(excerpt);
    if (m) {
      const dt = formatUtcDateAndTime(m[2]);
      const amtRaw = m[3].trim();
      const txType = amtRaw.startsWith("DR")
        ? "Debit (Outgoing)"
        : amtRaw.startsWith("CR")
          ? "Credit (Incoming)"
          : "Recorded Entry";
      const amtClean = amtRaw.replace(/^(DR|CR)\s*/i, "").trim();
      return {
        heading: `BANK TRANSACTION ${indexWithinType}`,
        recordType: rtype,
        sourceLabel,
        filename,
        recordNumber,
        citation,
        fields: [
          { label: "Account Identifier", value: cleanOrMissing(m[1]) },
          { label: "Transaction Type", value: txType },
          { label: "Amount", value: amtClean ? `INR ${amtClean}` : MISSING_VAL },
          { label: "Date", value: dt.date },
          { label: "Time", value: dt.time },
          { label: "Narration / Reference", value: cleanOrMissing(m[4]) },
        ],
      };
    }
  }

  return {
    heading: `${rtype === "document" ? "DOCUMENT EXTRACT" : "EVIDENCE RECORD"} ${indexWithinType}`,
    recordType: rtype,
    sourceLabel,
    filename,
    recordNumber,
    citation,
    fields: [{ label: "Recorded Details", value: cleanOrMissing(excerpt) }],
  };
}

export function humanizeMissingEvidenceLine(line: string): string {
  const clean = line.replace(/^[•*-]\s*/, "").trim();
  const missingMatch = /^Missing evidence categories in case:\s*(.+?)\.?$/i.exec(clean);
  if (missingMatch) {
    const cats = missingMatch[1].trim();
    return `${cats} are not currently available in this investigation. This analysis is therefore limited to the evidence currently uploaded.`;
  }
  if (/^Document\s*\/\s*OCR Extracts$/i.test(clean)) {
    return "Document evidence and extracted text are not currently available in this investigation. This analysis is therefore limited to the evidence currently uploaded.";
  }
  return clean;
}

export function cleanTechnicalToolPrefix(line: string): string {
  return line
    .replace(/^[•*-]\s*\[[a-z0-9_]+\]\s*/i, "• ")
    .replace(/^\[[a-z0-9_]+\]\s*/i, "")
    .trim();
}

export function parseCopilotReportSections(content: string): CopilotReportSections {
  const lines = content.split(/\r?\n/);
  const summaryLines: string[] = [];
  const findingLines: string[] = [];
  const limitationLines: string[] = [];

  type Bucket = "summary" | "facts" | "findings" | "limitations";
  let current: Bucket = "summary";
  let sawKnownHeading = false;

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line) continue;

    if (/^(Direct Evidence Facts|நேரடி சான்று உண்மைகள்)(\s*\([^)]*\))?:\s*$/i.test(line)) {
      current = "facts";
      sawKnownHeading = true;
      continue;
    }
    if (/^(Analytical Indicators|பகுப்பாய்வு குறியீடுகள்|Recommended Next)(\s*\([^)]*\))?:\s*$/i.test(line)) {
      current = "findings";
      sawKnownHeading = true;
      continue;
    }
    if (/^Recommended Next/i.test(line)) {
      current = "findings";
      sawKnownHeading = true;
      findingLines.push(line);
      continue;
    }
    if (/^(Missing Information(\s*\/\s*Caveats)?|இல்லாத தகவல்கள்(\s*\/\s*வரம்புகள்)?|Missing Info & Notes)(\s*\([^)]*\))?:\s*$/i.test(line)) {
      current = "limitations";
      sawKnownHeading = true;
      continue;
    }

    const cleaned = cleanTechnicalToolPrefix(line);
    if (!cleaned) continue;

    if (current === "summary") {
      summaryLines.push(cleaned);
    } else if (current === "facts") {
      summaryLines.push(cleaned);
    } else if (current === "findings") {
      findingLines.push(cleaned);
    } else {
      limitationLines.push(humanizeMissingEvidenceLine(cleaned));
    }
  }

  // Deduplicate limitations cleanly
  const uniqueLimitations: string[] = [];
  const seenLim = new Set<string>();
  for (const item of limitationLines) {
    const key = item.toLowerCase();
    if (!seenLim.has(key)) {
      seenLim.add(key);
      uniqueLimitations.push(item);
    }
  }

  return {
    summaryLines,
    findingLines,
    limitationLines: uniqueLimitations,
    hasStructuredSections: sawKnownHeading,
  };
}
