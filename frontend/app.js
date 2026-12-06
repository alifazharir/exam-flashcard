'use strict';
const el = id => document.getElementById(id);
const offline = location.protocol === 'file:';
let decks = [], active = null, startedAt = null, routeVersion = 0;
let writing = null, dirty = false, keysDirty = false, conflict = false, importBusy = false;
let importType = 'pdf', offlineDecks = new Map();
const sample = {id:'sample', title:'CF2 · Agustus 2025', source:'sample', total:30, reviewed:0};
const dateFormat = new Intl.DateTimeFormat('id-ID',{day:'numeric',month:'short',year:'numeric'});

function message(id, value, error=false) {
  el(id).textContent = value;
  el(id).classList.toggle('error', error);
}
async function api(path, options={}) {
  let response;
  try { response = await fetch(path, {cache:'no-store', ...options}); }
  catch { throw new Error('Server lokal tidak terhubung. Jalankan mulai.bat lalu coba lagi.'); }
  const body = await response.json();
  if (!response.ok) {
    const error = new Error(body.error || 'Permintaan gagal.');
    error.status = response.status;
    throw error;
  }
  return body;
}
function button(label, callback) {
  const b = document.createElement('button');
  b.type = 'button'; b.textContent = label; b.onclick = callback;
  return b;
}
function current() {return active.questions[active.progress.order[active.progress.position]];}
function elapsed() {
  return active ? Math.floor(active.progress.elapsed + (startedAt === null ? 0 : performance.now() - startedAt)) : 0;
}
function clock() {
  const ms = elapsed(), two = n => String(n).padStart(2,'0');
  el('timerValue').textContent = two(Math.floor(ms/60000))+':'+two(Math.floor(ms/1000)%60)+'.'+Math.floor(ms/100)%10;
}
function pauseTimer() {if (active) active.progress.elapsed = elapsed(); startedAt = null;}
function resumeTimer() {
  if (active && !active.progress.revealed && !document.hidden && startedAt === null) startedAt = performance.now();
}
function snapshot() {return {...active.progress, elapsed:elapsed()};}
function scheduleSave(withKeys=false) {
  if (!active || conflict) return Promise.resolve(false);
  if (active.reviewId) return Promise.resolve(true);
  dirty = true; keysDirty ||= withKeys;
  if (offline) {
    dirty = keysDirty = false;
    message('sync','Sesi sementara');
    return Promise.resolve(true);
  }
  if (!writing) writing = drain().finally(()=>{writing=null;});
  return writing;
}
async function drain() {
  while (dirty && active) {
    const deck = active, withKeys = keysDirty;
    dirty = keysDirty = false;
    const payload = {progress:snapshot(), revision:deck.revision};
    if (withKeys) payload.keys = deck.questions.map(q=>q.key);
    message('sync','Menyimpan…');
    try {
      const saved = await api('/api/decks/'+deck.id+'/progress', {
        method:'POST',keepalive:true, headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)
      });
      deck.revision = saved.revision;
    } catch (e) {
      dirty = true; keysDirty ||= withKeys; conflict = e.status === 409;
      message('sync',e.message,true);
      el('sync').append(button(conflict?'Muat ulang':'Coba lagi',()=>conflict?location.reload():scheduleSave()));
      return false;
    }
  }
  message('sync','Progres tersimpan');
  return true;
}
function renderStudy() {
  const p = active.progress, q = current(), size = active.questions.length;
  el('setTitle').textContent = active.title;
  el('counter').textContent = 'Kartu '+(p.position+1)+' / '+size;
  el('pageLabel').textContent = 'Soal '+q.number+(q.page?' · Halaman '+q.page:'');
  showQuestionImage(el('questionImg'),q);
  el('questionImg').alt = 'Soal nomor '+q.number+' beserta pilihan jawabannya';
  el('answerBox').hidden = !p.revealed;
  el('answerLetter').textContent = q.key || 'Belum diisi';
  el('reviewAnswer').hidden = !active.reviewId || !p.revealed;
  if (active.reviewId && p.revealed) {
    const answer = active.examAnswers[p.order[p.position]];
    const verdict = !q.key ? 'Tidak dinilai' : !answer ? 'Kosong' : answer===q.key ? 'Benar' : 'Salah';
    el('reviewAnswer').textContent = 'Jawabanmu: '+(answer||'—')+' · '+verdict;
  }
  const lastAction = active.reviewId ? 'Kembali ke hasil' : 'Kembali ke koleksi';
  el('revealBtn').textContent = !p.revealed?'Lihat jawaban':p.position===size-1?lastAction:'Soal berikutnya';
  el('prevBtn').disabled = p.position===0;
  el('nextBtn').disabled = p.position===size-1;
  el('shuffle').checked = p.shuffled;
  el('seenLabel').textContent = p.seen.length+' dari '+size+' soal';
  el('progress').max=size; el('progress').value=p.seen.length;
  el('matched').textContent = active.questions.filter(q=>q.key).length+' kunci terisi';
  clock();
}
function newCard(pos) {
  const p = active.progress;
  p.position=pos; p.revealed=false; p.elapsed=0; startedAt=null;
  resumeTimer(); renderStudy(); scheduleSave();
  el('copyStatus').textContent=''; el('downloadBtn').hidden=true;
  document.querySelector('.paper').scrollTop=0;
}
function jump(delta) {
  if (!active || conflict) return;
  const next=active.progress.position+delta;
  if (next>=0 && next<active.questions.length) newCard(next);
}
function reveal() {
  if (!active || conflict) return;
  const p=active.progress;
  if (p.revealed) {
    if (p.position===active.questions.length-1) location.hash=active.reviewId?'tryout/'+active.reviewId:'koleksi';
    else jump(1);
  } else {
    pauseTimer(); p.revealed=true;
    const index=p.order[p.position];
    if (!p.seen.includes(index)) p.seen.push(index);
    renderStudy(); scheduleSave();
  }
}
function reorder(shuffled) {
  const p=active.progress;
  p.shuffled=shuffled; p.order=active.questions.map((_,i)=>i);
  if (shuffled) {
    for (let i=p.order.length-1;i>0;i--) {
      const j=Math.floor(Math.random()*(i+1));
      [p.order[i],p.order[j]]=[p.order[j],p.order[i]];
    }
  }
  newCard(0);
}
function blankProgress(n) {return {order:Array.from({length:n},(_,i)=>i),seen:[],position:0,shuffled:false,revealed:false,elapsed:0};}
function offlineSet(id,title,source,questions) {
  if (!offlineDecks.has(id)) offlineDecks.set(id,{id,title,source,questions,progress:blankProgress(questions.length)});
  return offlineDecks.get(id);
}
async function sampleId() {
  if (!offline) return (await api('/api/sample',{method:'POST'})).id;
  if (!window.sampleQuestions) await new Promise((resolve,reject)=>{
    const script=document.createElement('script'); script.src='frontend/sample.js';script.onload=resolve;
    script.onerror=()=>reject(new Error('File soal contoh tidak ditemukan.'));document.head.append(script);
  });
  offlineSet('sample',sample.title,'sample',window.sampleQuestions);
  return 'sample';
}
async function startSample() {
  try {location.hash='paket/'+await sampleId();}
  catch(e){message('loadStatus',e.message,true);el('koleksi').scrollIntoView();}
}
async function refreshLibrary() {
  decks = offline ? Array.from(offlineDecks.values(),d=>({...d,total:d.questions.length,reviewed:d.progress.seen.length})) : await api('/api/decks');
  const uploads=decks.filter(d=>d.source!=='sample');
  el('nDecks').textContent=uploads.length;
  el('nCards').textContent=uploads.reduce((n,d)=>n+d.total,0);
  el('nSeen').textContent=decks.reduce((n,d)=>n+d.reviewed,0);
  renderLibrary();
}
function renderLibrary() {
  const entries=decks.some(d=>d.source==='sample')?decks:[...decks,sample];
  const list=el('deckList');list.replaceChildren();
  for (const d of entries) {
    const isSample=d.source==='sample', filter=el('filter').value;
    if ((filter==='sample'&&!isSample)||(filter==='upload'&&isSample)) continue;
    const row=document.createElement('article');row.className='deck';
    row.innerHTML='<div class="cover"><svg aria-hidden="true"><use href="#book"/></svg></div><div class="deck-info"><span class="kind"></span><h3></h3><small></small></div><div class="deck-progress"><small></small><progress></progress></div>';
    row.querySelector('.kind').textContent=isSample?'PAKET CONTOH':d.source==='pdf'?'UNGGAHAN PDF':'PAKET JSON';
    row.querySelector('h3').textContent=d.title;
    row.querySelector('.deck-info small').textContent=d.total+' soal'+(d.created&&!isSample?' · Diunggah '+dateFormat.format(new Date(d.created)):'');
    row.querySelector('.deck-progress small').textContent=d.reviewed+' / '+d.total+' dipelajari';
    const bar=row.querySelector('progress');bar.max=d.total;bar.value=d.reviewed;bar.setAttribute('aria-label','Progres '+d.title);
    row.append(button('Buka paket',()=>d.id==='sample'?startSample():location.hash='paket/'+d.id)); list.append(row);
  }
  if (!list.children.length) {
    const p=document.createElement('p');p.className='empty';p.textContent='Belum ada unggahan. Tambahkan PDF soal dan kunci untuk memulai koleksimu.';
    list.append(p,button('Unggah soal',openImport));
  }
}
function showPanel(id) {
  for (const panel of ['home','study','modeChoice','tryoutSetup','examView','resultView']) {
    el(panel).hidden = panel !== id;
  }
}
function enterFlashcards(deck) {
  active=deck;
  conflict=dirty=keysDirty=false;
  el('studyType').textContent=deck.reviewId?'REVIEW TRYOUT':'SESI FLASHCARD';
  el('flashcardControls').hidden=!!deck.reviewId;
  el('back').textContent=deck.reviewId?'‹   Kembali ke hasil':'‹   Kembali ke koleksi';
  el('copyStatus').textContent='';el('downloadBtn').hidden=true;
  message('sync',deck.reviewId?'Nilai akhir '+scoreText(deck.score)+'/100':offline?'Sesi sementara':'Progres tersimpan');
  showPanel('study');resumeTimer();renderStudy();
}
async function route() {
  const version=++routeVersion, hash=location.hash.slice(1);
  if (active) {
    pauseTimer();
    if (!(await scheduleSave())) {history.replaceState(null,'','#latihan/'+active.id);return;}
    if (version!==routeVersion) return;
    active=null;
  }
  releaseExamView();
  document.querySelectorAll('dialog[open]').forEach(dialog=>dialog.close());
  const [page,id] = hash.split('/');
  showPanel(null);
  el('pageStatus').textContent='Memuat…';el('pageStatus').hidden=false;
  message('loadStatus',offline?'Mode contoh. Jalankan mulai.bat untuk menyimpan riwayat dan progres.':'');
  try {
    if (page==='latihan' && id) {
      const deck=offline?offlineDecks.get(id):await api('/api/decks/'+encodeURIComponent(id));
      if (!deck) throw new Error('Paket tidak tersedia. Kembali ke koleksi.');
      if(version!==routeVersion)return;
      enterFlashcards(deck);
    } else if (['paket','atur-tryout'].includes(page) && id) {
      const [info,templates] = await Promise.all([
        modeInfo(id,page==='atur-tryout'), page==='atur-tryout'&&!offline ? api('/api/templates') : Promise.resolve([])
      ]);
      if(version!==routeVersion)return;
      if (page==='paket' || offline) renderMode(info);
      else if (info.active) {location.replace('#tryout/'+info.active.id);return;}
      else renderSetup(info,templates);
    } else if (['tryout','review'].includes(page) && id && !offline) {
      const attempt=await api('/api/tryouts/'+encodeURIComponent(id));
      if(version!==routeVersion)return;
      if (page==='review' && attempt.finished!==null) enterFlashcards(reviewDeck(attempt));
      else if (page==='review') {location.replace('#tryout/'+attempt.id);return;}
      else openExamSession(attempt);
    } else {
      await refreshLibrary();
      if (version!==routeVersion)return;
      showPanel('home');
    }
    el('pageStatus').hidden=true;
    if (hash==='koleksi') el('koleksi').scrollIntoView();
    else window.scrollTo({top:0,behavior:'instant'});
  } catch(e) {
    if(version!==routeVersion)return;
    showPanel('home');el('pageStatus').hidden=true;message('loadStatus',e.message,true);
    el('loadStatus').append(button('Coba lagi',route));
    renderLibrary();el('koleksi').scrollIntoView();
  }
  const isHome = !el('home').hidden && hash!=='koleksi';
  el('navHome').classList.toggle('active',isHome);
  el('navLibrary').classList.toggle('active',!isHome);
}
function setImportType(type) {
  importType=type;const pdf=type==='pdf';
  el('pdfFields').hidden=!pdf;el('jsonFields').hidden=pdf;
  el('soal').required=el('kunci').required=pdf;el('package').required=!pdf;
  el('pdfTab').setAttribute('aria-pressed',pdf);el('jsonTab').setAttribute('aria-pressed',!pdf);
  message('importStatus','');
}
function openImport() {
  el('importForm').reset();setImportType(offline?'json':'pdf');el('importDialog').showModal();
}
async function importSet(event) {
  event.preventDefault();if (importBusy)return;
  const pdf=importType==='pdf';
  const files=pdf?[el('soal').files[0],el('kunci').files[0]]:[el('package').files[0]];
  if (files.some(f=>!f)) return;
  if (files.reduce((n,f)=>n+f.size,0)>35*1024*1024) return message('importStatus','Maksimum 35 MB per unggahan.',true);
  if (offline && pdf) return message('importStatus','Jalankan mulai.bat untuk membaca pasangan PDF.',true);
  const buttons=el('importDialog').querySelectorAll('button,input');
  buttons.forEach(b=>b.disabled=true);importBusy=true;
  message('importStatus',pdf?'Membaca soal dan mencocokkan kunci…':'Membaca paket latihan…');
  try {
    let result;
    if(pdf) {
      const form=new FormData();form.append('soal',files[0]);form.append('kunci',files[1]);
      result=await api('/api/import',{method:'POST',body:form});
    } else if(offline) {
      const data=JSON.parse(await files[0].text());
      if (!['pai-flashcard-v1','exam-flashcard-v1'].includes(data.format)||!Array.isArray(data.questions)||!data.questions.length||
          data.questions.some(q=>!q||!/^data:image\/(jpeg|png);base64,/.test(q.image))) throw new Error('Paket JSON tidak valid.');
      result=offlineSet(crypto.randomUUID(),String(data.title||files[0].name),'json',data.questions);
    } else {
      result=await api('/api/packages',{method:'POST',headers:{'Content-Type':'application/json'},body:files[0]});
    }
    el('importDialog').close();location.hash='paket/'+result.id;
  } catch(e) {message('importStatus',e.message,true);}
  finally {importBusy=false;buttons.forEach(b=>b.disabled=false);}
}
function openKeys() {
  const rows=el('keyRows');rows.replaceChildren();
  for (const q of active.questions) {
    const row=rows.insertRow();row.insertCell().textContent=q.number;row.insertCell().textContent=q.page||'–';
    const select=document.createElement('select');select.setAttribute('aria-label','Kunci soal '+q.number);
    for(const key of ['',...'ABCDE']) select.add(new Option(key||'Belum ada',key));
    select.value=q.key;row.insertCell().append(select);
  }
  el('keysDialog').showModal();
}
function exportSet() {
  const blob=new Blob([JSON.stringify({format:'exam-flashcard-v1',title:active.title,questions:active.questions})],{type:'application/json'});
  const link=document.createElement('a');link.href=URL.createObjectURL(blob);link.download='Exam Flashcard - '+active.title.replace(/[^\p{L}\p{N} -]/gu,'_')+'.json';
  link.click();setTimeout(()=>URL.revokeObjectURL(link.href),3000);
}
el('uploadMain').onclick=openImport;el('trySample').onclick=startSample;
el('back').onclick=()=>location.hash=active?.reviewId?'tryout/'+active.reviewId:'koleksi';
el('filter').onchange=renderLibrary;el('pdfTab').onclick=()=>setImportType('pdf');el('jsonTab').onclick=()=>setImportType('json');
el('importForm').onsubmit=importSet;el('importDialog').oncancel=e=>{if(importBusy)e.preventDefault();};
document.querySelectorAll('[data-close]').forEach(b=>b.onclick=()=>b.closest('dialog').close());
el('revealBtn').onclick=reveal;el('prevBtn').onclick=()=>jump(-1);el('nextBtn').onclick=()=>jump(1);
el('shuffle').onchange=()=>reorder(el('shuffle').checked);el('editKeys').onclick=openKeys;
el('saveKeys').onclick=()=>{
  el('keyRows').querySelectorAll('select').forEach((s,i)=>active.questions[i].key=s.value);
  el('keysDialog').close();renderStudy();scheduleSave(true);
};
el('restart').onclick=()=>el('restartDialog').showModal();
el('confirmRestart').onclick=()=>{active.progress.seen=[];el('restartDialog').close();reorder(active.progress.shuffled);};
el('copyBtn').onclick=copyQuestionImage;el('downloadBtn').onclick=downloadQuestionImage;el('fullscreenBtn').onclick=toggleFullscreen;
document.addEventListener('fullscreenchange',updateFullscreenButton);el('export').onclick=exportSet;
document.addEventListener('keydown',e=>{
  if(!active||document.querySelector('dialog[open]')||e.altKey||e.ctrlKey||e.metaKey||e.repeat||e.target.matches('input,select,textarea'))return;
  if(e.code==='Space'&&e.target.matches('button,a'))return;
  const actions={Space:reveal,ArrowLeft:()=>jump(-1),ArrowRight:()=>jump(1),KeyF:toggleFullscreen,KeyR:()=>el('restartDialog').showModal()};
  if(actions[e.code] && !(active.reviewId && e.code==='KeyR')){e.preventDefault();actions[e.code]();}
});
document.addEventListener('visibilitychange',()=>{if(!active)return;if(document.hidden){pauseTimer();scheduleSave();}else resumeTimer();});
window.addEventListener('pagehide',()=>{if(active&&startedAt!==null){pauseTimer();scheduleSave();}});
window.addEventListener('pageshow',resumeTimer);
window.addEventListener('hashchange',route);
setInterval(()=>{if(active&&startedAt!==null)clock();},100);
setInterval(()=>{if(active&&startedAt!==null&&!conflict)scheduleSave();},10000);
if(offline)el('mode').textContent='Mode contoh';
document.addEventListener('DOMContentLoaded',route);

