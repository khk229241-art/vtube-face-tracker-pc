/* Avatar Studio — 메인 앱 로직
 * 2D PNGTuber 제작 → 12장 PNG + manifest.json ZIP 내보내기 · 직접 업로드/크로마키 · 선택형 AI · VRM 점검
 * 외부 서버를 쓰지 않으며, AI 생성·3D 미리보기는 사용자가 버튼을 누를 때만 동작한다.
 */
(function () {
  'use strict';

  var R = window.AvatarRenderer;
  var Z = window.ZipBuilder;
  var V = window.VRMInspector;

  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function fmtBytes(n) {
    n = Number(n) || 0;
    if (n < 1024) return n + ' B';
    if (n < 1048576) return (n / 1024).toFixed(1) + ' KB';
    return (n / 1048576).toFixed(2) + ' MB';
  }

  var ALL_12_IDS = R.SPRITE_KEYS_12.slice();
  var EMOTION_ORDER = R.EMOTIONS_9.slice();
  var META = R.SPRITE_META;
  var reducedMotion = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };

  // ---------------------------------------------------------------- vtube-face-tracker-pc 호환 상수
  // tracker_core/avatar_studio.py 의 STYLE_SUFFIX / NEGATIVE_PROMPT / EXPRESSION_PROMPTS 와 동일
  var STYLE_SUFFIX = 'clean cel-shaded VTuber PNGTuber sprite, front-facing bust portrait, same character, identical hairstyle and outfit, crisp lineart, flat solid #00FF00 green-screen background, centered, high quality, no text';
  var NEGATIVE_PROMPT = 'multiple characters, different outfit, different hairstyle, cropped head, cut-off hair, blurry, lowres, text, watermark, signature, busy background, extra limbs, realistic photo';
  var EXPRESSION_PROMPTS = [
    { id: 'idle_open', emotion: 'neutral', role: 'idle', modifier: 'neutral relaxed expression, eyes open, mouth closed with a tiny gentle smile, looking at viewer' },
    { id: 'blink_closed', emotion: 'neutral', role: 'blink', modifier: 'eyes fully closed (blink), mouth closed, relaxed neutral face' },
    { id: 'talk_open', emotion: 'neutral', role: 'talk', modifier: 'mouth open mid-speech, eyes open, cheerful talking expression' },
    { id: 'blink_talk', emotion: 'neutral', role: 'blink_talk', modifier: 'eyes fully closed (blink) while mouth is open mid-speech' },
    { id: 'happy', emotion: 'happy', role: 'emotion', modifier: 'big happy smile, raised cheeks, joyful sparkling eyes' },
    { id: 'sad', emotion: 'sad', role: 'emotion', modifier: 'sad expression, downturned mouth, droopy worried eyebrows, teary eyes' },
    { id: 'angry', emotion: 'angry', role: 'emotion', modifier: 'angry expression, furrowed brows, frowning mouth, puffed cheeks' },
    { id: 'surprised', emotion: 'surprised', role: 'emotion', modifier: 'surprised expression, wide eyes, raised eyebrows, open mouth in an O shape' },
    { id: 'shy', emotion: 'shy', role: 'emotion', modifier: 'shy blushing expression, small pursed smile, rosy cheeks, slightly averted gaze' },
    { id: 'sleepy', emotion: 'sleepy', role: 'emotion', modifier: 'sleepy drowsy expression, half-closed eyes, relaxed small mouth, about to yawn' },
    { id: 'wink_left', emotion: 'wink_left', role: 'emotion', modifier: "playful wink with the eye on the viewer's left closed, other eye open, smiling" },
    { id: 'wink_right', emotion: 'wink_right', role: 'emotion', modifier: "playful wink with the eye on the viewer's right closed, other eye open, smiling" }
  ];

  function generatePromptSet(description, scope) {
    var desc = String(description == null ? '' : description).trim() || 'cute original anime VTuber character';
    var ids = scope === 'basic4' ? ALL_12_IDS.slice(0, 4) : ALL_12_IDS.slice();
    return EXPRESSION_PROMPTS.filter(function (e) { return ids.indexOf(e.id) >= 0; }).map(function (e) {
      return {
        id: e.id,
        file: e.id + '.png',
        emotion: e.emotion,
        role: e.role,
        prompt: desc + '. ' + e.modifier + '. ' + STYLE_SUFFIX,
        negative_prompt: NEGATIVE_PROMPT,
        width: 1024,
        height: 1024
      };
    });
  }

  function promptsToText(items) {
    return items.map(function (it) {
      return '[' + it.id + '] (' + it.emotion + ') -> ' + it.file + '\n' + it.prompt + '\nnegative: ' + it.negative_prompt + '\n';
    }).join('\n');
  }

  // avatar_studio.py: build_pngtuber_manifest() 와 키·값이 같은 manifest
  function buildManifest(st) {
    var s = R.normalizeState(st);
    var sprites = ALL_12_IDS.map(function (k) {
      return { key: k, file: k + '.png', emotion: META[k].emotion, role: META[k].role };
    });
    var emotionSprites = {
      neutral: { open: 'idle_open', blink: 'blink_closed', talk: 'talk_open', blink_talk: 'blink_talk' }
    };
    ALL_12_IDS.slice(4).forEach(function (k) {
      emotionSprites[META[k].emotion] = { open: k, blink: k };
    });
    return {
      version: 1,
      name: s.name,
      description: s.description,
      generated_by: 'vtube-face-tracker-pc avatar_studio',
      sprite_count: sprites.length,
      sprites: sprites,
      emotion_sprites: emotionSprites,
      emotion_order: EMOTION_ORDER.slice(),
      veadotube_mini_hint: {
        idle: 'idle_open.png',
        talking: 'talk_open.png',
        blink: 'blink_closed.png (또는 blink_talk.png)',
        extra_emotions: 'happy / sad / angry / surprised / shy / sleepy / wink_left / wink_right (선택)'
      }
    };
  }

  // ---------------------------------------------------------------- 상태
  var state = R.normalizeState({});
  var slots = {};
  ALL_12_IDS.forEach(function (k) { slots[k] = { source: 'generated', blob: null, url: null }; });
  var uploadImgs = {};       // key -> HTMLImageElement (업로드 슬롯 미리보기용)
  var previewKey = 'idle_open';
  var busy = false;
  var spriteCanvases = {};
  var uploadCanvases = {};
  var pendingUploadKey = null;

  var liveCanvas, liveCtx;
  var exportStatus, genStatus, uploadStatus, promptStatus, aiStatus, vrmStatus;
  var autoBlinkEl, blinkTimer = null, blinkOffTimer = null;
  var genCanvas, genCtx;

  function setStatus(el, text, kind) {
    if (!el) return;
    el.textContent = text || '';
    el.classList.remove('is-ok', 'is-warn', 'is-err');
    if (kind) el.classList.add('is-' + kind);
  }
  function setBusy(sel, on) {
    var el = typeof sel === 'string' ? $(sel) : sel;
    if (!el) return;
    if (on) el.setAttribute('aria-busy', 'true'); else el.removeAttribute('aria-busy');
  }

  // ---------------------------------------------------------------- 컨트롤 생성
  function buildOptionGroups() {
    $$('[data-options]').forEach(function (box) {
      var field = box.getAttribute('data-options');
      (R.OPTIONS[field] || []).forEach(function (opt) {
        var b = document.createElement('button');
        b.type = 'button';
        b.className = 'opt-chip';
        b.textContent = opt.label;
        b.setAttribute('data-field', field);
        b.setAttribute('data-value', opt.value);
        b.setAttribute('aria-pressed', 'false');
        box.appendChild(b);
      });
    });
  }

  function buildSwatches() {
    var presets = { skin: R.SKIN_PRESETS, hair: R.HAIR_PRESETS, eyeColor: R.EYE_PRESETS };
    $$('[data-swatches]').forEach(function (box) {
      var field = box.getAttribute('data-swatches');
      (presets[field] || []).forEach(function (preset) {
        var b = document.createElement('button');
        b.type = 'button';
        b.className = 'swatch';
        b.style.background = preset.value;
        b.setAttribute('data-field', field);
        b.setAttribute('data-value', preset.value);
        b.setAttribute('aria-label', preset.label);
        b.title = preset.label;
        b.setAttribute('aria-pressed', 'false');
        box.appendChild(b);
      });
    });
  }

  function spriteCardHtml(key, kind) {
    var label = META[key].label;
    var thumbBtn = kind === 'sprites'
      ? '<button class="sprite-thumb" type="button" data-action="preview" data-key="' + key + '" aria-label="' + esc(label) + ' 미리보기"><canvas width="256" height="256" aria-hidden="true"></canvas></button>'
      : '<div class="sprite-thumb"><canvas width="256" height="256" aria-hidden="true"></canvas></div>';
    var actions = kind === 'sprites'
      ? '<button class="btn btn-light btn-mini" type="button" data-action="download" data-key="' + key + '">PNG 저장</button>'
      : '<button class="btn btn-light btn-mini" type="button" data-action="upload" data-key="' + key + '">PNG 업로드</button>' +
        '<button class="btn btn-light btn-mini" type="button" data-action="revert" data-key="' + key + '" hidden>생성본으로</button>';
    return thumbBtn +
      '<div class="sprite-info">' +
        '<p class="sprite-name">' + esc(label) + '</p>' +
        '<p class="sprite-key"><code>' + key + '</code></p>' +
        '<div class="sprite-badges"><span class="badge" data-badge="state">미생성</span></div>' +
      '</div>' +
      '<div class="sprite-actions">' + actions + '</div>';
  }

  function buildSpriteGrids() {
    var sgrid = $('#sprite-grid'), ugrid = $('#upload-grid');
    ALL_12_IDS.forEach(function (key) {
      var card = document.createElement('article');
      card.className = 'sprite-card';
      card.setAttribute('data-key', key);
      card.innerHTML = spriteCardHtml(key, 'sprites');
      sgrid.appendChild(card);
      spriteCanvases[key] = $('canvas', card);

      var ucard = document.createElement('article');
      ucard.className = 'sprite-card';
      ucard.setAttribute('data-key', key);
      ucard.innerHTML = spriteCardHtml(key, 'upload');
      ugrid.appendChild(ucard);
      uploadCanvases[key] = $('canvas', ucard);
    });
  }

  // ---------------------------------------------------------------- 상태 → 컨트롤 / 화면
  function updateControls() {
    $$('.opt-chip[data-field]').forEach(function (b) {
      var field = b.getAttribute('data-field'), val = b.getAttribute('data-value');
      var on = field === 'accessories' ? state.accessories.indexOf(val) >= 0 : state[field] === val;
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    $$('.swatch[data-field]').forEach(function (b) {
      var field = b.getAttribute('data-field'), val = b.getAttribute('data-value');
      b.setAttribute('aria-pressed', String(state[field] || '').toLowerCase() === val.toLowerCase() ? 'true' : 'false');
    });
    $$('input[type="color"][data-color]').forEach(function (inp) {
      var field = inp.getAttribute('data-color');
      if (inp.value.toLowerCase() !== String(state[field]).toLowerCase()) inp.value = state[field];
    });
    var bgColor = $('#bg-color');
    if (bgColor.value.toLowerCase() !== String(state.bgColor).toLowerCase()) bgColor.value = state.bgColor;
    $('#bg-solid-row').hidden = state.bg !== 'solid';
    $('#blush-toggle').checked = !!state.blush;
    var bl = Math.round(state.blushLevel * 100);
    $('#blush-level').value = String(bl);
    $('#blush-level-out').textContent = String(bl);
    var nameInput = $('#avatar-name');
    if (document.activeElement !== nameInput && nameInput.value !== state.name) nameInput.value = state.name;
  }

  function drawLiveKey(key) {
    var slot = slots[key] || slots.idle_open;
    if (slot.source === 'uploaded' && uploadImgs[key]) {
      liveCtx.setTransform(1, 0, 0, 1, 0, 0);
      liveCtx.clearRect(0, 0, 512, 512);
      liveCtx.drawImage(uploadImgs[key], 0, 0, 512, 512);
    } else {
      R.drawSprite(liveCtx, key, state, 512);
    }
    var labelEl = $('#preview-label');
    labelEl.textContent = META[key].label + (slot.source === 'uploaded' ? ' · 업로드' : '');
  }

  function drawThumb(ctx, key, size) {
    var slot = slots[key];
    if (slot.source === 'uploaded' && uploadImgs[key]) {
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, size, size);
      ctx.drawImage(uploadImgs[key], 0, 0, size, size);
    } else {
      R.drawSprite(ctx, key, state, size);
    }
  }

  function drawGridThumbs() {
    ALL_12_IDS.forEach(function (key) {
      if (spriteCanvases[key]) drawThumb(spriteCanvases[key].getContext('2d'), key, 256);
      if (uploadCanvases[key]) drawThumb(uploadCanvases[key].getContext('2d'), key, 256);
    });
  }

  function slotBadge(slot) {
    if (slot.source === 'uploaded') return { text: '업로드됨', cls: 'badge badge-upload' };
    if (slot.blob) return { text: '생성됨 · 512×512', cls: 'badge badge-ok' };
    return { text: '미생성', cls: 'badge' };
  }

  function updateSlotBadges() {
    ALL_12_IDS.forEach(function (key) {
      var b = slotBadge(slots[key]);
      $$('.sprite-card[data-key="' + key + '"]').forEach(function (card) {
        var badge = $('[data-badge="state"]', card);
        if (badge) { badge.textContent = b.text; badge.className = b.cls; }
        if (card.parentNode && card.parentNode.id === 'sprite-grid') {
          card.classList.toggle('is-selected', key === previewKey);
        }
        var rev = $('button[data-action="revert"]', card);
        if (rev) rev.hidden = slots[key].source !== 'uploaded';
      });
    });
  }

  function refreshAll() {
    updateControls();
    drawLiveKey(previewKey);
    drawGridThumbs();
    updateSlotBadges();
    scheduleBlink();
  }

  function markGeneratedDirty() {
    var hadGenerated = false;
    ALL_12_IDS.forEach(function (k) {
      if (slots[k].source === 'generated') {
        if (slots[k].blob) hadGenerated = true;
        slots[k].blob = null;
      }
    });
    if (hadGenerated) setStatus(genStatus, '파츠가 바뀌었어요 — “12장 PNG 생성”을 다시 누르거나 ZIP으로 내보내면 새로 만들어져요.');
  }

  // ---------------------------------------------------------------- 자동 깜빡임
  function stopBlink() {
    clearTimeout(blinkTimer); clearTimeout(blinkOffTimer);
    blinkTimer = null; blinkOffTimer = null;
  }
  function scheduleBlink() {
    stopBlink();
    if (reducedMotion.matches || !autoBlinkEl || !autoBlinkEl.checked) return;
    if (previewKey !== 'idle_open') return;
    blinkTimer = setTimeout(function () {
      drawLiveKey('blink_closed');
      blinkOffTimer = setTimeout(function () {
        drawLiveKey(previewKey);
        scheduleBlink();
      }, 150);
    }, 3200);
  }

  // ---------------------------------------------------------------- PNG 생성 / 다운로드
  function canvasToBlob(canvas) {
    return new Promise(function (resolve, reject) {
      canvas.toBlob(function (blob) {
        if (blob) resolve(blob); else reject(new Error('PNG 변환에 실패했어요'));
      }, 'image/png');
    });
  }

  function renderSlotBlob(key) {
    genCtx.setTransform(1, 0, 0, 1, 0, 0);
    R.drawSprite(genCtx, key, state, 512);
    return canvasToBlob(genCanvas);
  }

  function ensureSlotBlob(key) {
    var s = slots[key];
    if (s.source === 'uploaded' && s.blob) return Promise.resolve(s.blob);
    if (s.blob) return Promise.resolve(s.blob);
    return renderSlotBlob(key).then(function (blob) { s.blob = blob; return blob; });
  }

  function downloadBlob(blob, filename) {
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url; a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
  }

  function generate12() {
    if (busy) return Promise.resolve();
    busy = true; setBusy('#btn-generate-12', true);
    var total = 0, uploaded = 0;
    setStatus(genStatus, '12장 PNG를 만드는 중…');
    var chain = Promise.resolve();
    ALL_12_IDS.forEach(function (key, idx) {
      chain = chain.then(function () {
        setStatus(genStatus, '만드는 중… ' + (idx + 1) + '/12 (' + key + ')');
        return ensureSlotBlob(key);
      }).then(function (blob) {
        total += blob.size;
        if (slots[key].source === 'uploaded') uploaded++;
      });
    });
    return chain.then(function () {
      updateSlotBadges(); drawGridThumbs(); drawLiveKey(previewKey);
      setStatus(genStatus, '12장 PNG 준비 완료 · 512×512 · ' + (uploaded ? '업로드 ' + uploaded + '장 포함 · ' : '') + '합계 ' + fmtBytes(total), 'ok');
    }).catch(function (e) {
      setStatus(genStatus, '생성 실패: ' + ((e && e.message) || e), 'err');
    }).then(function () {
      busy = false; setBusy('#btn-generate-12', false);
    });
  }

  function exportZip() {
    if (busy) return Promise.resolve();
    busy = true;
    var btn = $('#btn-export-zip');
    setBusy(btn, true);
    setStatus(exportStatus, '12장 PNG와 manifest.json을 ZIP으로 묶는 중…');
    var files = [];
    var chain = Promise.resolve();
    ALL_12_IDS.forEach(function (key) {
      chain = chain.then(function () {
        return ensureSlotBlob(key).then(function (blob) {
          return blob.arrayBuffer().then(function (ab) {
            var buf = new Uint8Array(ab);
            if (!(buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4E && buf[3] === 0x47)) {
              throw new Error(key + ' 이미지가 PNG가 아니에요');
            }
            files.push({ name: key + '.png', data: buf });
          });
        });
      });
    });
    return chain.then(function () {
      files.push({ name: 'manifest.json', data: JSON.stringify(buildManifest(state), null, 2) });
      var zip = Z.buildZip(files);
      downloadBlob(new Blob([zip], { type: 'application/zip' }), 'avatar-studio-pack.zip');
      updateSlotBadges(); drawGridThumbs(); drawLiveKey(previewKey);
      setStatus(exportStatus, 'ZIP 내보내기 완료 · 12장 PNG + manifest.json · ' + fmtBytes(zip.byteLength) + ' · 압축을 풀어 tracker의 output\\pngtuber 폴더에 넣으세요.', 'ok');
    }).catch(function (e) {
      setStatus(exportStatus, '내보내기 실패: ' + ((e && e.message) || e), 'err');
    }).then(function () {
      busy = false; setBusy(btn, false);
    });
  }

  function downloadOne(key) {
    ensureSlotBlob(key).then(function (blob) {
      downloadBlob(blob, key + '.png');
      updateSlotBadges(); drawGridThumbs(); drawLiveKey(previewKey);
      setStatus(genStatus, key + '.png 저장 완료 (' + fmtBytes(blob.size) + ')', 'ok');
    }).catch(function (e) {
      setStatus(genStatus, 'PNG 저장 실패: ' + ((e && e.message) || e), 'err');
    });
  }

  // ---------------------------------------------------------------- 업로드 + 크로마키 제거
  function loadImageFromBlob(blob) {
    return new Promise(function (resolve, reject) {
      var url = URL.createObjectURL(blob);
      var img = new Image();
      img.onload = function () { URL.revokeObjectURL(url); resolve(img); };
      img.onerror = function () { URL.revokeObjectURL(url); reject(new Error('이미지를 읽을 수 없어요')); };
      img.src = url;
    });
  }
  function loadImageFromUrl(url) {
    return new Promise(function (resolve, reject) {
      var img = new Image();
      img.onload = function () { resolve(img); };
      img.onerror = function () { reject(new Error('이미지를 표시할 수 없어요')); };
      img.src = url;
    });
  }

  function removeChroma(ctx) {
    var keyHex = $('#chroma-color').value || '#00FF00';
    var tol = Math.max(0, Math.min(150, Number($('#chroma-tol').value) || 0));
    var kr = parseInt(keyHex.slice(1, 3), 16) || 0;
    var kg = parseInt(keyHex.slice(3, 5), 16) || 0;
    var kb = parseInt(keyHex.slice(5, 7), 16) || 0;
    var imgData = ctx.getImageData(0, 0, 512, 512);
    var d = imgData.data;
    for (var i = 0; i < d.length; i += 4) {
      if (d[i + 3] === 0) continue;
      var dr = Math.abs(d[i] - kr), dg = Math.abs(d[i + 1] - kg), db = Math.abs(d[i + 2] - kb);
      if (Math.max(dr, dg, db) <= tol) d[i + 3] = 0;
    }
    ctx.putImageData(imgData, 0, 0);
  }

  function normalizeToPng(sourceBlob, applyChroma) {
    return loadImageFromBlob(sourceBlob).then(function (img) {
      var w = img.naturalWidth || img.width, h = img.naturalHeight || img.height;
      if (!w || !h) throw new Error('이미지 크기를 읽을 수 없어요');
      var c = document.createElement('canvas');
      c.width = 512; c.height = 512;
      var ctx = c.getContext('2d');
      ctx.clearRect(0, 0, 512, 512);
      var scale = Math.min(512 / w, 512 / h);
      var dw = w * scale, dh = h * scale;
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(img, (512 - dw) / 2, (512 - dh) / 2, dw, dh);
      if (applyChroma) removeChroma(ctx);
      return canvasToBlob(c);
    });
  }

  function installUploaded(key, outBlob) {
    var prev = slots[key];
    if (prev && prev.url) URL.revokeObjectURL(prev.url);
    var url = URL.createObjectURL(outBlob);
    return loadImageFromUrl(url).then(function (img) {
      slots[key] = { source: 'uploaded', blob: outBlob, url: url };
      uploadImgs[key] = img;
      refreshAll();
    });
  }

  function handleUpload(key, file) {
    if (!file) return Promise.resolve();
    var isImage = /^image\//.test(file.type || '') || /\.(png|jpe?g|webp|gif|bmp)$/i.test(file.name || '');
    if (!isImage) {
      setStatus(uploadStatus, '이미지 파일(PNG/JPG/WEBP)만 올릴 수 있어요.', 'err');
      return Promise.resolve();
    }
    setStatus(uploadStatus, key + ' 슬롯에 업로드 중…');
    var useChroma = $('#chroma-enabled').checked;
    return normalizeToPng(file, useChroma).then(function (outBlob) {
      return installUploaded(key, outBlob).then(function () {
        setStatus(uploadStatus, key + ' 슬롯을 업로드 이미지로 바꿨어요' + (useChroma ? ' (배경색 제거 적용)' : '') + ' · 512×512 PNG', 'ok');
      });
    }).catch(function (e) {
      setStatus(uploadStatus, '업로드 실패: ' + ((e && e.message) || e), 'err');
    });
  }

  function revertSlot(key) {
    if (slots[key].source !== 'uploaded') return;
    if (slots[key].url) URL.revokeObjectURL(slots[key].url);
    delete uploadImgs[key];
    slots[key] = { source: 'generated', blob: null, url: null };
    refreshAll();
    setStatus(uploadStatus, key + ' 슬롯을 다시 자동 생성본으로 되돌렸어요.');
  }

  // ---------------------------------------------------------------- 프롬프트 복사 / 저장
  function updatePromptPreview() {
    var el = $('#prompt-preview');
    if (el) el.textContent = promptsToText(generatePromptSet(state.description, 'all12'));
  }

  function copyPrompts() {
    var text = promptsToText(generatePromptSet(state.description, 'all12'));
    var box = $('#prompt-fallback');
    var lbl = $('#prompt-fallback-label');
    box.value = text;
    var done = function (copied) {
      if (copied) {
        setStatus(promptStatus, '12개 프롬프트를 클립보드에 복사했어요. 어떤 이미지 도구에든 붙여 넣어 보세요.', 'ok');
      } else {
        box.hidden = false; lbl.hidden = false;
        box.focus(); box.select();
        setStatus(promptStatus, '자동 복사가 막혀 있어요 — 아래 상자에 프롬프트를 열어 뒀으니 전체 선택 후 복사(Ctrl+C)해 주세요.', 'warn');
      }
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { done(true); }).catch(function () {
        box.hidden = false; lbl.hidden = false;
        box.focus(); box.select();
        var ok = false;
        try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
        done(!!ok);
      });
    } else {
      box.hidden = false; lbl.hidden = false;
      box.focus(); box.select();
      var ok2 = false;
      try { ok2 = document.execCommand('copy'); } catch (e2) { ok2 = false; }
      done(!!ok2);
    }
  }

  function savePromptsTxt() {
    var items = generatePromptSet(state.description, 'all12');
    var blob = new Blob([promptsToText(items)], { type: 'text/plain;charset=utf-8' });
    downloadBlob(blob, 'prompts.txt');
    setStatus(promptStatus, 'prompts.txt를 저장했어요 (12종 프롬프트 + negative).', 'ok');
  }

  // ---------------------------------------------------------------- 선택형 AI 생성
  function base64ToBlob(b64, mime) {
    var clean = String(b64 || '').trim();
    if (clean.indexOf('data:') === 0) clean = clean.split(',')[1] || '';
    var bin = atob(clean);
    var bytes = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new Blob([bytes], { type: mime || 'image/png' });
  }

  function readErrorBody(res) {
    return res.text().then(function (t) { return (t || '').slice(0, 160); }).catch(function () { return ''; });
  }

  function aiRequestOne(mode, item) {
    var headers = { 'Content-Type': 'application/json' };
    var url, body;
    if (mode === 'local_sd') {
      var base = ($('#sd-url').value || '').trim().replace(/\/+$/, '') || 'http://127.0.0.1:7860';
      url = base + '/sdapi/v1/txt2img';
      body = { prompt: item.prompt, negative_prompt: item.negative_prompt, width: 512, height: 512, steps: 24 };
    } else {
      var obase = ($('#openai-url').value || '').trim().replace(/\/+$/, '') || 'https://api.openai.com/v1';
      url = /\/images\/generations$/.test(obase) ? obase : obase + '/images/generations';
      var apiKey = ($('#openai-key').value || '').trim(); // 저장하지 않음 — 이 순간에만 사용
      if (apiKey) headers.Authorization = 'Bearer ' + apiKey;
      body = { model: ($('#openai-model').value || '').trim() || 'gpt-image-1', prompt: item.prompt, size: '1024x1024', n: 1, response_format: 'b64_json' };
    }
    return fetch(url, { method: 'POST', headers: headers, body: JSON.stringify(body) }).then(function (res) {
      if (!res.ok) return readErrorBody(res).then(function (t) { throw new Error('HTTP ' + res.status + (t ? ' · ' + t : '')); });
      return res.json();
    }).then(function (data) {
      if (mode === 'local_sd') {
        var b64 = data && Array.isArray(data.images) && data.images[0];
        if (!b64) throw new Error('응답에 images 배열이 없어요');
        return base64ToBlob(b64, 'image/png');
      }
      var d0 = data && Array.isArray(data.data) && data.data[0];
      if (!d0) throw new Error('응답에 data 배열이 없어요');
      if (d0.b64_json) return base64ToBlob(d0.b64_json, 'image/png');
      if (d0.url) {
        return fetch(d0.url).then(function (r) {
          if (!r.ok) throw new Error('이미지 다운로드 HTTP ' + r.status);
          return r.blob();
        });
      }
      throw new Error('응답에 이미지 데이터가 없어요');
    });
  }

  function showPromptFallback() {
    var box = $('#prompt-fallback'), lbl = $('#prompt-fallback-label');
    box.value = promptsToText(generatePromptSet(state.description, 'all12'));
    box.hidden = false; lbl.hidden = false;
  }

  function aiGenerate() {
    var checked = $('input[name="ai-mode"]:checked');
    var mode = checked ? checked.value : 'prompt_only';
    if (mode === 'prompt_only') {
      copyPrompts();
      setStatus(aiStatus, '프롬프트만 모드예요 — 위에서 프롬프트를 복사했어요.', 'ok');
      return Promise.resolve();
    }
    if (busy) return Promise.resolve();
    busy = true; setBusy('#btn-ai-generate', true);
    var items = generatePromptSet(state.description, $('#ai-scope').value === 'basic4' ? 'basic4' : 'all12');
    var useChroma = $('#chroma-enabled').checked;
    var okCount = 0, failCount = 0, lastErr = '';
    var chain = Promise.resolve();
    setStatus(aiStatus, 'AI 생성 시작… 0/' + items.length);
    items.forEach(function (item, idx) {
      chain = chain.then(function () {
        if (failCount && /HTTP (401|403)/.test(lastErr)) return null; // 인증 실패면 더 시도하지 않음
        setStatus(aiStatus, item.id + ' 요청 중… (' + (idx + 1) + '/' + items.length + ')');
        return aiRequestOne(mode, item).then(function (blob) {
          return normalizeToPng(blob, useChroma).then(function (out) {
            return installUploaded(item.id, out).then(function () {
              okCount++;
              setStatus(aiStatus, item.id + ' 완료 (' + okCount + '/' + items.length + ')', 'ok');
            });
          });
        }).catch(function (err) {
          failCount++;
          lastErr = (err && err.message) || String(err);
        });
      });
    });
    return chain.then(function () {
      if (failCount) {
        showPromptFallback();
        setStatus(aiStatus, 'AI 연결 실패: ' + lastErr + ' — 대신 완성 프롬프트 12개를 아래 상자에 열어 뒀어요. 복사해서 무료 도구에 붙여 넣으세요.', 'warn');
      } else {
        setStatus(aiStatus, 'AI 생성 완료: ' + okCount + '장을 슬롯에 넣었어요. “ZIP으로 내보내기”로 바로 받을 수 있어요.', 'ok');
      }
    }).then(function () {
      busy = false; setBusy('#btn-ai-generate', false);
    });
  }

  // ---------------------------------------------------------------- VRM 점검 UI
  var lastVrmBuffer = null, lastVrmReport = null, vrmThumbUrl = null;
  var three = null;

  function resetThree() {
    var stage = $('#vrm-3d-stage');
    if (stage) { stage.hidden = true; stage.innerHTML = ''; }
    var ex = $('#vrm-3d-exprs');
    if (ex) ex.innerHTML = '';
    if (three) { try { three.renderer.dispose(); } catch (e) { /* noop */ } three = null; }
    setStatus($('#vrm-3d-status'), '');
  }

  function renderVrmReport(rep, filename) {
    var result = $('#vrm-result');
    result.hidden = false;
    var blocks = $$('#vrm-result .vrm-block, #vrm-result .vrm-missing, #vrm-result .vrm-3d-box');
    var summary = $('#vrm-summary');
    var thumb = $('#vrm-thumb'), empty = $('#vrm-thumb-empty');
    if (vrmThumbUrl) { URL.revokeObjectURL(vrmThumbUrl); vrmThumbUrl = null; }
    thumb.hidden = true; thumb.removeAttribute('src');
    empty.hidden = false;

    if (!rep.ok) {
      blocks.forEach(function (b) { b.hidden = true; });
      summary.innerHTML = '<div class="error-box">점검할 수 없어요: ' + esc(rep.error || '알 수 없는 오류') + '</div>';
      return;
    }
    blocks.forEach(function (b) { b.hidden = false; });

    if (rep.thumbnail && rep.thumbnail.data) {
      var blob = new Blob([rep.thumbnail.data], { type: rep.thumbnail.mime });
      vrmThumbUrl = URL.createObjectURL(blob);
      thumb.src = vrmThumbUrl;
      thumb.hidden = false;
      empty.hidden = true;
    }

    var stats = [
      { k: '형식 · 버전', v: (rep.format || '—') + ' · ' + (rep.version || '—') },
      { k: '이름', v: (rep.meta && rep.meta.name) ? rep.meta.name : '이름 정보 없음' },
      { k: '작가', v: (rep.meta && rep.meta.author) ? rep.meta.author : '정보 없음' },
      { k: '표정 수', v: rep.expressions.length + '개 (프리셋 ' + rep.preset_expressions.length + ')' },
      { k: '모프타깃', v: rep.morph_target_names.length + '개' }
    ];
    summary.innerHTML = stats.map(function (s) {
      return '<div class="vrm-stat"><span class="vrm-stat-k">' + esc(s.k) + '</span><span class="vrm-stat-v">' + esc(s.v) + '</span></div>';
    }).join('');

    var present52 = rep.arkit52_present.length;
    $('#vrm-cov-text').textContent = present52 + ' / 52 · 핵심 12 ' + rep.core12_present.length + '/12';
    $('#vrm-cov-pct').textContent = rep.arkit52_coverage + '%';
    $('#vrm-cov-fill').style.width = Math.max(0, Math.min(100, rep.arkit52_coverage)) + '%';
    $('#vrm-cov-bar').setAttribute('aria-label', 'ARKit 52 커버리지 ' + rep.arkit52_coverage + '%');

    var core = $('#vrm-core12');
    core.innerHTML = LOW_12_ORDER.map(function (n) {
      var has = rep.core12_present.indexOf(n) >= 0;
      return '<span class="token ' + (has ? '' : 'miss') + '">' + (has ? '✓ ' : '✗ ') + esc(n) + '</span>';
    }).join('');

    var emo = $('#vrm-emotions');
    emo.innerHTML = Object.keys(rep.extended_emotions || {}).map(function (label) {
      var e = rep.extended_emotions[label];
      return '<span class="token ' + (e.found ? '' : 'miss') + '">' + (e.found ? '✓ ' : '✗ ') + esc(label) + (e.found && e.matched && e.matched !== label ? ' (' + esc(e.matched) + ')' : '') + '</span>';
    }).join('');

    var emo9 = $('#vrm-emotion9');
    emo9.innerHTML = (rep.emotion9 || []).map(function (e) {
      if (e.status === 'found') return '<span class="token">✓ ' + esc(e.label) + ' (' + esc(e.matched) + ')</span>';
      if (e.status === 'base') return '<span class="token">✓ ' + esc(e.label) + ' · 기본 표정</span>';
      if (e.status === 'none') return '<span class="token neutral">– ' + esc(e.label) + ' · 전용 프리셋 없음</span>';
      return '<span class="token miss">✗ ' + esc(e.label) + ' 누락</span>';
    }).join('');

    $('#vrm-expr-title').textContent = '표정 목록 (' + rep.expressions.length + '개)';    var exprs = $('#vrm-expressions');
    exprs.innerHTML = rep.expressions.length
      ? rep.expressions.map(function (n) { return '<span class="token neutral">' + esc(n) + '</span>'; }).join('')
      : '<span class="token neutral">표정이 없어요</span>';

    var miss = rep.arkit52_missing || [];
    $('#vrm-missing').textContent = miss.length ? miss.join(', ') : '없음 — ARKit 52개가 모두 있어요.';

    var wl = $('#vrm-warnings');
    wl.innerHTML = (rep.warnings || []).map(function (w) { return '<li>' + esc(w) + '</li>'; }).join('');

    var btn3d = $('#btn-vrm-3d');
    if (btn3d) btn3d.hidden = false;
    $('#vrm-3d-exprs').innerHTML = '';
  }

  // LOW_12 는 vrm-inspector.js 와 같은 순서
  var LOW_12_ORDER = ['eyeBlinkLeft', 'eyeBlinkRight', 'eyeSquintLeft', 'eyeSquintRight', 'jawOpen', 'mouthSmileLeft', 'mouthSmileRight', 'mouthFrownLeft', 'mouthFrownRight', 'browInnerUp', 'browDownLeft', 'browDownRight'];

  function handleVrmFile(file) {
    if (!file) return;
    resetThree();
    setStatus(vrmStatus, 'VRM 파일을 점검하는 중… (' + file.name + ')');
    return file.arrayBuffer().then(function (buf) {
      var rep = V.inspect(buf);
      lastVrmBuffer = buf; lastVrmReport = rep;
      renderVrmReport(rep, file.name);
      if (rep.ok) {
        setStatus(vrmStatus, '점검 완료: ' + file.name + ' · ' + (rep.format || '') + ' ' + (rep.version || '') + ' · ARKit 52 ' + rep.arkit52_present.length + '/52 · 핵심 12 ' + rep.core12_present.length + '/12', 'ok');
      } else {
        setStatus(vrmStatus, '점검 실패: ' + (rep.error || '알 수 없는 오류'), 'err');
      }
    }).catch(function (e) {
      renderVrmReport({ ok: false, error: (e && e.message) || String(e) }, file.name);
      setStatus(vrmStatus, '파일을 읽지 못했어요: ' + ((e && e.message) || e), 'err');
    });
  }

  function startThreePreview() {
    var statusEl = $('#vrm-3d-status');
    if (!lastVrmBuffer || !lastVrmReport || !lastVrmReport.ok) return Promise.resolve();
    var stage = $('#vrm-3d-stage');
    setStatus(statusEl, '3D 미리보기를 불러오는 중… (Three.js CDN · 인터넷 필요)');
    return Promise.all([
      import('three'),
      import('three/addons/loaders/GLTFLoader.js')
    ]).then(function (mods) {
      var THREE = mods[0];
      var GLTFLoader = mods[1].GLTFLoader;
      var loader = new GLTFLoader();
      var buf = lastVrmBuffer.slice(0);
      return new Promise(function (resolve, reject) { loader.parse(buf, '', resolve, reject); }).then(function (gltf) {
        if (three) { try { three.renderer.dispose(); } catch (e) { /* noop */ } three = null; }
        stage.hidden = false;
        var w = Math.max(240, stage.clientWidth || 480);
        var h = Math.max(180, stage.clientHeight || 360);
        var renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
        renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
        renderer.setSize(w, h, true);
        stage.innerHTML = '';
        stage.appendChild(renderer.domElement);

        var scene = new THREE.Scene();
        scene.add(new THREE.HemisphereLight(0xffffff, 0x555566, 2.4));
        var dl = new THREE.DirectionalLight(0xffffff, 2.0);
        dl.position.set(1, 2, 3);
        scene.add(dl);
        scene.add(gltf.scene);

        var box = new THREE.Box3().setFromObject(gltf.scene);
        var size = box.getSize(new THREE.Vector3());
        var center = box.getCenter(new THREE.Vector3());
        var maxDim = Math.max(size.x, size.y, size.z) || 1;
        var camera = new THREE.PerspectiveCamera(30, w / h, maxDim / 1000, maxDim * 100);
        camera.position.set(center.x, center.y + size.y * 0.02, center.z + maxDim * 2.2);
        camera.lookAt(center);

        var meshes = [];
        gltf.scene.traverse(function (o) { if (o.isMesh || o.isSkinnedMesh) meshes.push(o); });
        var assoc = gltf.parser && gltf.parser.associations ? gltf.parser.associations : null;

        function draw() { renderer.render(scene, camera); }
        function resetMorphs() {
          meshes.forEach(function (m) {
            if (!m.morphTargetInfluences) return;
            for (var i = 0; i < m.morphTargetInfluences.length; i++) m.morphTargetInfluences[i] = 0;
          });
        }
        function meshesForNode(idx) {
          return meshes.filter(function (m) {
            if (!assoc) return false;
            var a = assoc.get(m);
            if (a && (a.nodes === idx || a.meshes === idx)) return true;
            var p = m.parent ? assoc.get(m.parent) : null;
            return !!(p && (p.nodes === idx || p.meshes === idx));
          });
        }
        function applyGroup(g) {
          resetMorphs();
          (g.binds || []).forEach(function (b) {
            meshesForNode(b.node).forEach(function (m) {
              if (!m.morphTargetInfluences) return;
              if (b.index >= 0 && b.index < m.morphTargetInfluences.length) {
                var wt = Number(b.weight);
                m.morphTargetInfluences[b.index] = Math.max(0, Math.min(1, isFinite(wt) ? wt : 1));
              }
            });
          });
          draw();
        }

        three = { THREE: THREE, renderer: renderer, scene: scene, camera: camera, meshes: meshes, assoc: assoc };
        stage.addEventListener('pointermove', function (ev) {
          if (!three) return;
          var rect = renderer.domElement.getBoundingClientRect();
          var nx = ((ev.clientX - rect.left) / Math.max(1, rect.width) - 0.5) * 2;
          three.camera.position.set(center.x + nx * maxDim * 0.6, center.y + size.y * 0.02, center.z + maxDim * 2.2);
          three.camera.lookAt(center);
          draw();
        });
        draw();

        var exprBox = $('#vrm-3d-exprs');
        exprBox.innerHTML = '';
        var groups = (lastVrmReport.expression_groups || []).filter(function (g) { return g.binds && g.binds.length; });
        if (groups.length) {
          groups.slice(0, 40).forEach(function (g, i) {
            var b = document.createElement('button');
            b.type = 'button';
            b.className = 'opt-chip';
            b.textContent = g.name || g.preset || ('표정 ' + (i + 1));
            b.setAttribute('aria-pressed', 'false');
            b.addEventListener('click', function () {
              $$('#vrm-3d-exprs .opt-chip').forEach(function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
              applyGroup(g);
            });
            exprBox.appendChild(b);
          });
        } else {
          exprBox.innerHTML = '<span class="token neutral">이 파일에는 표정 바인드 정보가 없어요</span>';
        }
        setStatus(statusEl, '3D 미리보기 준비 완료 — 표정 버튼을 눌러 얼굴이 움직이는지 확인해 보세요.', 'ok');
      });
    }).catch(function () {
      stage.hidden = true; stage.innerHTML = '';
      $('#vrm-3d-exprs').innerHTML = '';
      setStatus(statusEl, '3D 미리보기를 불러오지 못했어요(인터넷 연결 필요). 위 점검 리포트는 그대로 유효해요.', 'warn');
    });
  }

  // ---------------------------------------------------------------- 탭
  function selectTab(name, focusTab) {
    var found = false;
    $$('.tab-btn').forEach(function (b) {
      var on = b.getAttribute('data-tab') === name;
      if (on) found = true;
      b.setAttribute('aria-selected', on ? 'true' : 'false');
      b.tabIndex = on ? 0 : -1;
      if (on && focusTab) b.focus();
    });
    if (!found) return;
    $$('.panel').forEach(function (p) { p.hidden = p.id !== 'panel-' + name; });
  }

  // ---------------------------------------------------------------- 초기화
  function bindEvents() {
    // 옵션 칩
    document.addEventListener('click', function (e) {
      var btn = e.target.closest ? e.target.closest('.opt-chip[data-field]') : null;
      if (!btn) return;
      var field = btn.getAttribute('data-field'), val = btn.getAttribute('data-value');
      if (field === 'accessories') {
        var idx = state.accessories.indexOf(val);
        if (idx >= 0) state.accessories.splice(idx, 1); else state.accessories.push(val);
      } else {
        state[field] = val;
      }
      state = R.normalizeState(state);
      markGeneratedDirty();
      refreshAll();
    });

    // 색 스와치 / 컬러 픽커
    document.addEventListener('click', function (e) {
      var btn = e.target.closest ? e.target.closest('.swatch[data-field]') : null;
      if (!btn) return;
      state[btn.getAttribute('data-field')] = btn.getAttribute('data-value');
      markGeneratedDirty();
      refreshAll();
    });
    $$('input[type="color"][data-color]').forEach(function (inp) {
      inp.addEventListener('input', function () {
        state[inp.getAttribute('data-color')] = inp.value;
        markGeneratedDirty();
        refreshAll();
      });
    });
    $('#bg-color').addEventListener('input', function () {
      state.bgColor = this.value;
      markGeneratedDirty();
      refreshAll();
    });

    $('#avatar-name').addEventListener('input', function () { state.name = this.value; });
    $('#blush-toggle').addEventListener('change', function () { state.blush = this.checked; markGeneratedDirty(); refreshAll(); });
    $('#blush-level').addEventListener('input', function () {
      state.blushLevel = clamp01(Number(this.value) / 100);
      $('#blush-level-out').textContent = this.value;
      markGeneratedDirty();
      refreshAll();
    });

    $('#btn-reset').addEventListener('click', function () {
      var keepName = state.name, keepDesc = state.description;
      state = R.normalizeState({ name: keepName, description: keepDesc });
      $('#avatar-name').value = state.name;
      markGeneratedDirty();
      refreshAll();
    });
    $('#btn-random').addEventListener('click', randomize);

    $('#btn-generate-12').addEventListener('click', function () { generate12(); });
    $('#btn-export-zip').addEventListener('click', function () { exportZip(); });

    autoBlinkEl.addEventListener('change', function () { if (this.checked) scheduleBlink(); else { stopBlink(); drawLiveKey(previewKey); } });
    if (reducedMotion.addEventListener) reducedMotion.addEventListener('change', function () { if (reducedMotion.matches) { stopBlink(); drawLiveKey(previewKey); } else scheduleBlink(); });

    // 스프라이트 그리드
    $('#sprite-grid').addEventListener('click', function (e) {
      var btn = e.target.closest ? e.target.closest('button[data-action]') : null;
      if (!btn) return;
      var key = btn.getAttribute('data-key'), action = btn.getAttribute('data-action');
      if (action === 'preview') { previewKey = key; refreshAll(); }
      else if (action === 'download') downloadOne(key);
    });

    // 업로드
    var fileInput = document.createElement('input');
    fileInput.type = 'file';
    fileInput.accept = 'image/png,image/jpeg,image/webp,image/*';
    fileInput.hidden = true;
    fileInput.id = 'upload-input';
    document.body.appendChild(fileInput);
    fileInput.addEventListener('change', function () {
      var f = fileInput.files && fileInput.files[0];
      if (f && pendingUploadKey) handleUpload(pendingUploadKey, f);
      fileInput.value = '';
    });
    $('#upload-grid').addEventListener('click', function (e) {
      var btn = e.target.closest ? e.target.closest('button[data-action]') : null;
      if (!btn) return;
      var key = btn.getAttribute('data-key'), action = btn.getAttribute('data-action');
      if (action === 'upload') { pendingUploadKey = key; fileInput.click(); }
      else if (action === 'revert') revertSlot(key);
    });
    $('#chroma-tol').addEventListener('input', function () { $('#chroma-tol-out').textContent = this.value; });

    // AI
    $('#ai-desc').addEventListener('input', function () { state.description = this.value; updatePromptPreview(); });
    $('#btn-copy-prompts').addEventListener('click', copyPrompts);
    $('#btn-save-prompts').addEventListener('click', savePromptsTxt);
    $$('input[name="ai-mode"]').forEach(function (r) {
      r.addEventListener('change', function () {
        var mode = $('input[name="ai-mode"]:checked').value;
        $('#ai-local-fields').hidden = mode !== 'local_sd';
        $('#ai-openai-fields').hidden = mode !== 'openai';
        var btn = $('#btn-ai-generate');
        btn.textContent = mode === 'prompt_only' ? '프롬프트 복사' : (mode === 'local_sd' ? '로컬 SD로 생성' : 'OpenAI 호환 API로 생성');
      });
    });
    $('#btn-ai-generate').addEventListener('click', function () { aiGenerate(); });
    window.addEventListener('pagehide', function () {
      var k = $('#openai-key'); if (k) k.value = ''; // 메모리에도 남기지 않음
    });

    // VRM
    var drop = $('#vrm-drop'), vrmFile = $('#vrm-file');
    drop.addEventListener('click', function () { vrmFile.click(); });
    drop.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); vrmFile.click(); }
    });
    drop.addEventListener('dragover', function (e) { e.preventDefault(); drop.classList.add('dragover'); });
    drop.addEventListener('dragleave', function () { drop.classList.remove('dragover'); });
    drop.addEventListener('drop', function (e) {
      e.preventDefault(); drop.classList.remove('dragover');
      var f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
      if (f) handleVrmFile(f);
    });
    vrmFile.addEventListener('change', function () {
      var f = vrmFile.files && vrmFile.files[0];
      if (f) handleVrmFile(f);
      vrmFile.value = '';
    });
    $('#btn-vrm-3d').addEventListener('click', function () { startThreePreview(); });

    // 탭
    $$('.tab-btn').forEach(function (b) {
      b.addEventListener('click', function () { selectTab(b.getAttribute('data-tab')); });
    });
    $('.tabbar').addEventListener('keydown', function (e) {
      var tabs = $$('.tab-btn');
      var cur = tabs.indexOf(document.activeElement);
      if (cur < 0) return;
      var next = -1;
      if (e.key === 'ArrowRight') next = (cur + 1) % tabs.length;
      else if (e.key === 'ArrowLeft') next = (cur - 1 + tabs.length) % tabs.length;
      else if (e.key === 'Home') next = 0;
      else if (e.key === 'End') next = tabs.length - 1;
      if (next >= 0) { e.preventDefault(); selectTab(tabs[next].getAttribute('data-tab'), true); }
    });
    var navVrm = $('#nav-vrm');
    if (navVrm) navVrm.addEventListener('click', function (e) {
      e.preventDefault();
      selectTab('vrm');
      $('#panel-vrm').scrollIntoView({ behavior: reducedMotion.matches ? 'auto' : 'smooth', block: 'start' });
    });
  }

  function clamp01(v) { v = Number(v); if (!isFinite(v)) v = 0; return v < 0 ? 0 : v > 1 ? 1 : v; }
  function pickOne(list) { return list[Math.floor(Math.random() * list.length)].value; }
  function randomize() {
    var accPool = R.OPTIONS.accessories.map(function (o) { return o.value; });
    var acc = accPool.filter(function () { return Math.random() < 0.32; });
    if (acc.length > 2) acc = acc.slice(0, 2);
    state = R.normalizeState({
      name: state.name,
      description: state.description,
      skin: pickOne(R.SKIN_PRESETS),
      hair: pickOne(R.HAIR_PRESETS),
      eyeColor: pickOne(R.EYE_PRESETS),
      face: pickOne(R.OPTIONS.face),
      bangs: pickOne(R.OPTIONS.bangs),
      backHair: pickOne(R.OPTIONS.backHair),
      eyeShape: pickOne(R.OPTIONS.eyeShape),
      brow: pickOne(R.OPTIONS.brow),
      outfit: pickOne(R.OPTIONS.outfit),
      accessories: acc,
      blush: Math.random() < 0.7,
      blushLevel: Math.round((0.3 + Math.random() * 0.6) * 100) / 100,
      bg: state.bg,
      bgColor: state.bgColor
    });
    $('#avatar-name').value = state.name;
    markGeneratedDirty();
    refreshAll();
    setStatus(exportStatus, '랜덤 캐릭터를 만들었어요. 마음에 들면 “ZIP으로 내보내기”를 누르세요.');
  }

  function init() {
    liveCanvas = $('#live-canvas');
    liveCtx = liveCanvas.getContext('2d');
    exportStatus = $('#export-status');
    genStatus = $('#gen-status');
    uploadStatus = $('#upload-status');
    promptStatus = $('#prompt-status');
    aiStatus = $('#ai-status');
    vrmStatus = $('#vrm-status');
    autoBlinkEl = $('#auto-blink');
    if (reducedMotion.matches) autoBlinkEl.checked = false;

    genCanvas = document.createElement('canvas');
    genCanvas.width = 512; genCanvas.height = 512;
    genCtx = genCanvas.getContext('2d');

    buildOptionGroups();
    buildSwatches();
    buildSpriteGrids();
    bindEvents();
    updatePromptPreview();
    updateControls();
    refreshAll();

    // 테스트/자동화용 읽기 위주 핸들 (앱 동작에는 영향 없음)
    window.AvatarStudio = {
      getState: function () { return JSON.parse(JSON.stringify(state)); },
      getPreviewKey: function () { return previewKey; },
      getSlots: function () {
        var o = {};
        ALL_12_IDS.forEach(function (k) { o[k] = { source: slots[k].source, hasBlob: !!slots[k].blob, size: slots[k].blob ? slots[k].blob.size : 0 }; });
        return o;
      },
      buildManifest: function () { return buildManifest(state); },
      getSlotBlob: function (k) { return ensureSlotBlob(k); },
      generatePromptSet: generatePromptSet,
      promptsToText: promptsToText,
      selectTab: selectTab,
      setPreviewKey: function (k) { if (slots[k]) { previewKey = k; refreshAll(); } },
      generate12: generate12,
      exportZip: exportZip
    };
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
