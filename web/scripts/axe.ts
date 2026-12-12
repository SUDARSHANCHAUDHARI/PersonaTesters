// Adapted from web-agent-testers by Pierre Raffalli (MIT)
// https://github.com/pierridotite/web-agent-testers/blob/c74bfbc/plugins/web-agent-testers/scripts/axe.ts
/**
 * axe-core, as an option. `wat setup --axe` installs it in WAT_HOME, at the version below, and
 * `wat axe` runs it on the screen of a persona. It is never a dependency of the plugin or of the
 * project under test: wat reads it from WAT_HOME only, so that every run checks the same rules.
 */
import { join } from "node:path";

/** The axe-core that `wat setup --axe` installs. */
export const AXE_VERSION = "4.14.1";

/** Where `wat setup --axe` puts axe-core. */
export function axeFile(home: string): string {
  return join(home, "node_modules", "axe-core", "axe.min.js");
}

/** What to do when axe-core is not there. */
export function axeMissing(home: string): string {
  return `axe-core is not installed: run "wat setup --axe" once. It installs axe-core ${AXE_VERSION} in ${home}, not in your project`;
}

/** A rule of axe-core that the page breaks, with the elements that break it. */
export interface AxeRule {
  id: string;
  /** minor, moderate, serious or critical */
  impact: string;
  /** What the rule asks, in axe-core's words, such as "Form elements must have labels". */
  help: string;
  url: string;
  /** n: the element's number in the screen list, 0 when it is not listed; what: as the list shows it, or its HTML. */
  elements: { n: number; what: string }[];
}

const IMPACTS = ["critical", "serious", "moderate", "minor"];

/** The lines `wat axe` prints: the rules broken, the worst first, each with its elements by number. */
export function axeLines(version: string, rules: AxeRule[], scope: string): string[] {
  const lines: string[] = [];
  if (version !== AXE_VERSION) lines.push(`Note: axe-core ${version} is installed, wat expects ${AXE_VERSION}: run "wat setup --axe" again`);
  if (!rules.length) return [...lines, `axe-core ${version}, ${scope}: no rule broken`];
  const sorted = [...rules].sort((a, b) => rank(a.impact) - rank(b.impact));
  lines.push(`axe-core ${version}, ${scope}: ${rules.length} rule(s) broken`);
  for (const rule of sorted) {
    const listed = rule.elements.filter((e) => e.n > 0).map((e) => e.what);
    const others = rule.elements.filter((e) => e.n === 0).map((e) => e.what);
    const where = [...listed, ...(others.length ? [`${others.length} not in the list: ${others.slice(0, 3).join(", ")}${others.length > 3 ? ", ..." : ""}`] : [])];
    lines.push(`- ${rule.impact}: ${rule.help} (${rule.id}): ${where.join("; ")}`);
    lines.push(`  ${rule.url}`);
  }
  // axe-core reads the code of the page: what a person meets on a path is the tester's to find
  lines.push("axe-core checks the code of this screen against its rules. Look at the screenshot before you report one, and record what matters to the persona with a check (wat bug name N, size N, contrast N).");
  return lines;
}

function rank(impact: string): number {
  const i = IMPACTS.indexOf(impact);
  return i < 0 ? IMPACTS.length : i;
}
