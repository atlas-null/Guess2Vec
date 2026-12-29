// load(name) returns a Promise<ArrayBuffer> for one file in this bundle.
export async function createScorer(load) {
  const read = async (name, Type) => new Type(await load(name + ".bin"));
  const [meta, x, hub, offsets, cols, assoc] = await Promise.all([
    load("meta.json").then(b => JSON.parse(new TextDecoder().decode(b))),
    read("vectors", Float32Array), read("hub", Float32Array),
    read("offsets", Uint32Array), read("columns", Uint16Array),
    read("association", Float32Array)
  ]);
  const {keys, dimensions: d, allowed, aliases} = meta;
  const n = keys.length;
  if (meta.version !== "hybrid-5.1" || x.length !== n*d || hub.length !== n ||
      offsets.length !== n+1 || offsets[n] !== cols.length || cols.length !== assoc.length)
    throw Error("Incompatible scoring assets");
  const ids = new Map(keys.map((k,i) => [k,i]));
  function resolve(text) {
    if (text.endsWith("_PROPN")) return undefined;
    const name = text.trim().toLowerCase().split(/[\s_]+/)
      .map(w => Object.hasOwn(aliases,w) ? aliases[w] : w).join("_");
    return ids.get(name);
  }
  function context(i) {
    const result = new Float32Array(n);
    for (let j = offsets[i]; j < offsets[i+1]; j++) result[cols[j]] = assoc[j];
    return result;
  }
  function rank(left, right, {allKeys = false} = {}) {
    const a = resolve(left), b = resolve(right);
    if (a === undefined || b === undefined || a === b) throw Error("Choose distinct known clues");
    const ac = context(a), bc = context(b);
    let norm = 0;
    for (let j=0; j<d; j++) norm += (x[a*d+j]+x[b*d+j])**2;
    norm = Math.sqrt(norm);
    if (norm < 1e-6) throw Error("Unstable midpoint");
    const results = [];
    for (const i of (allKeys ? keys.keys() : allowed)) {
      if (i === a || i === b) continue;
      let sa = 0, sb = 0;
      for (let j=0; j<d; j++) {
        const v = x[i*d+j];
        sa += v*x[a*d+j];
        sb += v*x[b*d+j];
      }
      const semantic = .5*((sa+sb)/norm + Math.min(sa,sb));
      const score = .55*(semantic - .10*hub[i]) + .45*Math.sqrt(ac[i]*bc[i]);
      results.push({key:keys[i], score});
    }
    return results.sort((u,v) => v.score-u.score);
  }
  return {rank, canonical: text => keys[resolve(text)]};
}
