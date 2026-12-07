import React from "react";
import { ArrowLeft, Layers } from "lucide-react";
import { Badge, Button, Panel } from "../ui";

interface ModuleReadinessViewProps {
  milestone: string;
  title: string;
  description: string;
  capabilities: string[];
  returnLabel: string;
  onReturn: () => void;
}

export const ModuleReadinessView: React.FC<ModuleReadinessViewProps> = ({
  milestone,
  title,
  description,
  capabilities,
  returnLabel,
  onReturn,
}) => {
  return (
    <div className="max-w-3xl space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <Badge tone="accent" mono>
            SCHEDULED IN {milestone}
          </Badge>
          <h1 className="mt-2 text-xl font-semibold text-ivory">{title}</h1>
          <p className="mt-1 text-xs text-stone leading-relaxed">{description}</p>
        </div>
        <Button
          variant="secondary"
          size="sm"
          leftIcon={<ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />}
          onClick={onReturn}
        >
          {returnLabel}
        </Button>
      </div>

      <Panel
        title="Planned Verified Capabilities"
        subtitle="CyberSleuth AI strictly avoids placeholder data or simulated results prior to backend implementation."
      >
        <ul className="space-y-2.5 text-xs text-stone">
          {capabilities.map((item) => (
            <li key={item} className="flex items-start gap-2.5">
              <Layers
                className="h-3.5 w-3.5 text-champagne shrink-0 mt-0.5"
                aria-hidden="true"
              />
              <span className="text-ivory/90">{item}</span>
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
};
