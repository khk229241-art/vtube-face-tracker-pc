/* Avatar Studio v3 — 메인 앱 로직
 * 직접 업로드(크로마키·1px 디스필·512/1024 정규화) → 12종 슬롯 + manifest.json ZIP 내보내기
 * · 감정 12종 그리드 · 선택형 AI(프롬프트 v2/로컬 SD/OpenAI 호환) · 3D VRM 점검
 * 내장 코드 도형 제작기(파츠·색상·렌더러)는 v3에서 완전히 걷어냈습니다.
 * 외부 서버를 쓰지 않으며, AI 생성·3D 미리보기는 사용자가 버튼을 누를 때만 동작한다.
 */
(function () {
  'use strict';

  var Z = window.ZipBuilder;
  var V = window.VRMInspector;
  var APP_VERSION = '3.0.0';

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

  // ---------------------------------------------------------------- vtube-face-tracker-pc 호환 상수
  // tracker_core/emotion_engine.py: SPRITE_KEYS_12 / EMOTIONS, avatar_studio.py: EXPRESSION_PROMPTS 와 동일
  var ALL_12_IDS = [
    'idle_open', 'blink_closed', 'talk_open', 'blink_talk',
    'happy', 'sad', 'angry', 'surprised', 'shy', 'sleepy', 'wink_left', 'wink_right'
  ];
  var EMOTIONS_9 = ['neutral', 'happy', 'sad', 'angry', 'surprised', 'shy', 'sleepy', 'wink_left', 'wink_right'];
  var SPRITE_META = {
    idle_open: { label: '무표정 (눈 뜸)', emotion: 'neutral', role: 'idle' },
    blink_closed: { label: '깜빡임 (눈 감음)', emotion: 'neutral', role: 'blink' },
    talk_open: { label: '말하기 (입 열림)', emotion: 'neutral', role: 'talk' },
    blink_talk: { label: '깜빡이며 말하기', emotion: 'neutral', role: 'blink_talk' },
    happy: { label: '기쁨', emotion: 'happy', role: 'emotion' },
    sad: { label: '슬픔', emotion: 'sad', role: 'emotion' },
    angry: { label: '화남', emotion: 'angry', role: 'emotion' },
    surprised: { label: '놀람', emotion: 'surprised', role: 'emotion' },
    shy: { label: '수줍음', emotion: 'shy', role: 'emotion' },
    sleepy: { label: '졸림', emotion: 'sleepy', role: 'emotion' },
    wink_left: { label: '왼눈 윙크', emotion: 'wink_left', role: 'emotion' },
    wink_right: { label: '오른눈 윙크', emotion: 'wink_right', role: 'emotion' }
  };

  // ---------------------------------------------------------------- 프롬프트 v2 (tracker_core/avatar_studio.py 와 동일)
  var STYLE_SUFFIX = 'high quality anime illustration, cel shaded, glossy eyes, clean lineart, live2d-ready bust portrait, front-facing, same character, identical hairstyle and outfit, centered, flat plain solid #00FF00 green-screen background, crisp details, vibrant colors, no text';
  var NEGATIVE_PROMPT = 'multiple characters, different outfit, different hairstyle, cropped head, cut-off hair, blurry, lowres, text, watermark, signature, busy background, extra limbs, realistic photo, 3d render, green color spill, muddy eyes';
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

  // avatar_studio.py: build_pngtuber_manifest(name, description, present_ids) 와 키·값이 같은 manifest
  // presentIds 가 없으면 12종 전체, 일부만 있으면 그 슬롯만 sprites/emotion_sprites 에 담는다.
  function buildManifest(presentIds) {
    var hasFilter = !!(presentIds && presentIds.length);
    var present = {};
    (presentIds || []).forEach(function (k) { present[k] = true; });
    var sprites = ALL_12_IDS.filter(function (k) { return !hasFilter || present[k]; }).map(function (k) {
      return { key: k, file: k + '.png', emotion: SPRITE_META[k].emotion, role: SPRITE_META[k].role };
    });
    var emotionSprites = {
      neutral: { open: 'idle_open', blink: 'blink_closed', talk: 'talk_open', blink_talk: 'blink_talk' }
    };
    ALL_12_IDS.slice(4).forEach(function (k) {
      if (hasFilter && !present[k]) return;
      emotionSprites[SPRITE_META[k].emotion] = { open: k, blink: k };
    });
    return {
      version: 1,
      name: String(state.name || '').trim() || 'My PNGTuber',
      description: String(state.description || ''),
      generated_by: 'vtube-face-tracker-pc avatar_studio',
      sprite_count: sprites.length,
      sprites: sprites,
      emotion_sprites: emotionSprites,
      emotion_order: EMOTIONS_9.slice(),
      veadotube_mini_hint: {
        idle: 'idle_open.png',
        talking: 'talk_open.png',
        blink: 'blink_closed.png (또는 blink_talk.png)',
        extra_emotions: 'happy / sad / angry / surprised / shy / sleepy / wink_left / wink_right (선택)'
      }
    };
  }

  // ---------------------------------------------------------------- 상태
  var state = { name: '', description: '' };
  var slots = {};
  ALL_12_IDS.forEach(function (k) { slots[k] = { blob: null, url: null, rawBlob: null, chroma: false, img: null }; });
  var previewKey = 'idle_open';
  var busy = false;
  var spriteCanvases = {};
  var uploadCanvases = {};
  var pendingUploadKey = null;
  var outputSize = 512;      // 512(기본·호환) | 1024(고화질)
  var stateRev = 0;          // 미리보기 캐시 무효화용

  // 살아있는 미리보기 움직임 (호흡 · 미세 고개 기울기 · 말하기 바운스)
  var motion = { breath: true, bounce: false, level: 0.6 };
  var motionRaf = null;
  var blinkOverrideKey = null;
  var liveCache = { key: null, src: null, canvas: null };

  var liveCanvas, liveCtx;
  var exportStatus, genStatus, uploadStatus, promptStatus, aiStatus, vrmStatus;
  var autoBlinkEl, blinkTimer = null, blinkOffTimer = null;
  var reducedMotion = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };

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

  function uploadedKeys() {
    return ALL_12_IDS.filter(function (k) { return !!slots[k].blob; });
  }
  function hasUploaded() { return uploadedKeys().length > 0; }
  function firstEmptyKey() {
    for (var i = 0; i < ALL_12_IDS.length; i++) if (!slots[ALL_12_IDS[i]].blob) return ALL_12_IDS[i];
    return null;
  }
  function normalizePreview() {
    if ((!slots[previewKey] || !slots[previewKey].img)) {
      var first = uploadedKeys()[0];
      if (first) previewKey = first;
    }
  }
  function activeKey() {
    if (blinkOverrideKey && slots[blinkOverrideKey] && slots[blinkOverrideKey].img) return blinkOverrideKey;
    return previewKey;
  }

  // ---------------------------------------------------------------- 카드 / 그리드
  function spriteCardHtml(key, kind) {
    var label = SPRITE_META[key].label;
    var thumbBtn = kind === 'sprites'
      ? '<button class="sprite-thumb" type="button" data-action="preview" data-key="' + key + '" aria-label="' + esc(label) + ' 미리보기로 보기"><canvas width="256" height="256" aria-hidden="true"></canvas></button>'
      : '<div class="sprite-thumb"><canvas width="256" height="256" aria-hidden="true"></canvas></div>';
    var actions = kind === 'sprites'
      ? '<button class="btn btn-light btn-mini" type="button" data-action="download" data-key="' + key + '">PNG 저장</button>'
      : '<button class="btn btn-light btn-mini" type="button" data-action="upload" data-key="' + key + '">PNG 업로드</button>' +
        '<button class="btn btn-light btn-mini" type="button" data-action="clear" data-key="' + key + '" hidden>비우기</button>';
    return thumbBtn +
      '<div class="sprite-info">' +
        '<p class="sprite-name">' + esc(label) + '</p>' +
        '<p class="sprite-key"><code>' + key + '</code></p>' +
        '<div class="sprite-badges"><span class="badge badge-warn" data-badge="state">누락 · 비어 있음</span></div>' +
      '</div>' +
      '<div class="sprite-actions">' + actions + '</div>';
  }

  function buildSpriteGrids() {
    var sgrid = $('#sprite-grid'), ugrid = $('#upload-grid');
    ALL_12_IDS.forEach(function (key) {
      var card = document.createElement('article');
      card.className = 'sprite-card is-empty';
      card.setAttribute('data-key', key);
      card.innerHTML = spriteCardHtml(key, 'sprites');
      sgrid.appendChild(card);
      spriteCanvases[key] = $('canvas', card);

      var ucard = document.createElement('article');
      ucard.className = 'sprite-card is-empty';
      ucard.setAttribute('data-key', key);
      ucard.innerHTML = spriteCardHtml(key, 'upload');
      ugrid.appendChild(ucard);
      uploadCanvases[key] = $('canvas', ucard);
    });
  }

  // ---------------------------------------------------------------- 상태 → 화면
  function updateControls() {
    var nameInput = $('#avatar-name');
    if (nameInput && document.activeElement !== nameInput && nameInput.value !== state.name) nameInput.value = state.name;
  }

  function updateEmptyState() {
    var has = hasUploaded();
    var empty = $('#preview-empty');
    if (empty) empty.hidden = has;
    if (liveCanvas) liveCanvas.hidden = !has;
    var frame = $('#preview-frame');
    if (frame) frame.classList.toggle('is-empty', !has);
  }

  function updateExportMeta() {
    var meta = $('#export-meta');
    if (!meta) return;
    var n = uploadedKeys().length;
    meta.textContent = n
      ? ('업로드한 ' + n + '/12장 PNG(' + outputSize + '×' + outputSize + ') + manifest.json')
      : ('아직 올린 이미지가 없어요 · ' + outputSize + '×' + outputSize + ' PNG + manifest.json');
  }

  function ensureLiveCache(key) {
    var slot = slots[key];
    if (!slot || !slot.img) return null;
    if (liveCache.canvas && liveCache.key === key && liveCache.src === slot.url) return liveCache.canvas;
    var c = liveCache.canvas || document.createElement('canvas');
    c.width = 512; c.height = 512;
    var x = c.getContext('2d');
    x.setTransform(1, 0, 0, 1, 0, 0);
    x.clearRect(0, 0, 512, 512);
    x.drawImage(slot.img, 0, 0, 512, 512);
    liveCache.key = key; liveCache.src = slot.url;
    return c;
  }

  function updatePreviewLabel(key) {
    var labelEl = $('#preview-label');
    if (!labelEl) return;
    if (!hasUploaded()) { labelEl.textContent = '이미지 없음'; return; }
    var k = (key && slots[key] && slots[key].img) ? key : previewKey;
    if (!slots[k] || !slots[k].img) { labelEl.textContent = '이미지 없음'; return; }
    labelEl.textContent = SPRITE_META[k].label + ' · 업로드';
  }

  function drawLiveKey(key) {
    var bmp = ensureLiveCache(key);
    liveCtx.setTransform(1, 0, 0, 1, 0, 0);
    liveCtx.clearRect(0, 0, 512, 512);
    if (bmp) liveCtx.drawImage(bmp, 0, 0, 512, 512);
    updatePreviewLabel(key);
  }

  // ---------------------------------------------------------------- 실시간 움직임 미리보기
  function motionActive() {
    return !reducedMotion.matches && (motion.breath || motion.bounce) && motion.level > 0.001 &&
      !!(slots[previewKey] && slots[previewKey].img);
  }
  function drawLiveFrame(tSec) {
    var key = activeKey();
    var bmp = ensureLiveCache(key);
    if (!bmp) return;
    var lvl = motion.level;
    var dy = 0, sx = 1, sy = 1, rot = 0;
    if (motion.breath) {
      var ph = tSec * (2 * Math.PI / 4.4);
      var s = Math.sin(ph);
      dy += -4.2 * s * lvl;
      sx += 0.012 * s * lvl;
      sy += 0.016 * s * lvl;
    }
    rot += Math.sin(tSec * (2 * Math.PI / 7.3)) * 0.011 * lvl;
    if (motion.bounce) {
      var bp = tSec * (2 * Math.PI / 0.46);
      var hop = Math.pow(Math.abs(Math.sin(bp)), 1.4);
      dy += -12 * hop * lvl;
      sy -= 0.035 * (1 - hop) * lvl;
      sx += 0.022 * (1 - hop) * lvl;
    }
    liveCtx.setTransform(1, 0, 0, 1, 0, 0);
    liveCtx.clearRect(0, 0, 512, 512);
    liveCtx.translate(256, 400 + dy);
    liveCtx.rotate(rot);
    liveCtx.scale(sx, sy);
    liveCtx.translate(-256, -400);
    liveCtx.drawImage(bmp, 0, 0, 512, 512);
    liveCtx.setTransform(1, 0, 0, 1, 0, 0);
  }
  function startMotionLoop() {
    if (motionRaf != null || !motionActive()) return;
    var start = performance.now();
    var tick = function (now) {
      if (!motionActive()) { motionRaf = null; drawLiveKey(activeKey()); return; }
      drawLiveFrame((now - start) / 1000);
      motionRaf = requestAnimationFrame(tick);
    };
    motionRaf = requestAnimationFrame(tick);
  }
  function stopMotionLoop() {
    if (motionRaf != null) { cancelAnimationFrame(motionRaf); motionRaf = null; }
  }
  function updateMotionControls() {
    var breathEl = $('#motion-breath'), bounceEl = $('#motion-bounce'), lvlEl = $('#motion-level');
    if (!breathEl) return;
    var reduced = !!reducedMotion.matches;
    breathEl.disabled = reduced; bounceEl.disabled = reduced; lvlEl.disabled = reduced;
    if (autoBlinkEl) { autoBlinkEl.disabled = reduced; if (reduced) autoBlinkEl.checked = false; }
    breathEl.checked = !reduced && motion.breath;
    bounceEl.checked = !reduced && motion.bounce;
    var lvl = Math.round(motion.level * 100);
    lvlEl.value = String(lvl);
    var out = $('#motion-level-out'); if (out) out.textContent = String(lvl);
    var hint = $('#motion-hint');
    if (hint) {
      hint.textContent = reduced
        ? '운영체제의 ‘동작 줄이기(prefers-reduced-motion)’ 설정을 따르고 있어 움직임을 자동으로 멈췄어요.'
        : (hasUploaded()
          ? '호흡·미세 고개 기울기로 살아 움직여요. ‘말하기 바운스’를 켜면 말할 때처럼 통통 튀어요.'
          : '이미지를 올리면 호흡·미세 고개 기울기·말하기 바운스 미리보기가 여기에 움직여요.');
    }
  }
  function refreshMotion() {
    updateMotionControls();
    if (motionActive()) startMotionLoop();
    else { stopMotionLoop(); drawLiveKey(activeKey()); }
  }
  function drawLiveNow() {
    if (motionActive()) startMotionLoop();
    else {
      stopMotionLoop();
      var k = activeKey();
      if (slots[k] && slots[k].img) drawLiveKey(k);
      else {
        liveCtx.setTransform(1, 0, 0, 1, 0, 0);
        liveCtx.clearRect(0, 0, 512, 512);
      }
    }
    updatePreviewLabel(activeKey());
  }

  function drawThumb(ctx, key, size) {
    var slot = slots[key];
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, size, size);
    if (slot.img) ctx.drawImage(slot.img, 0, 0, size, size);
  }

  function drawGridThumbs() {
    ALL_12_IDS.forEach(function (key) {
      if (spriteCanvases[key]) drawThumb(spriteCanvases[key].getContext('2d'), key, 256);
      if (uploadCanvases[key]) drawThumb(uploadCanvases[key].getContext('2d'), key, 256);
    });
  }

  function slotBadge(slot) {
    if (slot.blob) return { text: '업로드됨 · ' + outputSize + '×' + outputSize, cls: 'badge badge-upload' };
    return { text: '누락 · 비어 있음', cls: 'badge badge-warn' };
  }

  function updateSlotBadges() {
    ALL_12_IDS.forEach(function (key) {
      var b = slotBadge(slots[key]);
      var uploaded = !!slots[key].blob;
      $$('.sprite-card[data-key="' + key + '"]').forEach(function (card) {
        var badge = $('[data-badge="state"]', card);
        if (badge) { badge.textContent = b.text; badge.className = b.cls; }
        card.classList.toggle('is-empty', !uploaded);
        var inSprite = card.parentNode && card.parentNode.id === 'sprite-grid';
        var inUpload = card.parentNode && card.parentNode.id === 'upload-grid';
        if (inSprite) {
          card.classList.toggle('is-selected', uploaded && key === previewKey);
          var dl = $('button[data-action="download"]', card);
          if (dl) dl.disabled = !uploaded;
          var pv = $('button[data-action="preview"]', card);
          if (pv) pv.disabled = !uploaded;
        }
        if (inUpload) {
          var clr = $('button[data-action="clear"]', card);
          if (clr) clr.hidden = !uploaded;
        }
      });
    });
  }

  function refreshAll() {
    stateRev++;
    updateControls();
    normalizePreview();
    if (!slots[blinkOverrideKey] || !slots[blinkOverrideKey].img) blinkOverrideKey = null;
    updateEmptyState();
    drawGridThumbs();
    updateSlotBadges();
    updateMotionControls();
    updateExportMeta();
    drawLiveNow();
    scheduleBlink();
  }

  // ---------------------------------------------------------------- 자동 깜빡임 (idle_open ↔ blink_closed 둘 다 올렸을 때만)
  function stopBlink() {
    clearTimeout(blinkTimer); clearTimeout(blinkOffTimer);
    blinkTimer = null; blinkOffTimer = null;
  }
  function scheduleBlink() {
    stopBlink();
    if (reducedMotion.matches || !autoBlinkEl || !autoBlinkEl.checked) return;
    if (previewKey !== 'idle_open') return;
    if (!slots.idle_open.img || !slots.blink_closed.img) return;
    blinkTimer = setTimeout(function () {
      blinkOverrideKey = 'blink_closed';
      if (motionRaf == null) drawLiveKey('blink_closed');
      blinkOffTimer = setTimeout(function () {
        blinkOverrideKey = null;
        if (motionRaf == null) drawLiveKey(previewKey);
        scheduleBlink();
      }, 150);
    }, 3200);
  }

  // ---------------------------------------------------------------- PNG / ZIP
  function canvasToBlob(canvas) {
    return new Promise(function (resolve, reject) {
      canvas.toBlob(function (blob) {
        if (blob) resolve(blob); else reject(new Error('PNG 변환에 실패했어요'));
      }, 'image/png');
    });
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

  function exportZip() {
    if (busy) return Promise.resolve();
    var keys = uploadedKeys();
    if (!keys.length) {
      setStatus(exportStatus, '먼저 이미지를 올려 주세요 — ‘직접 업로드’ 탭에서 슬롯 PNG를 올리거나 미리보기의 “이미지 올리기”를 누르세요.', 'warn');
      return Promise.resolve();
    }
    busy = true;
    var btn = $('#btn-export-zip');
    setBusy(btn, true);
    setStatus(exportStatus, keys.length + '장 PNG와 manifest.json을 ZIP으로 묶는 중…');
    var files = [];
    var chain = Promise.resolve();
    keys.forEach(function (key) {
      chain = chain.then(function () {
        return slots[key].blob.arrayBuffer().then(function (ab) {
          var buf = new Uint8Array(ab);
          if (!(buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4E && buf[3] === 0x47)) {
            throw new Error(key + ' 이미지가 PNG가 아니에요');
          }
          files.push({ name: key + '.png', data: buf });
        });
      });
    });
    return chain.then(function () {
      files.push({ name: 'manifest.json', data: JSON.stringify(buildManifest(keys), null, 2) });
      var zip = Z.buildZip(files);
      downloadBlob(new Blob([zip], { type: 'application/zip' }), 'avatar-studio-pack.zip');
      updateSlotBadges(); drawGridThumbs(); drawLiveNow();
      var missing = ALL_12_IDS.length - keys.length;
      var head = missing
        ? ('ZIP 내보내기 완료 · 일부 ' + keys.length + '/12장 PNG(' + outputSize + '×' + outputSize + ') + manifest.json')
        : ('ZIP 내보내기 완료 · 12장 전체 PNG(' + outputSize + '×' + outputSize + ') + manifest.json');
      var tail = missing ? ' · 아직 비어 있는 ' + missing + '개 슬롯은 빠졌어요(빠진 슬롯은 manifest에도 표시돼요).' : '';
      setStatus(exportStatus, head + ' · ' + fmtBytes(zip.byteLength) + tail + ' 압축을 풀어 tracker의 output\\pngtuber 폴더에 넣으세요.', 'ok');
    }).catch(function (e) {
      setStatus(exportStatus, '내보내기 실패: ' + ((e && e.message) || e), 'err');
    }).then(function () {
      busy = false; setBusy(btn, false);
    });
  }

  function downloadOne(key) {
    if (!slots[key].blob) {
      setStatus(genStatus, SPRITE_META[key].label + ' 슬롯은 아직 비어 있어요 — ‘직접 업로드’ 탭에서 먼저 올려 주세요.', 'warn');
      return;
    }
    downloadBlob(slots[key].blob, key + '.png');
    setStatus(genStatus, key + '.png 저장 완료 (' + fmtBytes(slots[key].blob.size) + ')', 'ok');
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

  function removeChroma(ctx, size) {
    var keyHex = $('#chroma-color').value || '#00FF00';
    var tol = Math.max(0, Math.min(150, Number($('#chroma-tol').value) || 0));
    var despillEl = $('#chroma-despill');
    var despill = !despillEl || despillEl.checked;
    var kr = parseInt(keyHex.slice(1, 3), 16) || 0;
    var kg = parseInt(keyHex.slice(3, 5), 16) || 0;
    var kb = parseInt(keyHex.slice(5, 7), 16) || 0;
    var imgData = ctx.getImageData(0, 0, size, size);
    var d = imgData.data;
    var w = size, h = size;
    // 1) 색상 거리(유클리드) 허용 오차로 배경 제거
    for (var i = 0; i < d.length; i += 4) {
      if (d[i + 3] === 0) continue;
      var dr = d[i] - kr, dg = d[i + 1] - kg, db = d[i + 2] - kb;
      var dist = Math.sqrt(dr * dr + dg * dg + db * db);
      if (dist <= tol) d[i + 3] = 0;
    }
    // 2) 가장자리 1px 디스필: 투명 픽셀에 닿은 경계 1px의 배경색 번짐을 중화
    if (despill) {
      var snap = new Uint8ClampedArray(d);
      for (var y = 0; y < h; y++) {
        for (var x = 0; x < w; x++) {
          var p = (y * w + x) * 4;
          if (snap[p + 3] === 0) continue;
          var edge = false;
          if (x > 0 && snap[p - 4 + 3] === 0) edge = true;
          else if (x < w - 1 && snap[p + 4 + 3] === 0) edge = true;
          else if (y > 0 && snap[p - w * 4 + 3] === 0) edge = true;
          else if (y < h - 1 && snap[p + w * 4 + 3] === 0) edge = true;
          if (!edge) continue;
          var r = snap[p], g = snap[p + 1], b = snap[p + 2];
          if (kg > kr && kg > kb) {
            var gm = Math.max(r, b);
            if (g > gm) g = gm + Math.round((g - gm) * 0.08);
          } else if (kb > kr && kb > kg) {
            var bm = Math.max(r, g);
            if (b > bm) b = bm + Math.round((b - bm) * 0.08);
          } else if (kr > kg && kr > kb) {
            var rm = Math.max(g, b);
            if (r > rm) r = rm + Math.round((r - rm) * 0.08);
          }
          d[p] = r; d[p + 1] = g; d[p + 2] = b;
        }
      }
    }
    ctx.putImageData(imgData, 0, 0);
  }

  function normalizeToPng(sourceBlob, applyChroma, size) {
    var outSize = size || outputSize || 512;
    return loadImageFromBlob(sourceBlob).then(function (img) {
      var w = img.naturalWidth || img.width, h = img.naturalHeight || img.height;
      if (!w || !h) throw new Error('이미지 크기를 읽을 수 없어요');
      var c = document.createElement('canvas');
      c.width = outSize; c.height = outSize;
      var ctx = c.getContext('2d');
      ctx.clearRect(0, 0, outSize, outSize);
      var scale = Math.min(outSize / w, outSize / h);
      var dw = w * scale, dh = h * scale;
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(img, (outSize - dw) / 2, (outSize - dh) / 2, dw, dh);
      if (applyChroma) removeChroma(ctx, outSize);
      return canvasToBlob(c);
    });
  }

  function installUploaded(key, outBlob, meta) {
    var prev = slots[key];
    if (prev && prev.url) URL.revokeObjectURL(prev.url);
    var url = URL.createObjectURL(outBlob);
    return loadImageFromUrl(url).then(function (img) {
      slots[key] = {
        blob: outBlob, url: url,
        rawBlob: (meta && meta.rawBlob) || null,
        chroma: !!(meta && meta.chroma),
        img: img
      };
      if (!meta || meta.setPreview !== false) previewKey = key;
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
    var despill = $('#chroma-despill').checked;
    return normalizeToPng(file, useChroma, outputSize).then(function (outBlob) {
      return installUploaded(key, outBlob, { rawBlob: file, chroma: useChroma }).then(function () {
        setStatus(uploadStatus, key + ' 슬롯에 올렸어요' + (useChroma ? ' (크로마키' + (despill ? ' + 1px 디스필' : '') + ' 적용)' : '') + ' · ' + outputSize + '×' + outputSize + ' PNG', 'ok');
      });
    }).catch(function (e) {
      setStatus(uploadStatus, '업로드 실패: ' + ((e && e.message) || e), 'err');
    });
  }

  function clearSlot(key) {
    if (!slots[key].blob) return;
    if (slots[key].url) URL.revokeObjectURL(slots[key].url);
    slots[key] = { blob: null, url: null, rawBlob: null, chroma: false, img: null };
    if (previewKey === key) blinkOverrideKey = null;
    refreshAll();
    setStatus(uploadStatus, key + ' 슬롯을 비웠어요.');
  }

  // ---------------------------------------------------------------- 출력 해상도 (512 / 1024)
  function applyOutputSize(size) {
    var next = Number(size) === 1024 ? 1024 : 512;
    var sel = $('#export-size');
    if (sel && sel.value !== String(next)) sel.value = String(next);
    if (next === outputSize) return Promise.resolve();
    outputSize = next;
    var keepPreview = previewKey;
    var chain = Promise.resolve();
    uploadedKeys().forEach(function (k) {
      chain = chain.then(function () {
        var cur = slots[k];
        if (!cur.rawBlob) return null;
        return normalizeToPng(cur.rawBlob, !!cur.chroma, outputSize).then(function (blob) {
          return installUploaded(k, blob, { rawBlob: cur.rawBlob, chroma: cur.chroma, setPreview: false });
        });
      });
    });
    return chain.then(function () {
      previewKey = keepPreview;
      refreshAll();
      setStatus(exportStatus, '출력 해상도를 ' + outputSize + '×' + outputSize + '로 바꿨어요. “ZIP으로 내보내기”를 누르면 새 해상도로 만들어져요.');
    }).catch(function (e) {
      setStatus(exportStatus, '해상도 변경 중 오류: ' + ((e && e.message) || e), 'err');
    });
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
          return normalizeToPng(blob, useChroma, outputSize).then(function (out) {
            return installUploaded(item.id, out, { rawBlob: blob, chroma: useChroma }).then(function () {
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

    $('#vrm-expr-title').textContent = '표정 목록 (' + rep.expressions.length + '개)';
    var exprs = $('#vrm-expressions');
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
    $('#avatar-name').addEventListener('input', function () { state.name = this.value; });

    $('#btn-export-zip').addEventListener('click', function () { exportZip(); });

    $('#btn-empty-upload').addEventListener('click', function () {
      pendingUploadKey = firstEmptyKey() || previewKey;
      uploadFileInput.click();
    });

    autoBlinkEl.addEventListener('change', function () {
      if (this.checked) scheduleBlink();
      else { stopBlink(); blinkOverrideKey = null; if (motionRaf == null) drawLiveKey(previewKey); }
    });
    if (reducedMotion.addEventListener) reducedMotion.addEventListener('change', function () {
      if (reducedMotion.matches) stopBlink();
      refreshMotion();
      scheduleBlink();
    });

    // 실시간 움직임 미리보기 컨트롤
    $('#motion-breath').addEventListener('change', function () { motion.breath = this.checked; refreshMotion(); });
    $('#motion-bounce').addEventListener('change', function () { motion.bounce = this.checked; refreshMotion(); });
    $('#motion-level').addEventListener('input', function () {
      motion.level = clamp01(Number(this.value) / 100);
      $('#motion-level-out').textContent = this.value;
      refreshMotion();
    });

    // 출력 해상도
    $('#export-size').addEventListener('change', function () { applyOutputSize(Number(this.value)); });

    // 감정 12종 그리드
    $('#sprite-grid').addEventListener('click', function (e) {
      var btn = e.target.closest ? e.target.closest('button[data-action]') : null;
      if (!btn || btn.disabled) return;
      var key = btn.getAttribute('data-key'), action = btn.getAttribute('data-action');
      if (action === 'preview') {
        if (!slots[key].blob) return;
        previewKey = key;
        refreshAll();
        setStatus(genStatus, SPRITE_META[key].label + ' 슬롯을 미리보기로 보여 주고 있어요.', 'ok');
      } else if (action === 'download') {
        downloadOne(key);
      }
    });

    // 업로드
    uploadFileInput.addEventListener('change', function () {
      var f = uploadFileInput.files && uploadFileInput.files[0];
      if (f && pendingUploadKey) handleUpload(pendingUploadKey, f);
      uploadFileInput.value = '';
    });
    var ugrid = $('#upload-grid');
    ugrid.addEventListener('click', function (e) {
      var btn = e.target.closest ? e.target.closest('button[data-action]') : null;
      if (!btn) return;
      var key = btn.getAttribute('data-key'), action = btn.getAttribute('data-action');
      if (action === 'upload') { pendingUploadKey = key; uploadFileInput.click(); }
      else if (action === 'clear') clearSlot(key);
    });
    ugrid.addEventListener('dragover', function (e) {
      var card = e.target.closest ? e.target.closest('.sprite-card') : null;
      if (!card) return;
      e.preventDefault();
      if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
      card.classList.add('dragover');
    });
    ugrid.addEventListener('dragleave', function (e) {
      var card = e.target.closest ? e.target.closest('.sprite-card') : null;
      if (card) card.classList.remove('dragover');
    });
    ugrid.addEventListener('drop', function (e) {
      var card = e.target.closest ? e.target.closest('.sprite-card') : null;
      if (!card) return;
      e.preventDefault();
      card.classList.remove('dragover');
      var f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
      if (f) handleUpload(card.getAttribute('data-key'), f);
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

    // 3D VRM 웹 스테이지 보조 버튼 (../vrm-stage.html)
    var vrmStageBtn = $('#btn-vrm-stage');
    if (vrmStageBtn) {
      var dirPath = location.pathname.replace(/[^/]*$/, '');
      var inStudioDir = /\/avatar-studio\/$/.test(dirPath);
      var fileProto = location.protocol === 'file:';
      var definitelyStandalone = !inStudioDir;
      if (definitelyStandalone) {
        var hintEl = $('#vrm-stage-hint');
        if (hintEl) hintEl.textContent = '지금은 단독 폴더로 열려 ../vrm-stage.html 파일이 없어요. tracker ZIP의 docs\\avatar-studio\\ 폴더에서 열면 3D 웹 스테이지로 바로 연결돼요.';
      }
      vrmStageBtn.addEventListener('click', function (e) {
        if (definitelyStandalone) {
          e.preventDefault();
          setStatus(vrmStatus, '오프라인 단독 실행에서는 3D VRM 웹 스테이지(../vrm-stage.html)가 함께 있지 않아 열 수 없어요. tracker ZIP의 docs\\avatar-studio\\ 폴더에서 열면 바로 연결돼요 · 웹: https://khk229241-art.github.io/vtube-face-tracker-pc/vrm-stage.html', 'warn');
        } else if (fileProto) {
          setStatus(vrmStatus, '오프라인 폴더에서 ../vrm-stage.html 을 여는 중이에요. 상위 폴더에 vrm-stage.html 이 없으면 열리지 않아요 — tracker ZIP의 docs\\avatar-studio\\ 폴더에서 열면 함께 들어 있어요.', 'warn');
        }
      });
    }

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

  var uploadFileInput = null;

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

    uploadFileInput = document.createElement('input');
    uploadFileInput.type = 'file';
    uploadFileInput.accept = 'image/png,image/jpeg,image/webp,image/*';
    uploadFileInput.hidden = true;
    uploadFileInput.id = 'upload-input';
    document.body.appendChild(uploadFileInput);

    buildSpriteGrids();
    bindEvents();
    updatePromptPreview();
    updateMotionControls();
    refreshAll();

    // 테스트/자동화용 읽기 위주 핸들 (앱 동작에는 영향 없음)
    window.AvatarStudio = {
      getVersion: function () { return APP_VERSION; },
      getState: function () { return JSON.parse(JSON.stringify(state)); },
      getPreviewKey: function () { return previewKey; },
      getSlots: function () {
        var o = {};
        ALL_12_IDS.forEach(function (k) { o[k] = { uploaded: !!slots[k].blob, hasBlob: !!slots[k].blob, size: slots[k].blob ? slots[k].blob.size : 0 }; });
        return o;
      },
      getUploadedKeys: uploadedKeys,
      buildManifest: function (presentIds) { return buildManifest(presentIds || uploadedKeys()); },
      getSlotBlob: function (k) { return slots[k].blob ? Promise.resolve(slots[k].blob) : Promise.reject(new Error('비어 있는 슬롯이에요')); },
      generatePromptSet: generatePromptSet,
      promptsToText: promptsToText,
      selectTab: selectTab,
      getTabNames: function () { return $$('.tab-btn').map(function (b) { return b.getAttribute('data-tab'); }); },
      setPreviewKey: function (k) { if (slots[k] && slots[k].img) { previewKey = k; refreshAll(); } },
      exportZip: exportZip,
      getOutputSize: function () { return outputSize; },
      setOutputSize: function (s) { return applyOutputSize(Number(s)); },
      getMotion: function () {
        return {
          breath: motion.breath, bounce: motion.bounce, level: motion.level,
          active: motionActive(), running: motionRaf != null, reduced: !!reducedMotion.matches
        };
      },
      isMotionRunning: function () { return motionRaf != null; }
    };
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
