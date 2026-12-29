// Run with Node 24+ from any directory. The static game is never modified.
import {readFileSync, writeFileSync, mkdirSync} from 'node:fs';
import assert from 'node:assert/strict';
import {scores} from '../src/lib/game.ts';
import {randomConstellation, modelPositions, distance, scorePlacement} from '../src/lib/constellation.ts';

const url = file => new URL(file, import.meta.url);
const read = file => readFileSync(url(file),'utf8');
const binary = (file, Type=Float32Array) => new Type(Uint8Array.from(readFileSync(url(file))).buffer);
const extended=process.argv.includes('--extend');
const experiments=extended || process.argv.includes('--experiments');
const root = '../static/data/', out = 'data/agriculture/constellation/'+(experiments?'experiments/':'');
mkdirSync(url(out),{recursive:true});
const meta = JSON.parse(read(root+'meta.json'));
const game = {...JSON.parse(read(root+'words.json')), meta, ...meta,
  S:binary(root+'scores.bin'), V:binary(root+'vectors.bin')};
const {keys, mystery, count, dims, V} = game;
game.mysteryRow = new Map(mystery.map((id,i)=>[id,i]));
const id = k => {const i=keys.indexOf(k); assert(i>=0,k); return i;};
const tests=[];
let group;
for(const line of read('constellation_cases.txt').split(/\r?\n/)){
  if (!line || line.startsWith('#')) continue;
  if (line.startsWith('[')) { group=line.slice(1,-1); continue; }
  const [a,b,c]=line.split(/\s+/);
  tests.push({group,a:id(a),b:id(b),c:group==='direction'?id(c):Number(c)});
}
assert.equal(new Set(tests.map(t=>[t.a,t.b,t.c].join())).size,tests.length);

// Project the full association matrix onto the exact shipped vocabulary.
const bundle='models/agriculture/hybrid-5.1/';
const full=JSON.parse(read(bundle+'meta.json'));
const mapping=keys.map(k=>full.keys.indexOf(k));
assert(!mapping.includes(-1));
const reverse=new Map(mapping.map((x,i)=>[x,i]));
const offsets=binary(bundle+'offsets.bin',Uint32Array), cols=binary(bundle+'columns.bin',Uint16Array);
const assoc=binary(bundle+'association.bin'), hubs=binary(bundle+'hub.bin');
const semantic=new Float64Array(game.S.length), direct=new Float64Array(game.S.length);
for(const [r,m] of mystery.entries()){
  const row=mapping[m];
  for(let j=offsets[row];j<offsets[row+1];j++){
    const i=reverse.get(cols[j]);
    if(i!==undefined) direct[r*count+i]=assoc[j];
  }
  for(let i=0;i<count;i++){
    let dot=0;
    for(let j=0;j<dims;j++) dot+=V[m*dims+j]*V[i*dims+j];
    semantic[r*count+i]=dot-.1*hubs[mapping[i]];
  }
}
function mix(w, meaning=semantic, links=direct){
  const ceiling=1-(1-w)*.1*Math.min(...mapping.map(i=>hubs[i]));
  const S=Float32Array.from(meaning,(s,i)=>((1-w)*s+w*links[i])/ceiling);
  mystery.forEach((m,r)=>S[r*count+m]=1);
  return {...game,S};
}
assert(mix(.35).S.every((s,i)=>Math.abs(s-game.S[i])<1e-6),'Baseline score mismatch');

let seed=510;
function rng(){ seed=(Math.imul(1664525,seed)+1013904223)>>>0; return seed/2**32; }
const rounds=Array.from({length:60},(_,i)=>randomConstellation(game,rng,i<40));
const survey=['round,mode,x_plus,x_minus,y_plus,y_minus,z_plus,z_minus,word,x,y,z'];
for(const [i,r] of rounds.entries()){
  const ends=r.axes.flatMap(p=>[keys[p.pos],keys[p.neg]??'']);
  for(const word of r.words) survey.push([i,r.half?'half':'full',...ends,keys[word],'','',''].join(','));
}
writeFileSync(url(out+'blind_placements.csv'),survey.join('\n')+'\n');
// Completed copies can be partial, but must retain the original axes and IDs.
const fixtures=new Map(survey.slice(1).map((line,i)=>[line.slice(0,-3),i]));
const guesses=[];
for(const file of process.argv.slice(2).filter(arg=>arg!=='--experiments' && arg!=='--extend')){
  const lines=readFileSync(file,'utf8').trim().split(/\r?\n/);
  assert.equal(lines.shift(),survey[0]);
  const seen=new Set();
  for(const line of lines){
    const fields=line.split(',');
    const cells=fields.splice(-3);
    const i=fixtures.get(fields.join(','));
    assert(i!==undefined && !seen.has(i), 'Unknown or repeated placement: '+line);
    seen.add(i);
    if(cells.every(s=>!s.trim())) continue;
    const guess=cells.map(Number);
    assert(cells.every(s=>s.trim()) && guess.every(x=>Number.isInteger(x*10)) &&
      Math.hypot(...guess)<=1.000001 && (!rounds[Math.floor(i/5)].half || guess[2]>=0),line);
    guesses.push({i,guess});
  }
}
const details=['model,unit,context,group,anchor_or_word,partner_or_positive,limit_or_negative,rank_or_margin,pass'];
const summaries=[];
const runs = experiments ? ['gen5.1','gen5.2','gen5.3','gen5.4','gen5.5'] : ['gen5.1'];
const units={sentence:direct};
if(experiments){
  const recovered=binary(out+'sentence.bin');
  assert(recovered.length===direct.length && recovered.every((x,i)=>x===direct[i]),'sentence evidence mismatch');
  units.paragraph=binary(out+'paragraph.bin');
  units.blend=Float64Array.from(direct,(x,i)=>(x+units.paragraph[i])/2);
  units.article=binary(out+'article.bin');
}
const answers=['round,mode,x_plus,x_minus,y_plus,y_minus,z_plus,z_minus,word,x,y,z'];
for(const [i,r] of rounds.entries()){
  for(const [j,target] of r.targets.entries()) answers.push(survey[1+i*5+j].slice(0,-3)+','+target.join(','));
}
writeFileSync(url(out+'shipped_positions.csv'),answers.join('\n')+'\n');
for(const model of runs){
 const meaning=experiments?binary(out+model+'.bin',Float64Array):semantic;
 assert(meaning.length===semantic.length);
 if(model==='gen5.1') assert(meaning.every((x,i)=>Math.abs(x-semantic[i])<1e-6));
 for(const [unit,links] of Object.entries(units)){
  assert(links.length===game.S.length);
  for(const w of (extended?[.65,.7,.75,.8,.85,.9,.95,1]:experiments?[.35,.45,.5,.6]:[0,.25,.35,.45,.5,.6,.75,1])){
  if(experiments && unit==="sentence" && w===.35) console.error("Scoring "+model);
  const d=w===.35 && model==='gen5.1' && unit==='sentence'?game:mix(w,meaning,links);
  const summary={model,unit,context:w,association:0,similarity:0,direction:0};
  for(const {group,a,b,c} of tests){
    const axis=group==='direction';
    const row=scores(d,a);
    // Rank against all other keys. Use the worst tied rank to avoid rewarding zero ties.
    const value=axis?scores(d,b)[a]-scores(d,c)[a]:row.reduce((n,v,j)=>n+(j!==a&&v>=row[b]),0);
    const pass=axis?value>0:value<=c;
    summary[group]+=Number(pass);
    details.push([model,unit,w,group,keys[a],keys[b],axis?keys[c]:c,value,pass].join(','));
  }
  for(const half of [true,false]){
    const shifts=[], results=[];
    for(const r of rounds.filter(r=>r.half===half)){
      const positions=modelPositions(d,r.axes);
      for(const {i,guess} of guesses){
        if(rounds[Math.floor(i/5)]===r) results.push(scorePlacement(positions[r.words[i%5]],guess));
      }
      r.words.forEach((word,j)=>shifts.push(distance(positions[word],r.targets[j])));
    }
    if(results.length){
      const prefix=half?'half':'full';
      summary[prefix+'N']=results.length;
      summary[prefix+'Within035']=results.filter(x=>x.distance<=.35).length/results.length;
      summary[prefix+'MeanPoints']=results.reduce((s,x)=>s+x.points,0)/results.length;
    }
    summary[half?'halfMovedOver035':'fullMovedOver035']=shifts.filter(s=>s>.35).length;
  }
  summaries.push(summary);
  }
 }
}
console.table(summaries);
writeFileSync(url(out+(extended?'extended_cases.csv':'cases.csv')),details.join('\n')+'\n');
writeFileSync(url(out+(extended?'extended_summary.json':'summary.json')),JSON.stringify(summaries,null,2));
