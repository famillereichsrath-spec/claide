// Key lock test: runs the app's own audio-thread deck on a generated track (kick every 0.5 s over a steady tone).
//   node dj-mixer/tests/keylock.js
// Checks at several tempos and keys: kicks evenly spaced, none doubled or lost, tone at the right pitch.
const fs=require('fs'),path=require('path'),s=fs.readFileSync(path.join(__dirname,'../index.html'),'utf8');
const cut=(a,b)=>{const i=s.indexOf(a);return s.slice(i,s.indexOf(b,i))};
const SR=48000;global.sampleRate=SR;global.currentTime=0;let Proc;
global.AudioWorkletProcessor=class{constructor(){this.port={postMessage(){}}}};global.registerProcessor=(n,c)=>{if(n==='deck-proc')Proc=c};
(0,eval)(cut('class Shifter{','/* ---------- 3.23')+cut('class RushGuard{','class KeyLock')+cut('class KeyLock{','/* ---------- deck: sample')+'\nglobalThis.Shifter=Shifter;globalThis.KeyLock=KeyLock;globalThis.RushGuard=RushGuard;');
(0,eval)(cut('/* runs on the audio thread','</script>'));
const beat=SR/2,N=SR*30,kick=new Float32Array(N),tone=new Float32Array(N);
for(let i=0;i<N;i++)tone[i]=0.12*Math.sin(2*Math.PI*440*i/SR);
for(let p=beat;p<N;p+=beat)for(let j=0;j<7000&&p+j<N;j++){const t=j/SR;kick[p+j]=0.7*Math.sin(2*Math.PI*(50*t+4*(1-Math.exp(-t*40))))*Math.exp(-t*22)+(j<96?0.3*Math.sin(j*0.45)*(1-j/96):0)}
function play(x,c,loop){const d=new Proc(),I=new Int16Array(N);for(let i=0;i<N;i++)I[i]=Math.max(-1,Math.min(1,x[i]))*32767;
  d.port.onmessage({data:{t:'buf',L:I,R:null,sr:SR,g:1,q:1}});d.port.onmessage({data:{t:'c',c:{...c,loop:loop||null}}});d.port.onmessage({data:{t:'v',k:'playing',v:true,ver:1}});
  const M=SR*20,out=new Float32Array(M),l=new Float32Array(128),r=new Float32Array(128);const t0=process.hrtime.bigint();
  for(let o=0;o+128<=M;o+=128){d.process([],[[l,r]]);out.set(l,o);currentTime=(o+128)/SR}
  return{out,load:Number(process.hrtime.bigint()-t0)/2e8}}
// hits = bursts of fast movement (the click of each kick), whatever their exact level; two bursts 8 ms or more apart count as two
function kicks(y){const e=new Float32Array(y.length);let q=0;for(let i=97;i<y.length;i++){q+=(y[i]-y[i-1])**2-(y[i-96]-y[i-97])**2;e[i]=q}let mx=0;for(const v of e)if(v>mx)mx=v;
  const h=[];let up=false,last=-1e9;for(let i=0;i<e.length;i++){if(!up&&e[i]>mx*0.25){up=true;if(i-last>384)h.push(i)}if(up)last=i;if(up&&e[i]<mx*0.08)up=false}return h}
function freq(y){const z=[];for(let i=SR*2+1;i<SR*18;i++)if(y[i-1]<0&&y[i]>=0)z.push(i-1+(-y[i-1])/(y[i]-y[i-1]));return(z.length-1)*SR/(z[z.length-1]-z[0])}
let bad=0;const both=kick.map((v,i)=>v+tone[i]);
for(const [rate,key,loop] of [[1,0],[1.005,0],[1.03,0],[0.97,0],[1.08,0],[0.92,0],[1.16,0],[1.13,0],[0.84,0],[1.3,0],[0.7,0],[1,7],[1,-7],[1,2],[1,-3],[1.05,3],[1.03,0,[4,6]],[0.96,0,[4,4.5]]]){
  const a=play(both,{rate,key,klock:true},loop),h=kicks(a.out),want=beat/rate,iv=h.slice(1).map((v,i)=>v-h[i]),err=iv.map(v=>(v-want)/48);
  const worst=Math.max(...err.map(Math.abs)),f=freq(play(tone,{rate,key,klock:true}).out),wf=440*Math.pow(2,key/12),n=Math.floor((20*rate-(loop?0:0))/0.5);
  const ok=worst<5&&Math.abs(f/wf-1)<0.004&&Math.abs(h.length-n)<=1;if(!ok)bad++;
  console.log(`${ok?'PASS':'FAIL'} tempo ${((rate-1)*100).toFixed(1)}% key ${key}${loop?' loop '+loop:''}: ${h.length} kicks (about ${n}), worst timing error ${worst.toFixed(1)} ms, tone ${f.toFixed(1)} Hz (want ${wf.toFixed(1)}), load ${a.load.toFixed(2)}%`)}
// stems: removing a part that is the whole track must leave silence, also while the key lock is correcting
{const d=new Proc(),I=new Int16Array(N),z=new Int16Array(N),m=x=>d.port.onmessage({data:x});for(let i=0;i<N;i++)I[i]=both[i]*32767;m({t:'buf',L:I,R:null,sr:SR,g:1,q:1});m({t:'stems',s:{q:1,n:N}});m({t:'chunk',start:0,s:[{l:z,r:z},{l:z,r:z},{l:I,r:I}]});
 m({t:'c',c:{rate:1.05,klock:true,key:2,sg:{v:0,d:1,b:1,o:1}}});m({t:'v',k:'playing',v:true,ver:1});let pk=0;const l=new Float32Array(128),r=new Float32Array(128);for(let o=0;o<SR*8;o+=128){d.process([],[[l,r]]);if(o>SR)for(const v of l)pk=Math.max(pk,Math.abs(v))}
 const ok=pk<0.002;if(!ok)bad++;console.log(`${ok?'PASS':'FAIL'} stems stay lined up with the key lock (left over: ${pk.toFixed(4)})`)}
console.log(bad?'KEY LOCK TEST FAILED':'KEY LOCK TEST PASSED');process.exit(bad?1:0);
