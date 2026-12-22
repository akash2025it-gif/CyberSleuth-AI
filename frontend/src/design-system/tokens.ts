/**
 * Authoritative CyberSleuth AI Police Cyber-Forensics Design Tokens.
 * Approved Visual Direction:
 * - Deep Midnight Navy: #060D1A (canvas) / #0B1528 (elevated) / #111F38 (surface)
 * - Electric Forensic Blue: #2563EB / #3B82F6
 * - Cyan Highlights: #06B6D4 / #22D3EE
 * - Restrained Amber: #D97706 / #F59E0B
 * - Forensic Slate Text: #F1F5F9 (primary) / #94A3B8 (secondary)
 * - Alert Crimson: #EF4444
 */
export const PALETTE = {
  midnightNavy: "#060D1A",
  elevatedNavy: "#0B1528",
  surfaceNavy: "#111F38",
  forensicBlue: "#2563EB",
  cyanHighlight: "#22D3EE",
  restrainedAmber: "#F59E0B",
  slatePrimary: "#F1F5F9",
  slateSecondary: "#94A3B8",
  alertCrimson: "#EF4444",
} as const;

export const WORKSTATION_RULES = {
  primaryCanvas: PALETTE.midnightNavy,
  elevatedSurface: PALETTE.elevatedNavy,
  cardSurface: PALETTE.surfaceNavy,
  activeAccent: PALETTE.forensicBlue,
  highlightAccent: PALETTE.cyanHighlight,
  warningAccent: PALETTE.restrainedAmber,
  secondaryText: PALETTE.slateSecondary,
  criticalAlert: PALETTE.alertCrimson,
} as const;
