import React, { useState } from "react";
import { CheckCircle2, Folder, FolderSearch, ShieldAlert } from "lucide-react";
import { AlertBanner, Button, Input } from "../ui";
import {
  assignEvidenceFolderApi,
  validateEvidenceFolderApi,
} from "../../lib/api";
import type { FolderValidationResponse } from "../../types/auth";

interface AssignEvidenceFolderViewProps {
  token: string;
  caseId: string;
  crimeNumber: string;
  existingFolderPath: string | null;
  onAssigned: () => void;
  onCancel: () => void;
}

export const AssignEvidenceFolderView: React.FC<
  AssignEvidenceFolderViewProps
> = ({
  token,
  caseId,
  crimeNumber,
  existingFolderPath,
  onAssigned,
  onCancel,
}) => {
  const [folderPath, setFolderPath] = useState(existingFolderPath ?? "");
  const [validation, setValidation] =
    useState<FolderValidationResponse | null>(null);
  const [confirmReassign, setConfirmReassign] = useState(false);
  const [isValidating, setIsValidating] = useState(false);
  const [isAssigning, setIsAssigning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runValidation = async (candidatePath: string) => {
    setError(null);
    if (!candidatePath.trim()) {
      setValidation(null);
      return;
    }
    setIsValidating(true);
    try {
      const res = await validateEvidenceFolderApi(
        token,
        caseId,
        candidatePath.trim(),
      );
      setValidation(res);
    } catch (err) {
      setValidation(null);
      setError(
        err instanceof Error ? err.message : "Failed to validate folder.",
      );
    } finally {
      setIsValidating(false);
    }
  };

  const handleChooseFolder = async () => {
    setError(null);
    if (window.cybersleuth?.selectEvidenceFolder) {
      const result = await window.cybersleuth.selectEvidenceFolder();
      if (!result.canceled && result.folderPath) {
        setFolderPath(result.folderPath);
        await runValidation(result.folderPath);
      }
    } else {
      setError(
        "Native OS folder picker is available inside the Electron desktop app. Enter or paste a local folder path below and click Validate Folder.",
      );
    }
  };

  const handleAssignSubmit = async () => {
    setError(null);
    if (!folderPath.trim()) {
      setError("Select or enter a local folder path first.");
      return;
    }
    setIsAssigning(true);
    try {
      await assignEvidenceFolderApi(
        token,
        caseId,
        folderPath.trim(),
        confirmReassign || Boolean(existingFolderPath),
      );
      onAssigned();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to assign evidence folder.",
      );
    } finally {
      setIsAssigning(false);
    }
  };

  return (
    <div className="max-w-6xl mx-auto space-y-6 cs-fade-in">
      <div>
        <p className="cs-eyebrow text-forensic-cyan">Chain-of-Custody Intake</p>
        <h1 className="text-2xl sm:text-3xl font-sans font-bold text-white tracking-tight mt-1">
          Assign Evidence Folder
        </h1>
        <p className="text-sm text-slate-400 mt-1">
          Select a folder for case{" "}
          <span className="font-mono font-semibold text-forensic-cyan">
            {crimeNumber}
          </span>{" "}
          (exactly one). Never automatically selected.
        </p>
      </div>

      {error && (
        <AlertBanner tone="critical" title="Folder Selection" message={error} />
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        <section className="lg:col-span-7 cs-glass-card rounded-xl p-7 flex flex-col justify-between space-y-6">
          <div className="flex items-start gap-5">
            <div className="h-16 w-16 rounded-xl bg-forensic-blue/15 border border-forensic-cyan/35 flex items-center justify-center text-forensic-cyan shrink-0">
              <Folder className="h-8 w-8" aria-hidden="true" />
            </div>
            <div className="space-y-2">
              <h2 className="text-base font-semibold text-white">
                Select Evidence Folder
              </h2>
              <p className="text-xs text-slate-400 leading-relaxed max-w-md">
                Use the native file dialog to choose the evidence folder.
                Original files will remain strictly read-only and will never be
                renamed, moved, or modified.
              </p>
              <div className="pt-1">
                <Button
                  variant="secondary"
                  size="md"
                  leftIcon={<FolderSearch className="h-4 w-4 text-forensic-cyan" aria-hidden="true" />}
                  onClick={() => void handleChooseFolder()}
                >
                  Choose Folder
                </Button>
              </div>
            </div>
          </div>

          <div className="pt-4 border-t border-slate-800 flex flex-wrap items-end gap-3">
            <div className="flex-1 min-w-[240px]">
              <Input
                label="Local Directory Path"
                placeholder="Enter server folder path (or upload in Evidence Repository)"
                value={folderPath}
                onChange={(e) => {
                  setFolderPath(e.target.value);
                  setValidation(null);
                }}
              />
            </div>
            <Button
              variant="secondary"
              size="lg"
              isLoading={isValidating}
              onClick={() => void runValidation(folderPath)}
            >
              Validate Path
            </Button>
          </div>
        </section>

        <section className="lg:col-span-5 cs-glass-card rounded-xl p-7 flex flex-col justify-between space-y-5">
          <div className="space-y-3">
            <h2 className="text-base font-semibold text-white">
              Selected Folder
            </h2>

            <div className="p-3.5 rounded-lg bg-navy-950 border border-slate-700/80 font-mono text-xs text-forensic-cyan break-all min-h-[52px] flex items-center">
              {validation?.normalized_path || folderPath || "No folder selected yet"}
            </div>

            {validation && (
              <div
                className={`flex items-start gap-2 text-xs font-medium ${
                  validation.is_valid ? "text-emerald-400" : "text-red-400"
                }`}
              >
                {validation.is_valid ? (
                  <>
                    <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" />
                    <span>
                      Valid folder ({validation.file_count} top-level files detected)
                    </span>
                  </>
                ) : (
                  <>
                    <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" />
                    <span>{validation.reason}</span>
                  </>
                )}
              </div>
            )}

            {existingFolderPath && existingFolderPath !== folderPath && (
              <label className="flex items-start gap-2 text-xs text-slate-300 cursor-pointer pt-1">
                <input
                  type="checkbox"
                  checked={confirmReassign}
                  onChange={(e) => setConfirmReassign(e.target.checked)}
                  className="mt-0.5 accent-forensic-blue"
                />
                <span>
                  Confirm replacing existing evidence folder assignment.
                </span>
              </label>
            )}
          </div>

          <div className="flex items-center justify-end gap-3 pt-4 border-t border-slate-800">
            <Button variant="secondary" size="md" onClick={onCancel}>
              Cancel
            </Button>
            <Button
              variant="primary"
              size="md"
              isLoading={isAssigning}
              disabled={!folderPath.trim() || (validation !== null && !validation.is_valid)}
              onClick={() => void handleAssignSubmit()}
            >
              Assign Folder
            </Button>
          </div>
        </section>
      </div>
    </div>
  );
};
