import React, { useCallback, useEffect, useState } from "react";
import { Briefcase, FolderSearch } from "lucide-react";
import { AlertBanner, Button, EmptyState } from "../ui";
import { fetchCases } from "../../lib/api";
import type { CaseListItem } from "../../types/auth";
import { CaseEvidenceWorkspace } from "./CaseEvidenceWorkspace";

interface EvidenceWorkspaceViewProps {
  token: string;
  initialCaseId: string | null;
  onAssignFolder: (caseId: string) => void;
  onOpenCases: () => void;
}

export const EvidenceWorkspaceView: React.FC<EvidenceWorkspaceViewProps> = ({
  token,
  initialCaseId,
  onAssignFolder,
  onOpenCases,
}) => {
  const [cases, setCases] = useState<CaseListItem[]>([]);
  const [selectedCaseId, setSelectedCaseId] = useState<string>(
    initialCaseId ?? "",
  );
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadCases = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await fetchCases(token, { page: 1, pageSize: 50 });
      setCases(res.items);
      if (res.items.length > 0) {
        const hasInitial =
          initialCaseId && res.items.some((c) => c.id === initialCaseId);
        setSelectedCaseId((prev) => {
          if (hasInitial && initialCaseId) return initialCaseId;
          if (prev && res.items.some((c) => c.id === prev)) return prev;
          const withFolder = res.items.find((c) => c.evidence_folder_path);
          return (withFolder ?? res.items[0]).id;
        });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load cases.");
    } finally {
      setIsLoading(false);
    }
  }, [initialCaseId, token]);

  useEffect(() => {
    void loadCases();
  }, [loadCases]);

  const activeCase = cases.find((c) => c.id === selectedCaseId) ?? null;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-obsidian">
            Evidence Inventory &amp; Processing
          </h1>
          <p className="text-xs text-obsidian/70 mt-1">
            Read-only SHA-256 verification, investigator category confirmation, and structured CDR/IPDR/CAF/Bank parsing.
          </p>
        </div>

        {cases.length > 0 && (
          <div className="flex items-center gap-2 bg-white border border-stone/45 rounded-md px-3 py-1.5">
            <Briefcase className="h-4 w-4 text-obsidian/60" aria-hidden="true" />
            <label
              htmlFor="evidence-case-select"
              className="text-xs font-medium text-obsidian/70"
            >
              Case:
            </label>
            <select
              id="evidence-case-select"
              value={selectedCaseId}
              onChange={(e) => setSelectedCaseId(e.target.value)}
              className="text-xs font-mono font-semibold text-obsidian bg-transparent focus:outline-none"
            >
              {cases.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.crime_number} — {c.title}
                </option>
              ))}
            </select>
          </div>
        )}
      </header>

      {error && <AlertBanner tone="critical" title="Error" message={error} />}

      {isLoading ? (
        <div className="bg-white/90 rounded-lg border border-stone/40 p-10 text-center text-xs text-obsidian/70">
          Loading assigned cases...
        </div>
      ) : !activeCase ? (
        <EmptyState
          surface="ivory"
          title="No Investigation Cases Found"
          description="Create an investigation case and manually assign an evidence folder before scanning files."
          icon={<FolderSearch className="h-6 w-6" />}
          action={
            <Button variant="danger" size="sm" onClick={onOpenCases}>
              Open Case Management
            </Button>
          }
        />
      ) : (
        <section className="bg-white/90 rounded-lg border border-stone/40 shadow-panel p-5">
          <CaseEvidenceWorkspace
            token={token}
            caseId={activeCase.id}
            evidenceFolderPath={activeCase.evidence_folder_path}
            onAssignFolder={() => onAssignFolder(activeCase.id)}
            onDataChanged={() => void loadCases()}
          />
        </section>
      )}
    </div>
  );
};
