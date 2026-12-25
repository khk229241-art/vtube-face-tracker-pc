/* Avatar Studio — 2D PNGTuber 아바타 벡터 렌더러 (외부 라이브러리 0 · Canvas 2D)
 *
 * vtube-face-tracker-pc/tracker_core/emotion_engine.py · avatar_studio.py 와 100% 호환되는
 * 12종 스프라이트 키(idle_open, blink_closed, talk_open, blink_talk, happy, sad, angry,
 * surprised, shy, sleepy, wink_left, wink_right)를 512×512 PNG로 그릴 수 있는 순수 JS 2D 렌더러.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.AvatarRenderer = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var SIZE = 512;

  // emotion_engine.py: SPRITE_KEYS_12 (순서 동일)
  var SPRITE_KEYS_12 = [
    'idle_open', 'blink_closed', 'talk_open', 'blink_talk',
    'happy', 'sad', 'angry', 'surprised', 'shy', 'sleepy', 'wink_left', 'wink_right'
  ];
  // emotion_engine.py: EMOTIONS (순서 동일)
  var EMOTIONS_9 = ['neutral', 'happy', 'sad', 'angry', 'surprised', 'shy', 'sleepy', 'wink_left', 'wink_right'];

  // avatar_studio.py: EXPRESSION_PROMPTS 의 emotion / role 과 동일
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

  var SKIN_PRESETS = [
    { value: '#FFEBDD', label: '아주 밝음' },
    { value: '#FFE0C8', label: '밝은 살구' },
    { value: '#F6CDA8', label: '웜 베이지' },
    { value: '#E3AE85', label: '태닝' },
    { value: '#C98F63', label: '딥 브라운' }
  ];
  var HAIR_PRESETS = [
    { value: '#4A5BC7', label: '블루' },
    { value: '#7B5FD6', label: '퍼플' },
    { value: '#E06C9F', label: '핑크' },
    { value: '#F0A24A', label: '오렌지' },
    { value: '#5BC2A0', label: '민트' },
    { value: '#34343E', label: '블랙' },
    { value: '#8B5E3C', label: '브라운' },
    { value: '#E9E4DA', label: '실버' }
  ];
  var EYE_PRESETS = [
    { value: '#3F7BE0', label: '블루' },
    { value: '#8B6CF0', label: '퍼플' },
    { value: '#2FA36B', label: '그린' },
    { value: '#8B5E3C', label: '브라운' },
    { value: '#D9485F', label: '레드' },
    { value: '#D9A21B', label: '골드' },
    { value: '#34343E', label: '다크' }
  ];

  var OPTIONS = {
    face: [
      { value: 'round', label: '둥근' },
      { value: 'oval', label: '갸름한' },
      { value: 'soft', label: '부드러운 네모' },
      { value: 'sharp', label: '뾰족한 턱' }
    ],
    bangs: [
      { value: 'straight', label: '일자 앞머리' },
      { value: 'side', label: '옆 가르마' },
      { value: 'curtain', label: '중앙 커튼' },
      { value: 'hime', label: '히메컷' },
      { value: 'spiky', label: '삐죽 앞머리' },
      { value: 'swept', label: '넘긴 머리' }
    ],
    backHair: [
      { value: 'short', label: '숏컷' },
      { value: 'bob', label: '단발' },
      { value: 'long', label: '롱' },
      { value: 'twintails', label: '트윈테일' },
      { value: 'ponytail', label: '옆 포니테일' }
    ],
    eyeShape: [
      { value: 'round', label: '동그란' },
      { value: 'almond', label: '아몬드' },
      { value: 'sharp', label: '올라간 눈' },
      { value: 'droopy', label: '처진 눈' },
      { value: 'sparkle', label: '반짝 별' },
      { value: 'cat', label: '고양이 눈동자' }
    ],
    brow: [
      { value: 'soft', label: '부드러운 아치' },
      { value: 'straight', label: '일자 눈썹' },
      { value: 'thick', label: '굵은 눈썹' },
      { value: 'arch', label: '각진 아치' }
    ],
    outfit: [
      { value: 'sailor', label: '세일러 교복' },
      { value: 'hoodie', label: '후드티' },
      { value: 'shirt', label: '셔츠+넥타이' },
      { value: 'sweater', label: '니트' },
      { value: 'jacket', label: '자켓' }
    ],
    accessories: [
      { value: 'glasses', label: '안경' },
      { value: 'ribbon', label: '리본' },
      { value: 'catEars', label: '고양이귀' },
      { value: 'headphones', label: '헤드폰' },
      { value: 'halo', label: '후광' }
    ],
    bg: [
      { value: 'transparent', label: '투명' },
      { value: 'green', label: '초록 #00FF00' },
      { value: 'blue', label: '파랑 #0000FF' },
      { value: 'solid', label: '단색' }
    ]
  };

  var DEFAULT_STATE = {
    name: 'My PNGTuber',
    description: '',
    skin: '#FFE0C8',
    face: 'round',
    eyeShape: 'round',
    eyeColor: '#3F7BE0',
    brow: 'soft',
    hair: '#4A5BC7',
    bangs: 'straight',
    backHair: 'bob',
    outfit: 'sailor',
    accessories: [],
    blush: true,
    blushLevel: 0.6,
    bg: 'transparent',
    bgColor: '#F2F2F7'
  };

  // 12종 표정 → 눈/입/눈썹/볼터치/추가 효과
  // eyes: open | blink | happy | sad | angry | wide | shy | half | winkL | winkR
  var EXPR = {
    idle_open: { eyes: 'open', mouth: 'smile', brow: 'normal', blush: 0, extra: [] },
    blink_closed: { eyes: 'blink', mouth: 'smile', brow: 'normal', blush: 0, extra: [] },
    talk_open: { eyes: 'open', mouth: 'open', brow: 'normal', blush: 0, extra: [] },
    blink_talk: { eyes: 'blink', mouth: 'open', brow: 'normal', blush: 0, extra: [] },
    happy: { eyes: 'happy', mouth: 'bigSmile', brow: 'up', blush: 0.55, extra: ['sparkle'] },
    sad: { eyes: 'sad', mouth: 'frown', brow: 'sad', blush: 0.2, extra: ['tear'] },
    angry: { eyes: 'angry', mouth: 'frown', brow: 'angry', blush: 0.25, extra: ['anger'] },
    surprised: { eyes: 'wide', mouth: 'o', brow: 'upBig', blush: 0, extra: ['shock'] },
    shy: { eyes: 'shy', mouth: 'smallSmile', brow: 'sad', blush: 1, extra: ['blushLines'] },
    sleepy: { eyes: 'half', mouth: 'smallO', brow: 'normal', blush: 0.2, extra: [] },
    wink_left: { eyes: 'winkL', mouth: 'catSmile', brow: 'up', blush: 0.5, extra: ['sparkle'] },
    wink_right: { eyes: 'winkR', mouth: 'catSmile', brow: 'up', blush: 0.5, extra: ['sparkle'] }
  };

  // ---------------------------------------------------------------- 유틸
  function clamp01(v) { v = Number(v); if (!isFinite(v)) v = 0; return v < 0 ? 0 : v > 1 ? 1 : v; }
  function num(v, d) { v = Number(v); return isFinite(v) ? v : d; }
  function hexToRgb(hex) {
    var h = String(hex || '').trim().replace('#', '');
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    if (!/^[0-9a-fA-F]{6}$/.test(h)) return [136, 136, 136];
    return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
  }
  function toHex2(n) { var s = Math.max(0, Math.min(255, Math.round(n))).toString(16); return s.length < 2 ? '0' + s : s; }
  function rgbToHex(r, g, b) { return '#' + toHex2(r) + toHex2(g) + toHex2(b); }
  function shade(hex, amt) {
    var c = hexToRgb(hex), t = amt >= 0 ? 255 : 0, k = Math.abs(amt);
    return rgbToHex(c[0] + (t - c[0]) * k, c[1] + (t - c[1]) * k, c[2] + (t - c[2]) * k);
  }
  function rgba(hex, a) { var c = hexToRgb(hex); return 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',' + a + ')'; }

  function oneOf(v, list, fallback) {
    for (var i = 0; i < list.length; i++) if (list[i].value === v) return v;
    return fallback;
  }

  function normalizeState(input) {
    var s = Object.assign({}, DEFAULT_STATE, input || {});
    s.name = String(s.name == null ? 'My PNGTuber' : s.name).trim().slice(0, 60) || 'My PNGTuber';
    s.description = String(s.description == null ? '' : s.description).trim().slice(0, 600);
    s.face = oneOf(s.face, OPTIONS.face, DEFAULT_STATE.face);
    s.bangs = oneOf(s.bangs, OPTIONS.bangs, DEFAULT_STATE.bangs);
    s.backHair = oneOf(s.backHair, OPTIONS.backHair, DEFAULT_STATE.backHair);
    s.eyeShape = oneOf(s.eyeShape, OPTIONS.eyeShape, DEFAULT_STATE.eyeShape);
    s.brow = oneOf(s.brow, OPTIONS.brow, DEFAULT_STATE.brow);
    s.outfit = oneOf(s.outfit, OPTIONS.outfit, DEFAULT_STATE.outfit);
    s.bg = oneOf(s.bg, OPTIONS.bg, DEFAULT_STATE.bg);
    ['skin', 'hair', 'eyeColor'].forEach(function (k) {
      if (!/^#[0-9a-fA-F]{6}$/.test(String(s[k] || ''))) s[k] = DEFAULT_STATE[k];
    });
    if (!/^#[0-9a-fA-F]{6}$/.test(String(s.bgColor || ''))) s.bgColor = DEFAULT_STATE.bgColor;
    var allowed = OPTIONS.accessories.map(function (o) { return o.value; });
    var seen = {};
    s.accessories = Array.isArray(s.accessories) ? s.accessories.filter(function (a) {
      if (allowed.indexOf(a) < 0 || seen[a]) return false;
      seen[a] = true; return true;
    }) : [];
    s.blush = !!s.blush;
    s.blushLevel = clamp01(s.blushLevel);
    return s;
  }

  function backgroundCss(state) {
    var s = normalizeState(state);
    if (s.bg === 'green') return '#00FF00';
    if (s.bg === 'blue') return '#0000FF';
    if (s.bg === 'solid') return s.bgColor;
    return null; // transparent
  }

  // ---------------------------------------------------------------- 지오메트리
  function faceGeo(face) {
    switch (face) {
      case 'oval': return { rx: 106, ry: 140, kind: 'ellipse' };
      case 'soft': return { rx: 118, ry: 124, kind: 'roundrect' };
      case 'sharp': return { rx: 112, ry: 136, kind: 'sharp' };
      default: return { rx: 122, ry: 128, kind: 'ellipse' };
    }
  }
  var CX = 256, CY = 236;

  function facePath(ctx, geo) {
    var cx = CX, cy = CY, rx = geo.rx, ry = geo.ry;
    if (geo.kind === 'roundrect') {
      var w = rx * 1.84, h = ry * 2, r = 62;
      var x = cx - w / 2, y = cy - ry;
      ctx.moveTo(x + r, y);
      ctx.lineTo(x + w - r, y); ctx.quadraticCurveTo(x + w, y, x + w, y + r);
      ctx.lineTo(x + w, y + h - r); ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
      ctx.lineTo(x + r, y + h); ctx.quadraticCurveTo(x, y + h, x, y + h - r);
      ctx.lineTo(x, y + r); ctx.quadraticCurveTo(x, y, x + r, y);
      ctx.closePath();
    } else if (geo.kind === 'sharp') {
      ctx.moveTo(cx, cy - ry);
      ctx.bezierCurveTo(cx + rx * 1.08, cy - ry, cx + rx * 1.12, cy + ry * 0.28, cx + rx * 0.80, cy + ry * 0.62);
      ctx.quadraticCurveTo(cx + rx * 0.38, cy + ry * 1.02, cx, cy + ry);
      ctx.quadraticCurveTo(cx - rx * 0.38, cy + ry * 1.02, cx - rx * 0.80, cy + ry * 0.62);
      ctx.bezierCurveTo(cx - rx * 1.12, cy + ry * 0.28, cx - rx * 1.08, cy - ry, cx, cy - ry);
      ctx.closePath();
    } else {
      ctx.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2);
    }
  }

  // ---------------------------------------------------------------- 배경
  function drawBackground(ctx, state) {
    var bg = backgroundCss(state);
    ctx.clearRect(0, 0, SIZE, SIZE);
    if (bg) { ctx.fillStyle = bg; ctx.fillRect(0, 0, SIZE, SIZE); }
  }

  // ---------------------------------------------------------------- 뒷머리
  function drawBackHair(ctx, s, geo) {
    var hair = s.hair, dark = shade(hair, -0.22);
    var rx = geo.rx, ry = geo.ry;
    ctx.fillStyle = hair;
    // 공통 두상 캡
    ctx.beginPath(); ctx.ellipse(CX, CY - 12, rx + 16, ry + 12, 0, 0, Math.PI * 2); ctx.fill();

    if (s.backHair === 'short') {
      ctx.beginPath(); ctx.ellipse(CX - rx + 2, CY + 36, 20, 42, -0.12, 0, Math.PI * 2); ctx.fill();
      ctx.beginPath(); ctx.ellipse(CX + rx - 2, CY + 36, 20, 42, 0.12, 0, Math.PI * 2); ctx.fill();
    } else if (s.backHair === 'bob') {
      ctx.beginPath();
      var bw = rx + 32;
      ctx.moveTo(CX - bw, CY - 20);
      ctx.quadraticCurveTo(CX - bw - 12, CY + ry * 0.62, CX - bw + 14, CY + ry * 0.86);
      ctx.quadraticCurveTo(CX, CY + ry * 0.80, CX + bw - 14, CY + ry * 0.86);
      ctx.quadraticCurveTo(CX + bw + 12, CY + ry * 0.62, CX + bw, CY - 20);
      ctx.closePath(); ctx.fill();
    } else if (s.backHair === 'long') {
      var lw = rx + 40;
      ctx.beginPath();
      ctx.moveTo(CX - lw, CY - 30);
      ctx.quadraticCurveTo(CX - lw - 14, CY + ry * 0.9, CX - lw + 4, 470);
      ctx.quadraticCurveTo(CX - lw + 10, 512, CX - lw + 26, 512);
      ctx.lineTo(CX + lw - 26, 512);
      ctx.quadraticCurveTo(CX + lw - 10, 512, CX + lw - 4, 470);
      ctx.quadraticCurveTo(CX + lw + 14, CY + ry * 0.9, CX + lw, CY - 30);
      ctx.closePath(); ctx.fill();
      // 결 흐름선
      ctx.strokeStyle = dark; ctx.lineWidth = 4; ctx.lineCap = 'round'; ctx.globalAlpha = 0.5;
      ctx.beginPath(); ctx.moveTo(CX - lw + 16, CY + 60); ctx.quadraticCurveTo(CX - lw + 8, 400, CX - lw + 22, 480); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(CX + lw - 16, CY + 60); ctx.quadraticCurveTo(CX + lw - 8, 400, CX + lw - 22, 480); ctx.stroke();
      ctx.globalAlpha = 1;
    } else if (s.backHair === 'twintails') {
      [1, -1].forEach(function (dir) {
        ctx.beginPath();
        ctx.moveTo(CX + dir * (rx + 2), CY - 54);
        ctx.bezierCurveTo(CX + dir * (rx + 94), CY - 28, CX + dir * (rx + 112), CY + 118, CX + dir * (rx + 30), CY + ry + 74);
        ctx.bezierCurveTo(CX + dir * (rx + 44), CY + 118, CX + dir * (rx + 4), CY + 44, CX + dir * (rx + 2), CY - 54);
        ctx.closePath(); ctx.fill();
        // 머리끈
        ctx.fillStyle = s.eyeColor;
        ctx.beginPath(); ctx.ellipse(CX + dir * (rx + 16), CY - 36, 13, 17, dir * 0.3, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = hair;
      });
    } else if (s.backHair === 'ponytail') {
      ctx.beginPath();
      ctx.moveTo(CX + rx * 0.82, CY - 92);
      ctx.bezierCurveTo(CX + rx * 1.62, CY - 70, CX + rx * 1.72, CY + 70, CX + rx * 1.16, CY + ry + 116);
      ctx.bezierCurveTo(CX + rx * 1.34, CY + 78, CX + rx * 1.06, CY + 4, CX + rx * 0.82, CY - 92);
      ctx.closePath(); ctx.fill();
      ctx.fillStyle = s.eyeColor;
      ctx.beginPath(); ctx.ellipse(CX + rx * 0.86, CY - 78, 15, 18, -0.4, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = hair;
    }
  }

  // ---------------------------------------------------------------- 의상 / 몸통
  function bodyPath(ctx) {
    ctx.beginPath();
    ctx.moveTo(CX - 176, SIZE);
    ctx.lineTo(CX - 176, 486);
    ctx.quadraticCurveTo(CX - 166, 422, CX - 66, 404);
    ctx.lineTo(CX + 66, 404);
    ctx.quadraticCurveTo(CX + 166, 422, CX + 176, 486);
    ctx.lineTo(CX + 176, SIZE);
    ctx.closePath();
  }

  function drawOutfit(ctx, s) {
    var o = s.outfit;
    ctx.save();
    bodyPath(ctx);
    if (o === 'sailor') {
      ctx.fillStyle = '#2E3D6B'; ctx.fill();
      // 흰 V 칼라
      ctx.fillStyle = '#FFFFFF';
      ctx.beginPath(); ctx.moveTo(CX - 76, 404); ctx.lineTo(CX, 472); ctx.lineTo(CX + 76, 404);
      ctx.lineTo(CX + 48, 404); ctx.lineTo(CX, 446); ctx.lineTo(CX - 48, 404); ctx.closePath(); ctx.fill();
      // 칼라 줄
      ctx.strokeStyle = '#2E3D6B'; ctx.lineWidth = 4;
      ctx.beginPath(); ctx.moveTo(CX - 60, 412); ctx.lineTo(CX, 456); ctx.lineTo(CX + 60, 412); ctx.stroke();
      // 리본
      ctx.fillStyle = '#E5484D';
      ctx.beginPath(); ctx.moveTo(CX, 470); ctx.lineTo(CX - 30, 456); ctx.lineTo(CX - 30, 486); ctx.closePath(); ctx.fill();
      ctx.beginPath(); ctx.moveTo(CX, 470); ctx.lineTo(CX + 30, 456); ctx.lineTo(CX + 30, 486); ctx.closePath(); ctx.fill();
      ctx.beginPath(); ctx.arc(CX, 470, 9, 0, Math.PI * 2); ctx.fill();
    } else if (o === 'hoodie') {
      ctx.fillStyle = '#6F8FF7'; ctx.fill();
      // 후드 안쪽 그늘
      ctx.fillStyle = '#4F6FD6';
      ctx.beginPath(); ctx.ellipse(CX, 404, 76, 34, 0, 0, Math.PI); ctx.fill();
      // 후드 끈
      ctx.strokeStyle = '#FFFFFF'; ctx.lineWidth = 6; ctx.lineCap = 'round';
      ctx.beginPath(); ctx.moveTo(CX - 20, 428); ctx.lineTo(CX - 22, 488); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(CX + 20, 428); ctx.lineTo(CX + 22, 488); ctx.stroke();
      // 주머니
      ctx.strokeStyle = '#4F6FD6'; ctx.lineWidth = 5;
      ctx.beginPath(); ctx.moveTo(CX - 62, 492); ctx.quadraticCurveTo(CX, 474, CX + 62, 492); ctx.stroke();
    } else if (o === 'shirt') {
      ctx.fillStyle = '#F7F7FA'; ctx.fill();
      ctx.strokeStyle = '#C9CBD3'; ctx.lineWidth = 3;
      // 셔츠 칼라
      ctx.fillStyle = '#ECEDF2';
      ctx.beginPath(); ctx.moveTo(CX - 44, 404); ctx.lineTo(CX, 448); ctx.lineTo(CX - 62, 444); ctx.closePath(); ctx.fill(); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(CX + 44, 404); ctx.lineTo(CX, 448); ctx.lineTo(CX + 62, 444); ctx.closePath(); ctx.fill(); ctx.stroke();
      // 넥타이
      ctx.fillStyle = '#D9485F';
      ctx.beginPath(); ctx.moveTo(CX - 11, 424); ctx.lineTo(CX + 11, 424); ctx.lineTo(CX + 17, 446); ctx.lineTo(CX, 500); ctx.lineTo(CX - 17, 446); ctx.closePath(); ctx.fill();
    } else if (o === 'sweater') {
      ctx.fillStyle = '#EFE3CF'; ctx.fill();
      ctx.strokeStyle = '#D5C2A4'; ctx.lineWidth = 6;
      ctx.beginPath(); ctx.arc(CX, 404, 52, 0.12 * Math.PI, 0.88 * Math.PI); ctx.stroke();
      ctx.lineWidth = 5; ctx.globalAlpha = 0.8;
      ctx.beginPath(); ctx.moveTo(CX - 150, 476); ctx.lineTo(CX + 150, 476); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(CX - 160, 492); ctx.lineTo(CX + 160, 492); ctx.stroke();
      ctx.globalAlpha = 1;
    } else { // jacket
      ctx.fillStyle = '#2B2D33'; ctx.fill();
      // 안쪽 셔츠
      ctx.fillStyle = '#F2F2F7';
      ctx.beginPath(); ctx.moveTo(CX - 50, 404); ctx.lineTo(CX + 50, 404); ctx.lineTo(CX + 16, 512); ctx.lineTo(CX - 16, 512); ctx.closePath(); ctx.fill();
      // 라펠
      ctx.fillStyle = '#1D1F24';
      ctx.beginPath(); ctx.moveTo(CX - 50, 404); ctx.lineTo(CX - 118, 430); ctx.lineTo(CX - 64, 470); ctx.lineTo(CX - 16, 512); ctx.lineTo(CX - 30, 440); ctx.closePath(); ctx.fill();
      ctx.beginPath(); ctx.moveTo(CX + 50, 404); ctx.lineTo(CX + 118, 430); ctx.lineTo(CX + 64, 470); ctx.lineTo(CX + 16, 512); ctx.lineTo(CX + 30, 440); ctx.closePath(); ctx.fill();
    }
    ctx.restore();
  }

  function drawNeck(ctx, s, geo) {
    var skin = s.skin;
    ctx.fillStyle = shade(skin, -0.12);
    ctx.beginPath();
    var top = CY + geo.ry - 22;
    ctx.moveTo(CX - 27, top); ctx.lineTo(CX - 29, 416); ctx.quadraticCurveTo(CX, 432, CX + 29, 416); ctx.lineTo(CX + 27, top);
    ctx.closePath(); ctx.fill();
  }

  function drawEars(ctx, s, geo) {
    var skin = s.skin;
    [-1, 1].forEach(function (d) {
      ctx.fillStyle = skin;
      ctx.beginPath(); ctx.ellipse(CX + d * (geo.rx - 4), CY + geo.ry * 0.10, 18, 26, d * 0.1, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = rgba(shade(skin, -0.25), 0.55);
      ctx.beginPath(); ctx.ellipse(CX + d * (geo.rx - 2), CY + geo.ry * 0.10, 8, 14, d * 0.1, 0, Math.PI * 2); ctx.fill();
    });
  }

  function drawFaceShape(ctx, s, geo) {
    ctx.fillStyle = s.skin;
    ctx.beginPath(); facePath(ctx, geo); ctx.fill();
    // 턱선 은은한 음영
    ctx.save();
    ctx.beginPath(); facePath(ctx, geo); ctx.clip();
    var g = ctx.createLinearGradient(0, CY - geo.ry, 0, CY + geo.ry);
    g.addColorStop(0.72, 'rgba(0,0,0,0)');
    g.addColorStop(1, 'rgba(0,0,0,0.06)');
    ctx.fillStyle = g;
    ctx.fillRect(CX - geo.rx, CY - geo.ry, geo.rx * 2, geo.ry * 2);
    ctx.restore();
  }

  // ---------------------------------------------------------------- 볼터치
  function drawBlush(ctx, s, expr, geo, lines) {
    var level = Math.max(s.blush ? s.blushLevel : 0, expr.blush);
    if (level <= 0.01) return;
    var bx = geo.rx * 0.62, by = CY + geo.ry * 0.30;
    var rx = geo.rx * 0.24, ry = 17;
    [-1, 1].forEach(function (d) {
      ctx.fillStyle = 'rgba(255,120,140,' + (0.55 * level).toFixed(3) + ')';
      ctx.beginPath(); ctx.ellipse(CX + d * bx, by, rx, ry, 0, 0, Math.PI * 2); ctx.fill();
    });
    if (lines) {
      ctx.strokeStyle = 'rgba(220,70,100,0.85)'; ctx.lineWidth = 4; ctx.lineCap = 'round';
      [-1, 1].forEach(function (d) {
        for (var i = -1; i <= 1; i++) {
          var x = CX + d * bx + i * 13;
          ctx.beginPath(); ctx.moveTo(x - 4, by + 8); ctx.lineTo(x + 4, by - 8); ctx.stroke();
        }
      });
    }
  }

  // ---------------------------------------------------------------- 눈
  function eyeCenter(side, geo) {
    return { x: CX + side * (geo.rx * 0.46), y: CY + 2 };
  }

  function drawClosedEye(ctx, x, y, archUp, color, w) {
    // archUp=true → 웃는 눈(∩), false → 깜빡임(⌣)
    ctx.strokeStyle = color; ctx.lineWidth = w || 7; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    ctx.beginPath();
    if (archUp) {
      ctx.moveTo(x - 25, y + 9);
      ctx.quadraticCurveTo(x, y - 22, x + 25, y + 9);
    } else {
      ctx.moveTo(x - 24, y + 1);
      ctx.quadraticCurveTo(x, y + 16, x + 24, y + 1);
    }
    ctx.stroke();
    if (archUp) {
      // 속눈썹 포인트
      ctx.lineWidth = 4;
      ctx.beginPath(); ctx.moveTo(x + 24, y + 8); ctx.lineTo(x + 33, y + 2); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(x - 24, y + 8); ctx.lineTo(x - 33, y + 2); ctx.stroke();
    }
  }

  function drawOpenEye(ctx, x, y, s, mode, geo) {
    // mode: open | wide | sad | angry | shy | half
    var shape = s.eyeShape;
    var lash = '#2B2233';
    var rx = 25, ry = 29, irisR = 17;
    if (shape === 'almond') { rx = 30; ry = 23; irisR = 15; }
    else if (shape === 'sharp') { rx = 29; ry = 25; irisR = 15; }
    else if (shape === 'droopy') { rx = 29; ry = 25; irisR = 15; }
    else if (shape === 'sparkle') { rx = 27; ry = 31; irisR = 19; }
    else if (shape === 'cat') { rx = 27; ry = 27; irisR = 16; }

    if (mode === 'wide') { rx *= 1.10; ry *= 1.14; irisR *= 0.72; }
    if (mode === 'angry') { ry *= 0.86; }
    if (mode === 'sad') { ry *= 0.98; }
    if (mode === 'shy') { ry *= 0.84; }
    if (mode === 'half') { ry *= 1.0; }

    ctx.save();
    if (mode === 'half') {
      // 위 절반을 덮는 반쯤 감긴 눈
      ctx.beginPath(); ctx.rect(x - rx - 14, y - 3, (rx + 14) * 2, ry + 30); ctx.clip();
    }
    // 흰자
    ctx.fillStyle = '#FFFFFF';
    ctx.beginPath(); ctx.ellipse(x, y, rx, ry, 0, 0, Math.PI * 2); ctx.fill();
    // 눈동자
    var irisX = x;
    if (mode === 'shy') irisX = x + (x < CX ? 4 : -4); // 시선 살짝 옆으로
    var eyeC = s.eyeColor;
    ctx.fillStyle = shade(eyeC, -0.28);
    ctx.beginPath(); ctx.ellipse(irisX, y + 2, irisR, irisR * 1.12, 0, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = eyeC;
    ctx.beginPath(); ctx.ellipse(irisX, y + 3, irisR * 0.84, irisR * 0.96, 0, 0, Math.PI * 2); ctx.fill();
    // 아래쪽 밝은 반사
    ctx.fillStyle = rgba(shade(eyeC, 0.55), 0.85);
    ctx.beginPath(); ctx.ellipse(irisX, y + irisR * 0.55, irisR * 0.55, irisR * 0.38, 0, 0, Math.PI * 2); ctx.fill();
    // 동공
    if (shape === 'cat') {
      ctx.fillStyle = '#1B1720';
      ctx.beginPath(); ctx.ellipse(irisX, y + 2, irisR * 0.28, irisR * 0.86, 0, 0, Math.PI * 2); ctx.fill();
    } else {
      ctx.fillStyle = '#1B1720';
      ctx.beginPath(); ctx.arc(irisX, y + 1, irisR * 0.46, 0, Math.PI * 2); ctx.fill();
    }
    // 하이라이트
    ctx.fillStyle = '#FFFFFF';
    ctx.beginPath(); ctx.arc(irisX - irisR * 0.36, y - irisR * 0.42, irisR * 0.30, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath(); ctx.arc(irisX + irisR * 0.34, y + irisR * 0.30, irisR * 0.14, 0, Math.PI * 2); ctx.fill();
    if (shape === 'sparkle') {
      // 네 갈래 별 반짝임
      star(ctx, irisX + irisR * 0.22, y - irisR * 0.18, irisR * 0.44, '#FFFFFF');
    }
    if (mode === 'sad') {
      // 물기 반짝
      ctx.fillStyle = 'rgba(180,230,255,0.85)';
      ctx.beginPath(); ctx.ellipse(irisX, y + ry * 0.62, irisR * 0.8, irisR * 0.26, 0, 0, Math.PI * 2); ctx.fill();
    }
    ctx.restore();

    // 윗눈꺼풀 라인
    ctx.strokeStyle = lash; ctx.lineWidth = 6; ctx.lineCap = 'round';
    ctx.beginPath();
    if (shape === 'sharp' || mode === 'angry') {
      var slant = (x < CX ? -1 : 1); // 바깥쪽이 올라감
      ctx.moveTo(x - rx, y - ry * 0.62 - slant * -6);
      ctx.quadraticCurveTo(x, y - ry * 1.05, x + rx, y - ry * 0.62 + slant * -6);
      ctx.stroke();
      // 바깥 눈꼬리
      ctx.beginPath(); ctx.moveTo(x + slant * rx, y - ry * 0.78); ctx.lineTo(x + slant * (rx + 9), y - ry * 0.98); ctx.stroke();
    } else if (shape === 'droopy') {
      ctx.moveTo(x - rx, y - ry * 0.30);
      ctx.quadraticCurveTo(x, y - ry * 1.0, x + rx, y - ry * 0.30);
      ctx.stroke();
    } else {
      ctx.moveTo(x - rx, y - ry * 0.42);
      ctx.quadraticCurveTo(x, y - ry * 1.10, x + rx, y - ry * 0.42);
      ctx.stroke();
    }
    if (mode === 'half') {
      ctx.lineWidth = 7;
      ctx.beginPath(); ctx.moveTo(x - rx - 2, y - 2); ctx.quadraticCurveTo(x, y - 10, x + rx + 2, y - 2); ctx.stroke();
    }
    if (mode === 'angry') {
      // 안쪽 찌푸림
      var inner = x < CX ? 1 : -1;
      ctx.lineWidth = 5;
      ctx.beginPath(); ctx.moveTo(x + inner * rx * 0.9, y - ry * 0.62); ctx.lineTo(x + inner * rx * 0.1, y - ry * 0.90); ctx.stroke();
    }
  }

  function star(ctx, cx, cy, r, color) {
    ctx.fillStyle = color;
    ctx.beginPath();
    for (var i = 0; i < 8; i++) {
      var ang = -Math.PI / 2 + i * Math.PI / 4;
      var rr = i % 2 === 0 ? r : r * 0.34;
      var px = cx + Math.cos(ang) * rr, py = cy + Math.sin(ang) * rr;
      if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    }
    ctx.closePath(); ctx.fill();
  }

  function drawEyes(ctx, s, expr, geo) {
    var lash = '#2B2233';
    var L = eyeCenter(-1, geo), R = eyeCenter(1, geo);
    var mode = expr.eyes;
    var leftMode = mode, rightMode = mode;
    if (mode === 'winkL') { leftMode = 'happy'; rightMode = 'open'; }
    else if (mode === 'winkR') { rightMode = 'happy'; leftMode = 'open'; }

    [ { p: L, m: leftMode }, { p: R, m: rightMode } ].forEach(function (it) {
      var m = it.m, x = it.p.x, y = it.p.y;
      if (m === 'open' || m === 'wide' || m === 'sad' || m === 'angry' || m === 'shy' || m === 'half') {
        drawOpenEye(ctx, x, y, s, m, geo);
      } else if (m === 'blink') {
        drawClosedEye(ctx, x, y, false, lash, 7);
      } else if (m === 'happy') {
        drawClosedEye(ctx, x, y, true, lash, 7);
      }
    });
  }

  // ---------------------------------------------------------------- 눈썹
  function drawBrows(ctx, s, expr, geo) {
    var col = shade(s.hair, -0.5);
    var by = CY - geo.ry * 0.30;
    var span = 26;
    var raise = 0, tilt = 0; // tilt>0 바깥쪽 올라감(화남), tilt<0 안쪽 올라감(슬픔)
    if (expr.brow === 'up') raise = -4;
    else if (expr.brow === 'upBig') raise = -13;
    else if (expr.brow === 'angry') { tilt = 10; raise = 2; }
    else if (expr.brow === 'sad') tilt = -8;
    var w = s.brow === 'thick' ? 10 : s.brow === 'straight' ? 7 : 5.5;
    if (s.brow === 'straight') { span = 24; }

    [-1, 1].forEach(function (side) {
      var x = CX + side * (geo.rx * 0.46), y = by + raise;
      var outerX = x + side * span, innerX = x - side * span;
      var outerY = y - tilt, innerY = y + tilt; // 화남: 바깥↑ 안쪽↓
      ctx.strokeStyle = col; ctx.lineWidth = w; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
      ctx.beginPath();
      if (s.brow === 'soft') {
        ctx.moveTo(innerX, innerY + 3);
        ctx.quadraticCurveTo(x, y - 11 + Math.min(0, tilt), outerX, outerY + 2);
      } else if (s.brow === 'straight') {
        ctx.moveTo(innerX, innerY); ctx.lineTo(outerX, outerY);
      } else if (s.brow === 'thick') {
        ctx.moveTo(innerX * 0.94 + outerX * 0.06, innerY + 1);
        ctx.lineTo(outerX * 0.94 + innerX * 0.06, outerY + 1);
      } else { // arch
        ctx.moveTo(innerX, innerY + 2);
        ctx.quadraticCurveTo(x - side * 4, y - 18 + Math.min(0, tilt), outerX, outerY + 4);
      }
      ctx.stroke();
    });
  }

  // ---------------------------------------------------------------- 입
  function drawMouth(ctx, s, expr, geo) {
    var my = CY + geo.ry * 0.46;
    var dark = '#8A2E45', fill = '#B83A58', tongue = '#F08CA0';
    var lips = '#8A2E45';
    ctx.strokeStyle = lips; ctx.lineWidth = 5.5; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    switch (expr.mouth) {
      case 'smile':
        ctx.beginPath(); ctx.moveTo(CX - 17, my - 2); ctx.quadraticCurveTo(CX, my + 12, CX + 17, my - 2); ctx.stroke();
        break;
      case 'smallSmile':
        ctx.beginPath(); ctx.moveTo(CX - 11, my); ctx.quadraticCurveTo(CX, my + 8, CX + 11, my); ctx.stroke();
        break;
      case 'catSmile':
        ctx.beginPath(); ctx.moveTo(CX - 15, my - 1); ctx.quadraticCurveTo(CX - 7, my + 10, CX, my + 1);
        ctx.quadraticCurveTo(CX + 7, my + 10, CX + 15, my - 1); ctx.stroke();
        break;
      case 'frown':
        ctx.beginPath(); ctx.moveTo(CX - 16, my + 9); ctx.quadraticCurveTo(CX, my - 6, CX + 16, my + 9); ctx.stroke();
        break;
      case 'open':
        ctx.fillStyle = fill; ctx.beginPath(); ctx.ellipse(CX, my + 4, 17, 20, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = tongue; ctx.beginPath(); ctx.ellipse(CX, my + 15, 10, 7, 0, 0, Math.PI * 2); ctx.fill();
        break;
      case 'bigSmile':
        ctx.fillStyle = fill;
        ctx.beginPath(); ctx.moveTo(CX - 33, my - 6); ctx.quadraticCurveTo(CX, my + 38, CX + 33, my - 6); ctx.closePath(); ctx.fill(); ctx.stroke();
        ctx.fillStyle = tongue; ctx.beginPath(); ctx.ellipse(CX, my + 16, 15, 8, 0, 0, Math.PI * 2); ctx.fill();
        break;
      case 'o':
        ctx.fillStyle = fill; ctx.beginPath(); ctx.ellipse(CX, my + 4, 12, 16, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        break;
      case 'smallO':
        ctx.fillStyle = fill; ctx.beginPath(); ctx.ellipse(CX, my + 3, 7, 9, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        break;
      default:
        ctx.beginPath(); ctx.moveTo(CX - 17, my - 2); ctx.quadraticCurveTo(CX, my + 12, CX + 17, my - 2); ctx.stroke();
    }
    // 코
    ctx.strokeStyle = rgba(shade(s.skin, -0.42), 0.75); ctx.lineWidth = 3.5;
    ctx.beginPath(); ctx.moveTo(CX - 3, CY + geo.ry * 0.24); ctx.lineTo(CX + 3, CY + geo.ry * 0.25); ctx.stroke();
  }

  // ---------------------------------------------------------------- 앞머리
  function bangsCapTop(ctx, rx, ry, hair) {
    ctx.fillStyle = hair;
    ctx.beginPath();
    ctx.ellipse(CX, CY - 20, rx + 12, ry + 12, 0, Math.PI, 2 * Math.PI);
    ctx.closePath(); ctx.fill();
  }

  function drawBangs(ctx, s, geo) {
    var hair = s.hair, dark = shade(hair, -0.22), light = shade(hair, 0.28);
    var rx = geo.rx, ry = geo.ry;
    var top = CY - 20;
    var capRx = rx + 12, capRy = ry + 12;
    var yB = CY - ry * 0.30; // 앞머리 끝 기준선

    bangsCapTop(ctx, rx, ry, hair);

    ctx.save();
    ctx.fillStyle = hair;
    ctx.strokeStyle = dark; ctx.lineWidth = 2.5; ctx.lineJoin = 'round';

    if (s.bangs === 'straight' || s.bangs === 'hime') {
      ctx.beginPath();
      ctx.moveTo(CX - capRx, top - 4);
      ctx.lineTo(CX - capRx - 2, yB - 18);
      // 물결 앞머리 끝
      var pts = [
        [-1.00, -16], [-0.78, 4], [-0.58, -8], [-0.30, 10], [-0.06, -6],
        [0.20, 10], [0.46, -8], [0.70, 4], [1.00, -16]
      ];
      for (var i = 0; i < pts.length; i++) ctx.lineTo(CX + pts[i][0] * capRx, yB + pts[i][1]);
      ctx.lineTo(CX + capRx, top - 4);
      ctx.closePath(); ctx.fill(); ctx.stroke();
    } else if (s.bangs === 'side') {
      ctx.beginPath();
      ctx.moveTo(CX - capRx, top - 4);
      ctx.quadraticCurveTo(CX - capRx * 1.02, yB - 2, CX - capRx * 0.42, yB + 14);
      ctx.quadraticCurveTo(CX + capRx * 0.34, yB + 26, CX + capRx * 0.86, yB - 46);
      ctx.quadraticCurveTo(CX + capRx * 0.72, top - 22, CX + capRx, top - 4);
      ctx.closePath(); ctx.fill(); ctx.stroke();
    } else if (s.bangs === 'curtain') {
      // 왼쪽 커튼
      ctx.beginPath();
      ctx.moveTo(CX - 4, top);
      ctx.quadraticCurveTo(CX - capRx * 0.22, yB - 30, CX - capRx * 0.96, yB + 8);
      ctx.lineTo(CX - capRx, top - 4);
      ctx.closePath(); ctx.fill(); ctx.stroke();
      // 오른쪽 커튼
      ctx.beginPath();
      ctx.moveTo(CX + 4, top);
      ctx.quadraticCurveTo(CX + capRx * 0.22, yB - 30, CX + capRx * 0.96, yB + 8);
      ctx.lineTo(CX + capRx, top - 4);
      ctx.closePath(); ctx.fill(); ctx.stroke();
      // 가르마 사이 앞머리 한 가닥
      ctx.beginPath();
      ctx.moveTo(CX - 10, top);
      ctx.quadraticCurveTo(CX - 4, yB - 8, CX - 12, yB + 16);
      ctx.quadraticCurveTo(CX + 2, yB - 2, CX + 10, top);
      ctx.closePath(); ctx.fill();
    } else if (s.bangs === 'spiky') {
      ctx.beginPath();
      ctx.moveTo(CX - capRx, top - 4);
      ctx.lineTo(CX - capRx - 2, yB - 6);
      var sp = [
        [-0.92, 24], [-0.70, -12], [-0.50, 22], [-0.28, -14], [-0.06, 20],
        [0.18, -14], [0.42, 22], [0.66, -12], [0.90, 22]
      ];
      for (var j = 0; j < sp.length; j++) ctx.lineTo(CX + sp[j][0] * capRx, yB + sp[j][1]);
      ctx.lineTo(CX + capRx, top - 4);
      ctx.closePath(); ctx.fill(); ctx.stroke();
    } else { // swept — 이마를 드러내고 넘긴 머리
      ctx.beginPath();
      ctx.moveTo(CX - capRx, top - 4);
      ctx.quadraticCurveTo(CX - capRx * 0.96, CY - ry * 0.56, CX - capRx * 0.30, CY - ry * 0.66);
      ctx.quadraticCurveTo(CX + capRx * 0.42, CY - ry * 0.74, CX + capRx * 0.94, CY - ry * 0.40);
      ctx.lineTo(CX + capRx, top - 4);
      ctx.closePath(); ctx.fill(); ctx.stroke();
    }
    ctx.restore();

    // 히메컷 옆머리(얼굴 옆 긴 머리)
    if (s.bangs === 'hime') {
      [-1, 1].forEach(function (d) {
        ctx.fillStyle = hair; ctx.strokeStyle = dark; ctx.lineWidth = 2.5;
        ctx.beginPath();
        var x0 = CX + d * (rx + 2), x1 = CX + d * (rx + 30);
        ctx.moveTo(x0, top - 4);
        ctx.lineTo(x1, top - 4);
        ctx.quadraticCurveTo(x1 + d * 4, CY + ry * 0.72, x1 - d * 4, CY + ry * 0.98);
        ctx.quadraticCurveTo(x0 + d * 4, CY + ry * 1.02, x0, CY + ry * 0.92);
        ctx.closePath(); ctx.fill(); ctx.stroke();
      });
    }

    // 머리카락 하이라이트
    ctx.save();
    ctx.strokeStyle = light; ctx.lineWidth = 7; ctx.lineCap = 'round'; ctx.globalAlpha = 0.75;
    ctx.beginPath();
    ctx.moveTo(CX - rx * 0.62, CY - ry * 0.76);
    ctx.quadraticCurveTo(CX - rx * 0.34, CY - ry * 0.86, CX - rx * 0.04, CY - ry * 0.82);
    ctx.stroke();
    ctx.restore();
  }

  // ---------------------------------------------------------------- 액세서리
  function drawAccessories(ctx, s, geo) {
    var acc = s.accessories;
    if (acc.indexOf('halo') >= 0) {
      ctx.save();
      ctx.strokeStyle = '#F4B740'; ctx.lineWidth = 9;
      ctx.shadowColor = 'rgba(244,183,64,0.55)'; ctx.shadowBlur = 12;
      ctx.beginPath(); ctx.ellipse(CX, CY - geo.ry - 42, 64, 15, 0, 0, Math.PI * 2); ctx.stroke();
      ctx.restore();
    }
    if (acc.indexOf('catEars') >= 0) {
      var hair = s.hair, dark = shade(hair, -0.22);
      [-1, 1].forEach(function (d) {
        ctx.fillStyle = hair; ctx.strokeStyle = dark; ctx.lineWidth = 3; ctx.lineJoin = 'round';
        ctx.beginPath();
        ctx.moveTo(CX + d * geo.rx * 0.70, CY - geo.ry * 0.74);
        ctx.lineTo(CX + d * geo.rx * 0.66, CY - geo.ry - 74);
        ctx.lineTo(CX + d * geo.rx * 0.20, CY - geo.ry * 0.92);
        ctx.closePath(); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#FFB3C1';
        ctx.beginPath();
        ctx.moveTo(CX + d * geo.rx * 0.62, CY - geo.ry * 0.80);
        ctx.lineTo(CX + d * geo.rx * 0.60, CY - geo.ry - 44);
        ctx.lineTo(CX + d * geo.rx * 0.32, CY - geo.ry * 0.90);
        ctx.closePath(); ctx.fill();
      });
    }
    if (acc.indexOf('headphones') >= 0) {
      ctx.save();
      ctx.strokeStyle = '#3A3C45'; ctx.lineWidth = 16; ctx.lineCap = 'round';
      ctx.beginPath(); ctx.ellipse(CX, CY - 22, geo.rx + 22, geo.ry + 14, 0, Math.PI * 1.06, Math.PI * 1.94); ctx.stroke();
      [-1, 1].forEach(function (d) {
        ctx.fillStyle = '#4A4D57';
        roundRect(ctx, CX + d * (geo.rx + 12) - 24, CY - 30, 48, 78, 20); ctx.fill();
        ctx.fillStyle = s.eyeColor;
        ctx.beginPath(); ctx.arc(CX + d * (geo.rx + 12), CY + 9, 13, 0, Math.PI * 2); ctx.fill();
      });
      ctx.restore();
    }
    if (acc.indexOf('ribbon') >= 0) {
      var bx = CX - geo.rx * 0.58, by = CY - geo.ry * 0.90;
      ctx.save();
      ctx.translate(bx, by); ctx.rotate(-0.32);
      ctx.fillStyle = s.eyeColor; ctx.strokeStyle = shade(s.eyeColor, -0.3); ctx.lineWidth = 3; ctx.lineJoin = 'round';
      ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(-46, -22); ctx.lineTo(-46, 22); ctx.closePath(); ctx.fill(); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(46, -22); ctx.lineTo(46, 22); ctx.closePath(); ctx.fill(); ctx.stroke();
      ctx.fillStyle = shade(s.eyeColor, 0.25);
      ctx.beginPath(); ctx.arc(0, 0, 14, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.restore();
    }
    if (acc.indexOf('glasses') >= 0) {
      var L = eyeCenter(-1, geo), R = eyeCenter(1, geo);
      var r = 40;
      ctx.save();
      ctx.fillStyle = 'rgba(255,255,255,0.20)';
      [L, R].forEach(function (p) {
        ctx.beginPath(); ctx.arc(p.x, p.y + 2, r, 0, Math.PI * 2); ctx.fill();
      });
      ctx.strokeStyle = '#2A2A30'; ctx.lineWidth = 7; ctx.lineCap = 'round';
      [L, R].forEach(function (p) {
        ctx.beginPath(); ctx.arc(p.x, p.y + 2, r, 0, Math.PI * 2); ctx.stroke();
      });
      ctx.beginPath(); ctx.moveTo(L.x + r, L.y - 2); ctx.quadraticCurveTo(CX, L.y - 16, R.x - r, R.y - 2); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(L.x - r, L.y); ctx.lineTo(CX - geo.rx - 8, L.y - 6); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(R.x + r, R.y); ctx.lineTo(CX + geo.rx + 8, R.y - 6); ctx.stroke();
      ctx.restore();
    }
  }

  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.lineTo(x + w - r, y); ctx.quadraticCurveTo(x + w, y, x + w, y + r);
    ctx.lineTo(x + w, y + h - r); ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    ctx.lineTo(x + r, y + h); ctx.quadraticCurveTo(x, y + h, x, y + h - r);
    ctx.lineTo(x, y + r); ctx.quadraticCurveTo(x, y, x + r, y);
    ctx.closePath();
  }

  // ---------------------------------------------------------------- 표정 추가 효과
  function drawExtras(ctx, s, expr, geo) {
    var extra = expr.extra || [];
    var L = eyeCenter(-1, geo), R = eyeCenter(1, geo);
    if (extra.indexOf('tear') >= 0) {
      ctx.fillStyle = '#7FD3FF';
      [[L.x - 24, L.y + 20], [R.x + 24, R.y + 20]].forEach(function (p) {
        ctx.beginPath();
        ctx.moveTo(p[0], p[1] - 18);
        ctx.bezierCurveTo(p[0] + 12, p[1] - 2, p[0] + 10, p[1] + 14, p[0], p[1] + 14);
        ctx.bezierCurveTo(p[0] - 10, p[1] + 14, p[0] - 12, p[1] - 2, p[0], p[1] - 18);
        ctx.closePath(); ctx.fill();
        ctx.fillStyle = '#FFFFFF';
        ctx.beginPath(); ctx.arc(p[0] - 3, p[1] + 2, 3, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#7FD3FF';
      });
    }
    if (extra.indexOf('anger') >= 0) {
      var mx = CX + geo.rx * 0.70, my = CY - geo.ry * 0.66;
      ctx.save();
      ctx.strokeStyle = '#E5484D'; ctx.lineWidth = 7; ctx.lineCap = 'round';
      var q = 9;
      [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(function (d) {
        ctx.beginPath();
        ctx.moveTo(mx + d[0] * (q + 14), my + d[1] * q);
        ctx.quadraticCurveTo(mx + d[0] * q, my + d[1] * q, mx + d[0] * q, my + d[1] * (q + 14));
        ctx.stroke();
      });
      ctx.restore();
    }
    if (extra.indexOf('sparkle') >= 0) {
      star(ctx, CX - geo.rx - 16, CY - geo.ry * 0.34, 17, '#F4B740');
      star(ctx, CX + geo.rx + 16, CY - geo.ry * 0.06, 12, '#F4B740');
      star(ctx, CX + geo.rx * 0.94, CY - geo.ry * 0.86, 9, '#F4B740');
    }
    if (extra.indexOf('shock') >= 0) {
      ctx.save();
      ctx.strokeStyle = '#4E5566'; ctx.lineWidth = 7; ctx.lineCap = 'round';
      var sx = CX - geo.rx * 0.86, sy = CY - geo.ry * 0.82;
      [[-1, -0.4], [-0.5, -1], [0.2, -1.1]].forEach(function (d) {
        ctx.beginPath(); ctx.moveTo(sx, sy); ctx.lineTo(sx + d[0] * 30, sy + d[1] * 30); ctx.stroke();
      });
      ctx.restore();
    }
  }

  // ---------------------------------------------------------------- 메인 그리기
  function drawCharacter(ctx, key, state) {
    var s = normalizeState(state);
    var expr = EXPR[key] || EXPR.idle_open;
    var geo = faceGeo(s.face);

    drawBackHair(ctx, s, geo);
    drawOutfit(ctx, s);
    drawNeck(ctx, s, geo);
    drawEars(ctx, s, geo);
    drawFaceShape(ctx, s, geo);
    drawBrows(ctx, s, expr, geo);
    drawBlush(ctx, s, expr, geo, (expr.extra || []).indexOf('blushLines') >= 0);
    drawEyes(ctx, s, expr, geo);
    drawMouth(ctx, s, expr, geo);
    drawBangs(ctx, s, geo);
    drawAccessories(ctx, s, geo);
    drawExtras(ctx, s, expr, geo);
  }

  function drawSprite(ctx, key, state, size) {
    var k = SPRITE_KEYS_12.indexOf(key) >= 0 ? key : 'idle_open';
    var px = Math.max(16, Math.round(Number(size) || SIZE));
    var scale = px / SIZE;
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, px, px);
    ctx.scale(scale, scale);
    drawBackground(ctx, state);
    drawCharacter(ctx, k, state);
    ctx.restore();
  }

  return {
    SIZE: SIZE,
    SPRITE_KEYS_12: SPRITE_KEYS_12,
    EMOTIONS_9: EMOTIONS_9,
    SPRITE_META: SPRITE_META,
    EXPR: EXPR,
    OPTIONS: OPTIONS,
    SKIN_PRESETS: SKIN_PRESETS,
    HAIR_PRESETS: HAIR_PRESETS,
    EYE_PRESETS: EYE_PRESETS,
    DEFAULT_STATE: DEFAULT_STATE,
    normalizeState: normalizeState,
    backgroundCss: backgroundCss,
    drawSprite: drawSprite,
    drawCharacter: drawCharacter,
    shade: shade,
    rgba: rgba
  };
});
