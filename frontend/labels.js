// Option label "name (units)"; no parentheses when the variable has no units.
export function optionLabel(v) {
  return v.units ? `${v.name} (${v.units})` : v.name;
}
