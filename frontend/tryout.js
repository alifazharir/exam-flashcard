'use strict';

const examDate = new Intl.DateTimeFormat('id-ID', {dateStyle:'medium', timeStyle:'short'});
const scoreFormat = new Intl.NumberFormat('id-ID', {maximumFractionDigits:2});
let setupContext = null;
let examSession = null;

function scoreText(value) {
  return value == null ? '—' : scoreFormat.format(value);
}

function durationText(minutes) {
  if (minutes === null) return 'Tanpa timer';
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return [hours && hours+' jam', rest && rest+' menit'].filter(Boolean).join(' ');
}

function postJson(path, body, keepalive=false) {
  return api(path, {method:'POST', headers:{'Content-Type':'application/json'},
    body:JSON.stringify(body), keepalive});
}

async function modeInfo(id, setup) {
  if (!offline) return api('/api/decks/'+encodeURIComponent(id)+(setup?'/setup':'/modes'));
  const deck = offlineDecks.get(id);
  if (!deck) throw new Error('Buka kembali contoh atau impor paket JSON untuk memulai sesi sementara.');
  return {id, title:deck.title, total:deck.questions.length, reviewed:deck.progress.seen.length, history:[], active:null};
}

function renderMode(deck) {
  el('modeTitle').textContent = deck.title;
  el('modeMeta').textContent = deck.total+' soal';
  el('chooseFlashcard').href = '#latihan/'+deck.id;
  el('flashcardAction').textContent = deck.reviewed ? 'Lanjutkan flashcard' : 'Buka flashcard';
  const choice = el('chooseTryout');
  choice.setAttribute('aria-disabled', String(offline));
  if (offline) {
    choice.removeAttribute('href');
    el('tryoutDescription').textContent = 'Jalankan mulai.bat agar jawaban dan nilai bisa disimpan.';
    el('tryoutAction').textContent = 'Memerlukan server lokal';
  } else {
    choice.href = deck.active ? '#tryout/'+deck.active.id : '#atur-tryout/'+deck.id;
    el('tryoutDescription').textContent = deck.active
      ? deck.active.answered+' dari '+deck.total+' soal sudah dijawab. Lanjutkan sesi yang sedang berjalan.'
      : 'Kerjakan soal dengan durasi pilihanmu. Nilai dan kunci tampil setelah ujian selesai.';
    el('tryoutAction').textContent = deck.active ? 'Lanjutkan tryout' : 'Atur tryout';
  }
  const history = el('examHistory');
  history.replaceChildren();
  for (const item of deck.history) {
    const row = document.createElement('li');
    const details = document.createElement('div');
    const date = document.createElement('strong');
    date.textContent = examDate.format(new Date(item.finished));
    const config = document.createElement('small');
    config.textContent = [item.templateName, durationText(item.minutes),
      item.reason==='expired' ? 'Waktu habis' : 'Dikumpulkan'].filter(Boolean).join(' · ');
    details.append(date, config);
    const score = document.createElement('strong');
    score.className = 'history-score';
    score.textContent = scoreText(item.score)+'/100';
    const link = document.createElement('a');
    link.href = '#tryout/'+item.id;
    link.textContent = 'Lihat hasil';
    row.append(details, score, link);
    history.append(row);
  }
  el('historySection').hidden = !deck.history.length;
  showPanel('modeChoice');
}

function renderSetup(deck, templates) {
  setupContext = {deck, templates, busy:false};
  el('setupBack').href = '#paket/'+deck.id;
  el('setupDeck').textContent = deck.title+' · '+deck.total+' soal';
  el('gradingHint').hidden = deck.gradable===deck.total;
  el('gradingHint').textContent = deck.gradable ? deck.gradable+' dari '+deck.total+' soal memiliki kunci dan akan dinilai.'
    : 'Isi kunci jawaban melalui mode Flashcard untuk memulai tryout.';
  el('setupForm').reset();
  el('templateEditor').open = false;
  templateOptions('');
  updateDuration();
  updateTemplateButton();
  message('setupStatus','');
  lockSetup(false);
  showPanel('tryoutSetup');
}

function templateOptions(selected) {
  const select = el('templateSelect');
  select.replaceChildren(new Option('Atur sendiri', ''));
  for (const t of setupContext.templates) {
    select.add(new Option(t.name+' · '+durationText(t.minutes), t.id));
  }
  select.value = selected;
}

function updateDuration() {
  const untimed = el('noTimer').checked;
  el('minutesField').hidden = untimed;
  el('examMinutes').disabled = untimed;
  el('timerHint').textContent = untimed ? 'Kumpulkan jawaban saat kamu selesai.'
    : 'Saat waktu habis, jawaban yang tersimpan otomatis dinilai.';
  const n = el('examMinutes').valueAsNumber;
  el('durationHint').textContent = Number.isInteger(n) && n>=60 && n<=1440 ? '('+durationText(n)+')' : '';
}

function updateTemplateButton() {
  const name = el('templateName').value.trim().toLocaleLowerCase('id');
  const exists = setupContext?.templates.some(t=>t.name.toLocaleLowerCase('id')===name);
  el('saveTemplate').textContent = exists ? 'Perbarui template' : 'Simpan template';
}

function lockSetup(locked) {
  for (const control of el('setupForm').querySelectorAll('input,select,button')) control.disabled = locked;
  if (!locked) updateDuration();
  el('startExam').disabled = locked || setupContext.deck.gradable===0;
}

function readMinutes() {
  return el('noTimer').checked ? null : el('examMinutes').valueAsNumber;
}

async function saveExamTemplate() {
  const ctx = setupContext;
  if (!ctx || ctx.busy || !el('setupForm').reportValidity()) return;
  const name = el('templateName').value.trim();
  if (!name) {
    message('setupStatus','Beri nama template agar bisa dipilih lagi.',true);
    el('templateName').focus();
    return;
  }
  const minutes = readMinutes();
  ctx.busy = true;
  lockSetup(true);
  try {
    const saved = await postJson('/api/templates',{name,minutes});
    if (ctx !== setupContext) return;
    ctx.templates = [...ctx.templates.filter(t=>t.id!==saved.id),saved].sort((a,b)=>a.name.localeCompare(b.name,'id'));
    templateOptions(saved.id);
    updateTemplateButton();
    el('templateEditor').open = false;
    message('setupStatus','Template “'+saved.name+'” tersimpan.');
  } catch(e) {
    if (ctx === setupContext) message('setupStatus',e.message,true);
  } finally {
    ctx.busy = false;
    if (ctx === setupContext) lockSetup(false);
  }
}

async function beginExam(event) {
  event.preventDefault();
  const ctx = setupContext;
  if (!ctx || ctx.busy || !el('setupForm').reportValidity()) return;
  const config = {minutes:readMinutes(), templateId:el('templateSelect').value || null};
  ctx.busy = true;
  lockSetup(true);
  message('setupStatus','Membuka lembar soal…');
  try {
    const created = await postJson('/api/decks/'+ctx.deck.id+'/tryouts',config);
    if (ctx === setupContext) location.replace('#tryout/'+created.id);
  } catch(e) {
    if (ctx === setupContext) message('setupStatus',e.message,true);
  } finally {
    ctx.busy = false;
    if (ctx === setupContext) lockSetup(false);
  }
}

el('templateSelect').addEventListener('change',()=>{
  const template = setupContext.templates.find(t=>t.id===el('templateSelect').value);
  if (template) {
    el('noTimer').checked = template.minutes===null;
    if (template.minutes!==null) el('examMinutes').value = template.minutes;
  }
  el('templateName').value = template?.name || '';
  updateDuration();
  updateTemplateButton();
  message('setupStatus','');
});
function manualDuration() {
  el('templateSelect').value = '';
  updateDuration();
  message('setupStatus','');
}
el('noTimer').addEventListener('change',manualDuration);
el('examMinutes').addEventListener('input',manualDuration);
el('templateName').addEventListener('input',updateTemplateButton);
el('templateName').addEventListener('keydown',event=>{
  if (event.key==='Enter') {event.preventDefault();saveExamTemplate();}
});
el('saveTemplate').onclick = saveExamTemplate;
el('setupForm').onsubmit = beginExam;

function releaseExamView() {
  setupContext = null;
  examSession = null;
}

// Keep a small, unacknowledged edit across a mobile reload. The server owns the deadline and revisions.
function storeDraft(s, draft) {
  s.pending = draft;
  try {
    const key = 'exam-pending-'+s.id;
    if (draft) sessionStorage.setItem(key, JSON.stringify(draft));
    else sessionStorage.removeItem(key);
  } catch { /* Storage is optional; saves still go directly to the server. */ }
}

function loadDraft(s) {
  try {
    const draft = JSON.parse(sessionStorage.getItem('exam-pending-'+s.id));
    if (draft && draft.revision===s.revision && Number.isInteger(draft.position) &&
        draft.position>=0 && draft.position<s.questions.length &&
        Array.isArray(draft.answers) && draft.answers.length===s.questions.length &&
        draft.answers.every(a=>['','A','B','C','D','E'].includes(a))) return draft;
  } catch { /* A private tab can disable session storage. */ }
  return null;
}

function openExamSession(data) {
  const s = {...data, offset:data.serverNow-Date.now(), pending:null, busy:false,
    error:'', retry:null, nextCheck:0};
  examSession = s;
  if (s.finished!==null) {
    storeDraft(s,null);
    renderResult(s);
    return;
  }
  storeDraft(s,loadDraft(s));
  el('examTitle').textContent = s.title;
  el('examBack').href = '#paket/'+s.deckId;
  el('examNumbers').replaceChildren();
  el('examView').querySelector('.question-map').open = false;
  for (const [index,q] of s.questions.entries()) {
    const b = button(String(q.number),()=>toExamQuestion(index));
    b.setAttribute('aria-label','Soal '+q.number);
    el('examNumbers').append(b);
  }
  showPanel('examView');
  renderExam(s);
  if (s.pending) exchange(s,'answers');
  else if (s.deadline!==null) exchange(s,'state');
}

function secondsLeft(s) {
  return Math.max(0, Math.ceil((s.deadline - (Date.now()+s.offset)) / 1000));
}

function expired(s) {
  return s.deadline!==null && secondsLeft(s)===0;
}

function examClock(s) {
  const clock = el('examClock');
  el('clockLabel').hidden = s.deadline===null;
  if (s.deadline===null) {
    clock.textContent = 'Tanpa timer';
    clock.classList.remove('urgent');
    return;
  }
  const seconds = secondsLeft(s);
  const two = n=>String(n).padStart(2,'0');
  clock.textContent = two(Math.floor(seconds/3600))+':'+two(Math.floor(seconds/60)%60)+':'+two(seconds%60);
  clock.classList.toggle('urgent',seconds<=60);
}

function renderExam(s) {
  const display = s.pending || s;
  const {position, answers} = display;
  const total = s.questions.length;
  const q = s.questions[position];
  const count = answers.filter(Boolean).length;
  const locked = s.busy || !!s.pending || expired(s);
  el('examCounter').textContent = 'Soal '+(position+1)+' dari '+total;
  el('examPage').textContent = 'Nomor '+q.number+(q.page?' · Halaman '+q.page:'');
  const img = el('examImg');
  showQuestionImage(img,q);
  img.alt = 'Soal nomor '+q.number+' beserta pilihan jawabannya';
  for (const input of el('answerLetters').querySelectorAll('input')) {
    input.checked = input.value===answers[position];
  }
  el('answerChoices').disabled = locked;
  el('clearChoice').disabled = locked || !answers[position];
  el('examPrev').disabled = locked || position===0;
  el('examNext').disabled = locked;
  el('examNext').textContent = position===total-1 ? 'Akhiri tryout' : 'Berikutnya';
  el('finishExam').disabled = locked;
  el('answeredCount').textContent = count+' dari '+total+' terjawab';
  el('answeredBar').value = count/total;
  for (const [i,b] of Array.from(el('examNumbers').children).entries()) {
    b.classList.toggle('answered',!!answers[i]);
    b.setAttribute('aria-current',String(i===position));
    b.setAttribute('aria-label','Soal '+s.questions[i].number+', '+(answers[i]?'terjawab':'kosong'));
    b.disabled = locked;
  }
  const settled = count ? 'Jawaban tersimpan' : 'Belum ada jawaban';
  message('examSync', s.error || (expired(s) ? 'Waktu habis. Memuat nilai…' :
    s.busy ? 'Menyimpan…' : s.pending ? 'Menunggu penyimpanan…' : settled), !!s.error);
  el('retryExam').hidden = !s.retry || s.busy;
  examClock(s);
}

function editExam(position, answer) {
  const s = examSession;
  if (!s || s.finished!==null || s.busy || s.pending || expired(s)) return;
  const answers = [...s.answers];
  if (answer!==undefined) answers[position]=answer;
  storeDraft(s,{revision:s.revision, answers, position});
  exchange(s,'answers');
}

function toExamQuestion(index) {
  const s = examSession;
  if (!s || !s.questions[index]) return;
  editExam(index);
  if (window.matchMedia('(max-width: 760px)').matches) {
    el('examView').querySelector('.question-map').open=false;
    el('examView').scrollIntoView({behavior:'instant'});
  }
}

function confirmExamEnd() {
  const s = examSession;
  if (!s || s.busy || s.pending || expired(s)) return;
  const answered = s.answers.filter(Boolean).length;
  const empty = s.answers.length - answered;
  el('finishText').textContent = empty
    ? answered+' dari '+s.answers.length+' soal sudah dijawab. '+empty+' soal masih kosong. Kumpulkan untuk melihat nilai akhir.'
    : 'Semua '+answered+' soal sudah dijawab. Kumpulkan untuk melihat nilai akhir.';
  el('finishDialog').showModal();
}

async function exchange(s, requested) {
  if (s!==examSession || s.busy || s.finished!==null) return;
  const action = expired(s) ? 'state' : requested;
  const path = '/api/tryouts/'+s.id+'/';
  s.busy = true;
  s.error = '';
  s.retry = null;
  renderExam(s);
  try {
    let response;
    try {
      if (action==='state') response=await api(path+'state');
      else response=await postJson(path+action,action==='finish'?{revision:s.revision}:s.pending,true);
    } catch(e) {
      if (e.status!==409) throw e;
      response=await api(path+'state');
      if (s!==examSession) return;
      storeDraft(s,null);
      s.error='Perubahan dari tab lain sudah dimuat. Periksa jawaban sebelum melanjutkan.';
    }
    if (s!==examSession) return;
    Object.assign(s,response);
    s.offset = response.serverNow-Date.now();
    if (action==='answers' || s.finished!==null) storeDraft(s,null);
    else if (action==='state' && s.pending) {
      if (s.pending.revision!==s.revision) storeDraft(s,null);
      else queueMicrotask(()=>exchange(s,'answers'));
    }
    if (s.finished!==null) {
      for (const dialog of [el('finishDialog'),el('zoomDialog')]) if(dialog.open)dialog.close();
      renderResult(s);
      window.scrollTo({top:0,behavior:'instant'});
    }
  } catch(e) {
    if (s!==examSession) return;
    s.error = (action==='answers'?'Penyimpanan jawaban belum terkonfirmasi. ':'')+e.message;
    s.retry = action;
    s.nextCheck = Date.now()+5000;
  } finally {
    s.busy=false;
    if (s===examSession && s.finished===null) renderExam(s);
  }
}

function renderResult(s) {
  const result = s.result;
  el('resultBack').href = '#paket/'+s.deckId;
  el('resultTitle').textContent = s.title;
  el('resultMeta').textContent = [examDate.format(new Date(s.finished)),s.templateName,durationText(s.minutes)].filter(Boolean).join(' · ');
  el('resultHeading').textContent = s.reason==='expired' ? 'Waktu ujian habis' : 'Tryout selesai';
  el('resultSummary').textContent = result.correct+' dari '+result.graded+' soal yang dinilai dijawab benar.';
  el('finalScore').textContent = scoreText(result.score);
  el('correctCount').textContent = result.correct;
  el('wrongCount').textContent = result.wrong;
  el('blankCount').textContent = result.blank;
  el('excludedNotice').hidden = !result.excluded;
  el('excludedNotice').textContent = result.excluded+' soal tanpa kunci dikecualikan dari perhitungan.';
  el('startReview').href = '#review/'+s.id;
  showPanel('resultView');
}

function reviewDeck(s) {
  return {id:s.deckId, reviewId:s.id, title:s.title, score:s.result.score, examAnswers:s.answers,
    questions:s.questions.map((q,i)=>({...q,key:s.keys[i]})), progress:blankProgress(s.questions.length)};
}

for (const letter of 'ABCDE') {
  const input = document.createElement('input');
  input.type='radio';input.name='examAnswer';input.value=letter;
  input.setAttribute('aria-label','Jawaban '+letter);
  input.onchange=()=>{if(input.checked && examSession)editExam(examSession.position,letter);};
  const label=document.createElement('label'), text=document.createElement('span');
  text.textContent=letter;label.append(input,text);el('answerLetters').append(label);
}
el('clearChoice').onclick = ()=>editExam(examSession.position,'');
el('examPrev').onclick = ()=>toExamQuestion(examSession.position-1);
el('examNext').onclick = ()=>{
  if(examSession.position===examSession.questions.length-1)confirmExamEnd();
  else toExamQuestion(examSession.position+1);
};
el('finishExam').onclick = confirmExamEnd;
el('confirmFinish').onclick = ()=>{
  el('finishDialog').close();
  if (examSession) exchange(examSession,'finish');
};
function resyncExam() {
  const s = examSession;
  if (s && !s.busy && s.finished===null) exchange(s,s.retry || (s.pending?'answers':'state'));
}
el('retryExam').onclick = resyncExam;
window.addEventListener('online',resyncExam);
window.addEventListener('pageshow',e=>{if(e.persisted)resyncExam();});
document.addEventListener('visibilitychange',()=>{if(!document.hidden)resyncExam();});
setInterval(()=>{
  const s = examSession;
  if (!s || s.finished!==null || s.deadline===null) return;
  examClock(s);
  if (expired(s) && !s.busy && Date.now()>=s.nextCheck) {
    s.nextCheck=Date.now()+5000;
    exchange(s,'state');
  }
}, 400);

function zoomQuestion(image) {
  if (!image.getAttribute('src')) return;
  el('zoomImage').src = image.src;
  el('zoomImage').alt = image.alt;
  el('zoomTitle').textContent = image.alt.split(' beserta')[0];
  el('zoomDialog').showModal();
  const pane=el('zoomDialog').querySelector('.zoom-paper');
  pane.scrollTo(0,0);
}
el('zoomExam').onclick = ()=>zoomQuestion(el('examImg'));
el('zoomStudy').onclick = ()=>zoomQuestion(el('questionImg'));
