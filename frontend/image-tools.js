// A flattened Word review margin has a straight white-to-gray edge down the page.
// Require a repeated edge and check its contents before treating it as a margin.
function commentMargin(pixels, width, height) {
  const votes = new Uint16Array(width);
  const rows = Math.min(80, height);
  const minX = Math.floor(width * .45);
  let bestX = 0;
  for (let row = 0; row < rows; row++) {
    const offset = 4 * width * Math.floor((row + .5) * height / rows);
    const edge = offset + 4 * (width - 1);
    const gray = pixels[edge];
    if (gray < 226 || gray > 247 || Math.abs(gray-pixels[edge+1]) > 2 || Math.abs(gray-pixels[edge+2]) > 2) continue;
    let x = width - 1;
    while (x > minX && Math.abs(pixels[offset+4*x]-gray) <= 3) x--;
    if (x <= minX || x > width * .95) continue;
    const left = offset + 4 * Math.max(0,x-3);
    if (Math.min(pixels[left],pixels[left+1],pixels[left+2]) < 251) continue;
    for (let i=Math.max(0,x-1); i<=Math.min(width-1,x+1); i++) {
      votes[i]++;
      if (votes[i]>votes[bestX]) bestX=i;
    }
  }
  if (votes[bestX] < rows*.68) return width;
  let pink = 0, markings = 0;
  for (let y=0; y<height; y++) {
    for (let x=bestX+4; x<width; x++) {
      const i=4*(y*width+x), r=pixels[i], g=pixels[i+1], b=pixels[i+2];
      if (Math.min(r,g,b)<150 || Math.max(r,g,b)-Math.min(r,g,b)>85) return width;
      if (Math.min(r,g,b)<223) markings++;
      if (r-g>=12 && r-b>=6 && r>225) pink++;
    }
  }
  if (markings && pink < Math.max(5, (width-bestX)*.1)) return width;
  return bestX+1;
}

function questionBounds(pixels,width,height) {
  const end = commentMargin(pixels,width,height);
  let left=end, right=-1, top=height, bottom=-1;
  for (let y=0; y<height; y++) {
    for (let x=0; x<end; x++) {
      const i=4*(y*width+x);
      if (Math.min(pixels[i],pixels[i+1],pixels[i+2])>=248) continue;
      left=Math.min(left,x); right=Math.max(right,x);
      top=Math.min(top,y); bottom=y;
    }
  }
  if (right<left) return null;
  const pad=Math.max(5,Math.min(14,Math.round(width*.012)));
  const x=Math.max(0,left-pad), y=Math.max(0,top-pad);
  return {x,y,width:Math.min(end,right+pad+1)-x,height:Math.min(height,bottom+pad+1)-y};
}

const croppedQuestions = new WeakMap();
const displayedQuestions = new WeakMap();
async function cropQuestion(source) {
  const image = new Image();
  image.src=source;
  await image.decode();
  const w=image.naturalWidth, h=image.naturalHeight;
  if (w*h>16_000_000) return source;
  const canvas=document.createElement('canvas');
  canvas.width=w; canvas.height=h;
  const ctx=canvas.getContext('2d');
  ctx.fillStyle='white'; ctx.fillRect(0,0,w,h); ctx.drawImage(image,0,0);
  const box=questionBounds(ctx.getImageData(0,0,w,h).data,w,h);
  if (!box || (box.width===w && box.height===h)) return source;
  canvas.width=box.width; canvas.height=box.height;
  ctx.drawImage(image,-box.x,-box.y);
  return canvas.toDataURL(source.startsWith('data:image/png')?'image/png':'image/jpeg',.95);
}

function showQuestionImage(image,question) {
  if (displayedQuestions.get(image)===question) return;
  displayedQuestions.set(image,question);
  image.removeAttribute('src');
  if (!croppedQuestions.has(question)) {
    croppedQuestions.set(question,cropQuestion(question.image).catch(()=>question.image));
  }
  croppedQuestions.get(question).then(source=>{
    if (displayedQuestions.get(image)===question) image.src=source;
  });
}

function downloadQuestionImage(){
 const q=current(), source=el('questionImg').getAttribute('src');if(!source)return;
 const extension=source.startsWith('data:image/png')?'png':'jpg';
 const a=document.createElement('a');
 a.href=source;a.download=`Exam_Flashcard_Soal_${String(q.number).padStart(2,'0')}.${extension}`;
 document.body.append(a);a.click();a.remove();
}
// Copy soal benar-benar sebagai gambar PNG, bukan tautan atau teks.
// Clipboard write membutuhkan izin browser dan umumnya berjalan di localhost atau file:// Chrome/Edge.
function setCopyStatus(message,error=false){
 el('copyStatus').textContent=message;
 el('copyStatus').classList.toggle('error',error);
 el('downloadBtn').hidden=!error;
}
async function copyQuestionImage(){
 if(!active || !current()?.image)return;
 const img=el('questionImg');
 if(!img.complete || !img.naturalWidth){
   setCopyStatus('Gambar soal masih dimuat. Coba klik Salin soal sekali lagi.',true);return;
 }
 if(!navigator.clipboard?.write || typeof ClipboardItem==='undefined'){
   setCopyStatus('Browser ini tidak mendukung copy gambar langsung. Pakai Chrome/Edge versi baru, atau unduh gambar soal.',true);return;
 }
 const btn=el('copyBtn');
 const original=btn.innerHTML;
 try{
   // Jalankan write saat gesture klik masih aktif, dengan Promise blob jika diperlukan.
   const canvas=document.createElement('canvas');
   canvas.width=img.naturalWidth;canvas.height=img.naturalHeight;
   const context=canvas.getContext('2d');
   if(!context)throw new Error('Canvas tidak tersedia.');
   context.drawImage(img,0,0);
   const pngBlob=new Promise((resolve,reject)=>canvas.toBlob(blob=>blob?resolve(blob):reject(new Error('Gagal membuat gambar PNG.')),'image/png'));
   btn.disabled=true;btn.textContent='Menyalin...';
   await navigator.clipboard.write([new ClipboardItem({'image/png':pngBlob})]);
   setCopyStatus(`✓ Gambar soal nomor ${current().number} berhasil disalin. Buka AI, lalu tekan Ctrl+V untuk paste.`);
 }catch(error){
   const reason=error?.name==='NotAllowedError'?'Izin clipboard ditolak oleh browser.':'Tidak berhasil menyalin gambar.';
   setCopyStatus(`${reason} Coba Chrome/Edge melalui mulai.bat (localhost), lalu izinkan clipboard.`,true);
 }finally{btn.disabled=false;btn.innerHTML=original;}
}
async function toggleFullscreen(){
 const viewer=el('viewerPanel');
 try{
   if(document.fullscreenElement===viewer)await document.exitFullscreen();
   else if(viewer.requestFullscreen)await viewer.requestFullscreen();
   else setCopyStatus('Browser ini tidak menyediakan fitur fullscreen.',true);
 }catch(error){setCopyStatus('Fullscreen ditolak oleh browser. Coba lagi dengan klik tombol Fullscreen.',true);}
}
function updateFullscreenButton(){
 const enabled=document.fullscreenElement===el('viewerPanel');
 const b=el('fullscreenBtn');
 b.textContent=enabled?'⤢ Keluar Fullscreen':'⛶ Fullscreen';
 b.setAttribute('aria-pressed',String(enabled));
}
