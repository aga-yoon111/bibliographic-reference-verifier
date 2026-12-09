// Read field boundaries without interpreting or rewriting BibTeX values.
export function readFields(text, offset = 0) {
  const fields = [];
  let cursor = text.indexOf(",") + 1;
  if (!cursor) return fields;
  while (cursor < text.length) {
    const from = cursor;
    while (/\s/.test(text[cursor] || "") || text[cursor] === ",") cursor++;
    if (/[})]/.test(text[cursor] || "")) break;
    const match = /^([\w-]+)\s*=\s*/.exec(text.slice(cursor));
    if (!match) return [];
    const nameFrom = cursor;
    cursor += match[0].length;
    const valueFrom = cursor;
    let depth = 0, quoted = false, escaped = false;
    for (; cursor < text.length; cursor++) {
      const character = text[cursor];
      if (escaped) { escaped = false; continue; }
      if (character === "\\") { escaped = true; continue; }
      if (character === '"' && !depth) { quoted = !quoted; continue; }
      if (quoted) continue;
      if (character === "{") depth++;
      else if (character === "}" && depth) depth--;
      else if (!depth && (character === "," || character === "}" || character === ")")) break;
    }
    if (depth || quoted || cursor === text.length) return [];
    let valueTo = cursor;
    while (valueTo > valueFrom && /\s/.test(text[valueTo - 1])) valueTo--;
    const to = text[cursor] === "," ? ++cursor : valueTo;
    fields.push({name: match[1].toLowerCase(), from: offset + from, to: offset + to,
      nameFrom: offset + nameFrom, nameTo: offset + nameFrom + match[1].length,
      valueFrom: offset + valueFrom, valueTo: offset + valueTo});
  }
  return fields;
}

export function proposalChanges(doc, reference, field) {
  const fields = reference.fields || readFields(doc.sliceString(reference.from, reference.to), reference.from);
  const proposal = fields.find(item => item.name === `x-suggested-${field}`);
  if (!proposal || proposal.valueFrom === proposal.valueTo) return [];
  const value = doc.sliceString(proposal.valueFrom, proposal.valueTo);
  if (readFields(`@misc{proposal, ${proposal.name} = ${value},\n}`).length !== 1) return [];
  const target = fields.find(item => item.name === field);
  if (!target) return [{from: proposal.nameFrom, to: proposal.nameTo, insert: field}];
  return [
    {from: target.valueFrom, to: target.valueTo, insert: doc.sliceString(proposal.valueFrom, proposal.valueTo)},
    {from: proposal.from, to: proposal.to, insert: ""},
  ].sort((a, b) => a.from - b.from);
}

export function cancelProposalChanges(doc, reference, field, acceptance) {
  const fields = reference.fields || readFields(doc.sliceString(reference.from, reference.to), reference.from);
  const target = fields.find(item => item.name === field);
  if (!target) return [];
  const proposalExists = fields.some(item => item.name === `x-suggested-${field}`);
  if (acceptance.before === null) {
    return proposalExists ? [{from: target.from, to: target.to, insert: ""}] : [
      {from: target.nameFrom, to: target.nameTo, insert: `x-suggested-${field}`},
      {from: target.valueFrom, to: target.valueTo, insert: acceptance.value},
    ];
  }
  if (proposalExists) return [{from: target.valueFrom, to: target.valueTo, insert: acceptance.before}];
  const indent = doc.lineAt(target.nameFrom).text.match(/^[\t ]*/)[0];
  const separator = doc.sliceString(target.valueTo, target.to) || ",";
  return [{from: target.valueFrom, to: target.to,
    insert: `${acceptance.before}${separator}\n${indent}x-suggested-${field} = ${acceptance.value},`}];
}

function arrangeFields(text) {
  const fields = readFields(text);
  const proposals = fields.filter(field => field.name.startsWith("x-suggested-"));
  if (!proposals.length) return text;
  const ordered = [];
  for (const field of fields.filter(field => !proposals.includes(field))) {
    ordered.push(field, ...proposals.filter(proposal => proposal.name === `x-suggested-${field.name}`));
  }
  ordered.push(...proposals.filter(proposal => !ordered.includes(proposal)));
  const contents = ordered.map((field, index) => {
    const raw = text.slice(field.from, field.to);
    return index < ordered.length - 1 && !raw.endsWith(",") ? raw + "," : raw;
  });
  return text.slice(0, fields[0].from) + contents.join("") + text.slice(fields.at(-1).to);
}

export function arrangeProposals(processed, references) {
  const source = processed.replace(/\r\n?/g, "\n");
  const parts = [], arranged = [];
  let cursor = 0, offset = 0;
  for (const ref of references) {
    const prefix = source.slice(cursor, ref.from);
    const entry = arrangeFields(source.slice(ref.from, ref.to));
    offset += prefix.length;
    arranged.push({...ref, from: offset, to: offset + entry.length});
    parts.push(prefix, entry);
    offset += entry.length;
    cursor = ref.to;
  }
  parts.push(source.slice(cursor));
  return {processed: parts.join(""), references: arranged};
}
