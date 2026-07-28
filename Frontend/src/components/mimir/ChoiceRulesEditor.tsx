import { IconPlus, IconTrash } from "@/components/mimir/Icons";

type PickNRule = { type: "pick_n"; n: number; from: string };
type OrGroup = { label: string; qids: string };
type OrGroupsRule = { type: "or_groups"; groups: OrGroup[] };
export type ChoiceRuleDraft = PickNRule | OrGroupsRule;

export type ChoiceInfo = {
  rules: Array<
    | { type: "pick_n"; n: number; from: string[] }
    | { type: "or_groups"; groups: Array<{ label: string; qids: string[] }> }
  >;
};

type Props = {
  rules: ChoiceRuleDraft[];
  onChange: (rules: ChoiceRuleDraft[]) => void;
  disabled?: boolean;
};

const QID_PATTERN = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/;

function splitQids(value: string) {
  return value.split(/[\s,]+/).map((qid) => qid.trim()).filter(Boolean);
}

export function getChoiceInfo(rules: ChoiceRuleDraft[]): ChoiceInfo {
  return {
    rules: rules.map((rule) =>
      rule.type === "pick_n"
        ? { type: rule.type, n: rule.n, from: splitQids(rule.from) }
        : {
            type: rule.type,
            groups: rule.groups.map((group) => ({
              label: group.label.trim(),
              qids: splitQids(group.qids),
            })),
          },
    ),
  };
}

export function getChoiceRulesError(rules: ChoiceRuleDraft[]): string | null {
  if (rules.length > 50) return "You can add at most 50 choice rules.";
  for (const [ruleIndex, rule] of rules.entries()) {
    if (rule.type === "pick_n") {
      const qids = splitQids(rule.from);
      if (qids.length < 1 || qids.length > 50) return `Rule ${ruleIndex + 1} needs 1–50 question IDs.`;
      if (!Number.isInteger(rule.n) || rule.n < 1 || rule.n > qids.length) {
        return `Rule ${ruleIndex + 1}: choose a number from 1 to ${qids.length}.`;
      }
      if (new Set(qids).size !== qids.length) return `Rule ${ruleIndex + 1} contains duplicate question IDs.`;
      if (qids.some((qid) => !QID_PATTERN.test(qid))) return `Rule ${ruleIndex + 1} has an invalid question ID.`;
      continue;
    }

    if (rule.groups.length < 2 || rule.groups.length > 20) return `Rule ${ruleIndex + 1} needs 2–20 groups.`;
    const labels = new Set<string>();
    const usedQids = new Set<string>();
    for (const group of rule.groups) {
      const label = group.label.trim();
      const qids = splitQids(group.qids);
      if (!label || label.length > 64) return `Rule ${ruleIndex + 1}: each group needs a label of up to 64 characters.`;
      if (labels.has(label.toLowerCase())) return `Rule ${ruleIndex + 1} contains duplicate group labels.`;
      labels.add(label.toLowerCase());
      if (qids.length < 1 || qids.length > 50) return `Rule ${ruleIndex + 1}: each group needs 1–50 question IDs.`;
      if (qids.some((qid) => !QID_PATTERN.test(qid))) return `Rule ${ruleIndex + 1} has an invalid question ID.`;
      for (const qid of qids) {
        if (usedQids.has(qid)) return `Rule ${ruleIndex + 1}: a question ID can appear in only one group.`;
        usedQids.add(qid);
      }
    }
  }
  return null;
}

export function ChoiceRulesEditor({ rules, onChange, disabled = false }: Props) {
  const updateRule = (index: number, nextRule: ChoiceRuleDraft) =>
    onChange(rules.map((rule, currentIndex) => (currentIndex === index ? nextRule : rule)));

  const addPickN = () => onChange([...rules, { type: "pick_n", n: 1, from: "" }]);
  const addOrGroups = () =>
    onChange([...rules, { type: "or_groups", groups: [{ label: "Option A", qids: "" }, { label: "Option B", qids: "" }] }]);

  return (
    <section className="card mb-4" aria-labelledby="choice-rules-heading">
      <div className="between mb-2" style={{ alignItems: "flex-start", gap: 16 }}>
        <div>
          <h2 id="choice-rules-heading" style={{ fontSize: "var(--text-base)", fontWeight: 600, margin: 0 }}>
            Question choices <span className="muted" style={{ fontWeight: 400 }}>(optional)</span>
          </h2>
          <p className="muted" style={{ fontSize: "var(--text-xs)", margin: "4px 0 0" }}>
            Set rules for questions where students can choose which answers count.
          </p>
        </div>
        <span className="badge">{rules.length} rule{rules.length === 1 ? "" : "s"}</span>
      </div>

      {rules.map((rule, ruleIndex) => (
        <div key={ruleIndex} className="card mb-3" style={{ padding: 16, background: "var(--surface-2)" }}>
          <div className="between mb-3">
            <div style={{ fontWeight: 600 }}>
              Rule {ruleIndex + 1}: {rule.type === "pick_n" ? "Pick N from" : "OR groups"}
            </div>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={disabled}
              onClick={() => onChange(rules.filter((_, index) => index !== ruleIndex))}
              aria-label={`Remove rule ${ruleIndex + 1}`}
            >
              <IconTrash width={15} height={15} /> Remove
            </button>
          </div>

          {rule.type === "pick_n" ? (
            <div className="row" style={{ alignItems: "flex-end", flexWrap: "wrap", gap: 12 }}>
              <label className="field" style={{ minWidth: 110, flex: "0 1 130px", margin: 0 }}>
                <span className="label">Count (N)</span>
                <input
                  className="input"
                  type="number"
                  min={1}
                  max={50}
                  value={rule.n}
                  disabled={disabled}
                  onChange={(event) => updateRule(ruleIndex, { ...rule, n: Number(event.target.value) })}
                />
              </label>
              <label className="field" style={{ minWidth: 240, flex: "1 1 340px", margin: 0 }}>
                <span className="label">Question IDs</span>
                <input
                  className="input"
                  value={rule.from}
                  disabled={disabled}
                  onChange={(event) => updateRule(ruleIndex, { ...rule, from: event.target.value })}
                  placeholder="e.g. 21, 22, 23, 24, 25"
                  aria-describedby={`pick-n-help-${ruleIndex}`}
                />
              </label>
              <span id={`pick-n-help-${ruleIndex}`} className="muted" style={{ fontSize: "var(--text-xs)", paddingBottom: 10 }}>
                Highest N scores count.
              </span>
            </div>
          ) : (
            <div>
              <p className="muted" style={{ fontSize: "var(--text-xs)", marginTop: 0 }}>
                Only the group with the highest total score counts. Question IDs cannot appear in multiple groups.
              </p>
              {rule.groups.map((group, groupIndex) => (
                <div className="row mb-2" style={{ alignItems: "flex-end", flexWrap: "wrap", gap: 8 }} key={groupIndex}>
                  <label className="field" style={{ minWidth: 130, flex: "0 1 180px", margin: 0 }}>
                    <span className="label">Group label</span>
                    <input
                      className="input"
                      value={group.label}
                      maxLength={64}
                      disabled={disabled}
                      onChange={(event) => updateOrGroup(ruleIndex, groupIndex, { ...group, label: event.target.value }, rules, onChange)}
                    />
                  </label>
                  <label className="field" style={{ minWidth: 240, flex: "1 1 300px", margin: 0 }}>
                    <span className="label">Question IDs</span>
                    <input
                      className="input"
                      value={group.qids}
                      disabled={disabled}
                      onChange={(event) => updateOrGroup(ruleIndex, groupIndex, { ...group, qids: event.target.value }, rules, onChange)}
                      placeholder="e.g. 3A, 3B"
                    />
                  </label>
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    disabled={disabled || rule.groups.length <= 2}
                    onClick={() => updateRule(ruleIndex, { ...rule, groups: rule.groups.filter((_, index) => index !== groupIndex) })}
                    aria-label={`Remove group ${group.label || groupIndex + 1}`}
                  >
                    <IconTrash width={15} height={15} />
                  </button>
                </div>
              ))}
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={disabled || rule.groups.length >= 20}
                onClick={() => updateRule(ruleIndex, { ...rule, groups: [...rule.groups, { label: `Option ${String.fromCharCode(65 + rule.groups.length)}`, qids: "" }] })}
              >
                <IconPlus width={15} height={15} /> Add group
              </button>
            </div>
          )}
        </div>
      ))}

      <div className="row" style={{ flexWrap: "wrap", gap: 8 }}>
        <button type="button" className="btn btn-secondary btn-sm" disabled={disabled || rules.length >= 50} onClick={addPickN}>
          <IconPlus width={15} height={15} /> Add “Pick N from”
        </button>
        <button type="button" className="btn btn-secondary btn-sm" disabled={disabled || rules.length >= 50} onClick={addOrGroups}>
          <IconPlus width={15} height={15} /> Add “OR groups”
        </button>
      </div>
    </section>
  );
}

function updateOrGroup(
  ruleIndex: number,
  groupIndex: number,
  nextGroup: OrGroup,
  rules: ChoiceRuleDraft[],
  onChange: (nextRules: ChoiceRuleDraft[]) => void,
) {
  onChange(rules.map((rule, index) => {
    if (index !== ruleIndex || rule.type !== "or_groups") return rule;
    return { ...rule, groups: rule.groups.map((group, currentIndex) => currentIndex === groupIndex ? nextGroup : group) };
  }));
}
