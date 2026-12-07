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
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Badge tone="ivory" mono>
            SCHEDULED IN {milestone.toUpperCase()}
          </Badge>
          <h1 className="mt-2 text-3xl font-serif font-semibold text-obsidian">
            {title}
          </h1>
          <p className="mt-1 text-sm text-obsidian/70 leading-relaxed">
            {description}
          </p>
        </div>
        <Button
          variant="ivory"
          size="sm"
          leftIcon={<ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />}
          onClick={onReturn}
        >
          {returnLabel}
        </Button>
      </div>

      <Panel
        surface="ivory"
        title="Planned Verified Capabilities"
        subtitle="CyberSleuth AI strictly avoids placeholder data or simulated results prior to backend implementation."
      >
        <ul className="space-y-3 text-xs text-obsidian/80">
          {capabilities.map((item) => (
            <li key={item} className="flex items-start gap-2.5">
              <Layers
                className="h-3.5 w-3.5 text-crimson shrink-0 mt-0.5"
                aria-hidden="true"
              />
              <span>{item}</span>
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
};
