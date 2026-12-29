// Offline export only. Replay the benchmark using the repository's geometry.
import {readFileSync,writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {modelPositions,randomConstellation,distance} from '../../src/lib/constellation.ts';
const dir=process.argv[2];
const read=p=>JSON.parse(readFileSync(p,'utf8'));
const binary=p=>new Float32Array(Uint8Array.from(readFileSync(p)).buffer);
function data(p){
  const words=read(p+'/words.json'), meta=read(p+'/meta.json');
  return {...words,...meta,meta,V:binary(p+'/vectors.bin'),S:binary(p+'/scores.bin'),
    mysteryRow:new Map(words.mystery.map((m,i)=>[m,i]))};
}
const base=data(new URL('../../static/data',import.meta.url).pathname);
const main=data(dir+'/data');
const alt={...main,S:binary(dir+'/alternative/scores.bin')};
assert.deepEqual(base.keys,main.keys);
const key=i=>i===null?null:base.keys[i];
let seed=510;
function rng(){seed=(Math.imul(1664525,seed)+1013904223)>>>0;return seed/2**32}
const rounds=[], answers=[];
let mainMoved=0,altMoved=0;
for(let id=0;id<60;id++){
  const r=randomConstellation(base,rng,id<40);
  const a=modelPositions(main,r.axes), b=modelPositions(alt,r.axes);
  rounds.push({id,half:r.half,axes:r.axes.map(({pos,neg})=>({pos:key(pos),neg:key(neg)})),words:r.words.map(key)});
  answers.push({id,theme:key(r.theme),placements:r.words.map((w,i)=>{
    mainMoved+=Number(distance(r.targets[i],a[w])>.35);
    altMoved+=Number(distance(r.targets[i],b[w])>.35);
    return {word:key(w),shipped51:r.targets[i],blend65:a[w],blend80:b[w]};
  })});
}
assert.equal(mainMoved,80);
assert.equal(altMoved,114);
writeFileSync(dir+'/prompts/rounds.json',JSON.stringify(rounds));
writeFileSync(dir+'/answers/rounds.json',JSON.stringify(answers));
