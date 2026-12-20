(() => {
  'use strict';
  const targets = '#orderText, #risktext, #buyerNote, textarea[data-note], #draftreply, #draft, #jmessage, #odraft';
  const icon = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3M9 22h6"/></svg>';
  const wired = new WeakSet();
  let active;

  function attach() {
    if (active && (!active.field.isConnected || active.field.closest('dialog:not([open])'))) {
      active.dismiss();
    }
    for (const field of document.querySelectorAll(targets)) {
      if (wired.has(field) || field.readOnly || field.disabled || field.tagName !== 'TEXTAREA') continue;
      wired.add(field);
      const trigger = document.createElement('button');
      trigger.type = 'button';
      trigger.className = 'flow-voice-start';
      trigger.setAttribute('aria-haspopup', 'dialog');
      trigger.innerHTML = icon + 'Voice typing';
      trigger.onclick = () => openVoice(field);
      const slot = field.id === 'orderText' && field.closest('.composer')?.querySelector('.flow-compose-head');
      if (slot) slot.append(trigger);
      else (field.closest('label') || field).after(trigger);
    }
  }

  // Decode locally, then send only mono speech samples without container metadata.
  async function toWav(blob) {
    if (!blob.size || blob.size > 6*1024*1024) throw Error('Choose a recording under 6 MB.');
    const rate = 16000;
    const audio = new OfflineAudioContext(1, 1, rate);
    let input;
    try { input = await audio.decodeAudioData(await blob.arrayBuffer()); }
    catch { throw Error('Could not read the recording. Try a WAV or MP3 clip.'); }
    if (input.duration > 45.5) throw Error('Choose a recording of 45 seconds or less.');
    if (input.duration < .5) throw Error('That was too short. Please try again.');
    const samples = new Float32Array(Math.min(input.length, rate * 45));
    for (let c = 0; c < input.numberOfChannels; c++) {
      const plane = input.getChannelData(c);
      for (let i = 0; i < samples.length; i++) samples[i] += plane[i] / input.numberOfChannels;
    }
    const data = new ArrayBuffer(44 + samples.length*2);
    const view = new DataView(data);
    const tag = (at, word) => [...word].forEach((c,i) => view.setUint8(at+i, c.charCodeAt(0)));
    const short = (at, n) => view.setUint16(at, n, true);
    const long = (at, n) => view.setUint32(at, n, true);
    tag(0,'RIFF'); long(4, data.byteLength-8); tag(8,'WAVEfmt '); long(16,16);
    short(20,1); short(22,1); long(24,rate); long(28,rate*2); short(32,2); short(34,16);
    tag(36,'data'); long(40,data.byteLength-44);
    let peak = 0;
    samples.forEach((s,i) => {
      peak = Math.max(peak, Math.abs(s));
      view.setInt16(44+2*i, Math.round(Math.max(-1, Math.min(1,s))*32767), true);
    });
    if (peak < .003) throw Error('No sound detected. Check your microphone or choose another clip.');
    return new Blob([data], {type:'audio/wav'});
  }

  function openVoice(field, practiceClip = false) {
    if (active || field.disabled || field.readOnly) return;
    const original = field.value;
    const dialog = document.createElement('dialog');
    dialog.id = 'flow-voice';
    dialog.setAttribute('aria-labelledby','fv-title');
    dialog.innerHTML =
      '<div class="fv-head"><span>'+icon+' Voice typing</span><button type="button" id="fv-cancel">Cancel</button></div>'+
      '<h2 id="fv-title">Speak in your language</h2>'+
      '<p id="fv-privacy">Record up to 45 seconds. Only send clips you have permission to share. Leave out bank details, passwords and personal information.</p>'+
      '<div class="fv-status" aria-live="polite" role="status"></div>'+
      '<div class="fv-audio" hidden><audio controls preload="metadata" aria-label="Your voice clip"></audio></div>'+
      '<div class="fv-choice" hidden><label for="fv-lang">Text to insert</label><select id="fv-lang"><option value="original">As spoken</option><option value="english">Translate to English</option></select>'+
      '<p>Only the audio goes to Google Gemini when you choose Transcribe. Flow keeps no copy of the recording.</p></div>'+
      '<div class="fv-review" hidden><label for="fv-text">Review the draft</label><textarea id="fv-text" rows="5" dir="auto"></textarea>'+
      '<p>Check names, invoice IDs, currencies, amounts and who pays fees. Listen for timing like “by” versus “on” a date.</p></div>'+
      '<div class="fv-buttons"><button type="button" id="fv-record" disabled>Start recording</button>'+
      '<button type="button" id="fv-stop" hidden>Stop recording</button>'+
      '<button type="button" id="fv-file" disabled>Choose audio</button><input type="file" accept="audio/*" hidden>'+
      '<button type="button" id="fv-send" hidden>Transcribe with Gemini</button>'+
      '<button type="button" id="fv-use" hidden>Use text</button>'+
      '<button type="button" id="fv-append" hidden>Add to existing text</button>'+
      '<button type="button" id="fv-again" hidden>Start over</button></div>';
    document.body.append(dialog);
    const get = s => dialog.querySelector(s);
    const audio = get('audio'), lang = get('select'), draft = get('textarea');
    const file = get('input'), record = get('#fv-record'), choose = get('#fv-file');
    const stop = get('#fv-stop'), send = get('#fv-send'), use = get('#fv-use');
    const append = get('#fv-append'), again = get('#fv-again'), status = get('.fv-status');
    if (field.id === 'orderText' || field.id === 'risktext') {
      lang.value = 'english';
      get('.fv-choice label').textContent = 'Order checks work best in English';
    }
    const controller = new AbortController();
    const supported = !!(window.MediaRecorder && navigator.mediaDevices?.getUserMedia);
    let recorder, stream, interval, wav, objectUrl, closed = false;

    function show(state, message, error = false) {
      status.textContent = message;
      status.classList.toggle('fv-error', error);
      get('#fv-privacy').hidden = state === 'review';
      get('.fv-choice').hidden = state !== 'preview';
      get('.fv-audio').hidden = !wav;
      get('.fv-review').hidden = state !== 'review';
      record.hidden = state !== 'ready' || !supported;
      choose.hidden = state !== 'ready';
      stop.hidden = state !== 'recording';
      send.hidden = state !== 'preview';
      use.hidden = state !== 'review';
      append.hidden = state !== 'review' || !original.trim();
      again.hidden = !['preview','review'].includes(state);
    }
    function release() {
      clearInterval(interval);
      if (recorder?.state === 'recording') recorder.stop();
      stream?.getTracks().forEach(t => t.stop());
      stream = null;
    }
    function erase() {
      audio.pause();
      audio.removeAttribute('src');
      audio.load();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
      objectUrl = wav = null;
      draft.value = file.value = '';
    }
    function dismiss() {
      if (closed) return;
      closed = true;
      controller.abort();
      release();
      erase();
      dialog.close();
      dialog.remove();
      window.removeEventListener('pagehide', dismiss);
      active = null;
    }
    active = {field, dismiss};
    window.addEventListener('pagehide', dismiss);
    dialog.oncancel = e => { e.preventDefault(); dismiss(); };
    dialog.onclose = dismiss;
    get('#fv-cancel').onclick = dismiss;
    dialog.showModal();
    show('ready','Checking voice availability…');
    fetch('/api/voice/status',{signal:controller.signal}).then(r => r.json()).then(async data => {
      if (closed) return;
      if (!data.configured) return show('offline','Voice typing needs a Gemini key on this computer. You can still type your order.',true);
      record.disabled = choose.disabled = false;
      if (practiceClip) {
        show('busy','Opening Meera’s practice order…');
        try {
          const response = await fetch('/static/practice-order.wav',{signal:controller.signal});
          if (!response.ok) throw Error('Missing clip');
          const clip = await response.blob();
          if (!closed) {
            get('#fv-title').textContent = 'Meera’s sample order';
            get('#fv-privacy').textContent = 'Fictional voice note · Hindi and English · 19 seconds';
            await prepare(clip);
          }
        } catch {
          if (!closed) show('ready','The practice clip is unavailable. Record or choose audio instead.',true);
        }
        return;
      }
      show('ready', supported ? 'Record here or choose an audio file.' : 'Microphone unavailable. Choose a short recording instead.');
      (supported ? record : choose).focus();
    }).catch(() => { if (!closed) show('offline','Could not connect to Flow. Close this window and retry.',true); });

    async function prepare(clip) {
      show('busy','Preparing your recording on this device…');
      try {
        const prepared = await toWav(clip);
        if (closed) return;
        wav = prepared;
        objectUrl = URL.createObjectURL(wav);
        audio.src = objectUrl;
        show('preview','Listen before sending. Nothing has been uploaded.');
        lang.focus();
      } catch (e) {
        if (!closed) show('ready', e.message, true);
      }
    }
    choose.onclick = () => file.click();
    file.onchange = () => { const clip = file.files[0]; file.value = ''; if (clip) prepare(clip); };
    record.onclick = async () => {
      show('busy','Allow microphone access to start recording.');
      try {
        const mic = await navigator.mediaDevices.getUserMedia({audio:{channelCount:1}, video:false});
        if (closed) { mic.getTracks().forEach(t=>t.stop()); return; }
        stream = mic;
        const chunks = [];
        recorder = new MediaRecorder(mic);
        let failed = false;
        recorder.ondataavailable = e => chunks.push(e.data);
        recorder.onerror = () => { failed = true; release(); };
        recorder.onstop = () => {
          release();
          if (closed) return;
          if (failed) show('ready','Recording stopped unexpectedly. Try again or choose audio.',true);
          else prepare(new Blob(chunks,{type:recorder.mimeType}));
        };
        recorder.start();
        const start = performance.now();
        show('recording','Listening…');
        stop.focus();
        const tick = () => {
          const elapsed = (performance.now()-start)/1000;
          stop.textContent = 'Stop recording · '+Math.floor(elapsed)+'s / 45s';
          if (elapsed >= 44.8) release();
        };
        interval = setInterval(tick,200);
        tick();
      } catch {
        release();
        if (!closed) show('ready','Microphone unavailable. Allow microphone access in your browser or choose audio.',true);
      }
    };
    stop.onclick = release;
    again.onclick = () => {
      erase();
      get('#fv-title').textContent = 'Speak in your language';
      get('#fv-privacy').textContent = 'Record up to 45 seconds. Share only permitted clips and leave out bank details, passwords and personal information.';
      show('ready','Ready for another clip.');
      (supported ? record : choose).focus();
    };
    send.onclick = async () => {
      audio.pause();
      show('busy','Gemini is preparing your draft…');
      const slow = setTimeout(() => {
        if (!closed) status.textContent = 'Still waiting for Gemini. Cancel to go back without changing your text.';
      }, 9000);
      try {
        const res = await fetch('/api/voice/transcribe?mode='+lang.value,{
          method:'POST', body:wav, signal:controller.signal,
          headers:{'X-Flow':'1','X-Voice-Consent':'gemini','Content-Type':'audio/wav'}
        });
        const payload = await res.json();
        if (closed) return;
        if (!res.ok || !payload.text) return show('preview',payload.error || 'No text returned. Please retry.',true);
        draft.value = payload.text;
        use.textContent = original.trim() ? 'Replace existing text' : 'Use text';
        show('review',lang.value === 'english' ? 'English draft from Gemini' : 'Transcript from Gemini');
        draft.focus();
      } catch {
        if (!closed) show('preview','Could not connect to Flow. Retry or cancel to keep typing.',true);
      } finally {
        clearTimeout(slow);
      }
    };
    function apply(adding) {
      if (!field.isConnected || field.disabled || field.readOnly || field.value !== original) {
        return show('review','The original field changed. Copy your draft before closing.', true);
      }
      const text = (adding ? original.trimEnd()+'\n' : '') + draft.value.trim();
      if (!draft.value.trim()) return show('review','Enter text or record again.',true);
      if (field.maxLength >= 0 && text.length > field.maxLength) {
        return show('review','Shorten the draft by '+(text.length-field.maxLength)+' characters to fit.',true);
      }
      dismiss();
      field.value = text;
      field.dataset.voiceDraft = 'true';
      field.dispatchEvent(new Event('input',{bubbles:true}));
      field.dispatchEvent(new Event('change',{bubbles:true}));
      field.focus();
    }
    use.onclick = () => apply(false);
    append.onclick = () => apply(true);
  }
  document.addEventListener('flow:dictate', event => {
    if (event.target.id === 'orderText') openVoice(event.target, event.detail?.sample === true);
  });
  new MutationObserver(attach).observe(document.body,{subtree:true,childList:true,attributes:true,attributeFilter:['open','disabled','readonly']});
  attach();
})();
