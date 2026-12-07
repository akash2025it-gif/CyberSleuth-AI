/**
 * Authoritative CyberSleuth AI Design Tokens.
 * Approved Palette ONLY:
 * - Obsidian: #171717
 * - Graphite: #292929
 * - Warm Ivory: #F5F1E8
 * - Champagne: #B99A65
 * - Stone: #A7A196
 * - Muted Crimson: #8D3939
 */
export const PALETTE = {
  obsidian: "#171717",
  graphite: "#292929",
  warmIvory: "#F5F1E8",
  champagne: "#B99A65",
  stone: "#A7A196",
  mutedCrimson: "#8D3939",
} as const;

export const WORKSTATION_RULES = {
  primaryCanvas: PALETTE.obsidian,
  elevatedSurface: PALETTE.graphite,
  evidenceTableSurface: PALETTE.warmIvory,
  activeAccent: PALETTE.champagne,
  secondaryText: PALETTE.stone,
  criticalAlert: PALETTE.mutedCrimson,
} as const;
