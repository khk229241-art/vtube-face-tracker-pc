/* Avatar Studio — 2D PNGTuber 아바타 벡터 렌더러 v2 (외부 라이브러리 0 · Canvas 2D)
 *
 * vtube-face-tracker-pc/tracker_core/emotion_engine.py · avatar_studio.py 와 100% 호환되는
 * 12종 스프라이트 키(idle_open, blink_closed, talk_open, blink_talk, happy, sad, angry,
 * surprised, shy, sleepy, wink_left, wink_right)를 512×512(또는 1024×1024) PNG로 그릴 수 있는
 * 순수 JS 2D 렌더러.
 *
 * v2 애니메 퀄리티 업그레이드:
 *  · 셀 채색 + 입체 음영: 피부 그라데이션 · 턱 아래 목 드롭 섀도우 · 앞머리 아래 이마 그림자 · 방사형 볼 블러시
 *  · 머리카락: 앞/옆/뒷머리 다층 스트랜드 + 뿌리→끝 그라데이션 + 애니메 엔젤링 하이라이트
 *  · 보석 같은 입체 눈동자: 상단 진한 음영 → 하단 발광 반사광(하이라이트 아크) → 동공 → 2~3중 물방울/별 하이라이트
 *    → 눈 모양 6종(round/almond/sharp/droopy/sparkle/cat) 전부에 선명한 윗속눈썹 라인
 *  · 선화: 검은 #000 대신 머리/피부 톤에 맞춘 따뜻한 진갈색/유채색 라인(#2D2129 등)
 *
 * API·옵션 값·12종 스프라이트 키·manifest 호환은 v1과 100% 동일하다.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.AvatarRenderer = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var SIZE = 512;
  var RENDERER_VERSION = '2.0.0';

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
  function mixHex(a, b, t) {
    var c1 = hexToRgb(a), c2 = hexToRgb(b), k = clamp01(t);
    return rgbToHex(c1[0] + (c2[0] - c1[0]) * k, c1[1] + (c2[1] - c1[1]) * k, c1[2] + (c2[2] - c1[2]) * k);
  }
  function rgba(hex, a) { var c = hexToRgb(hex); return 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',' + a + ')'; }
  function lumOf(hex) { var c = hexToRgb(hex); return (0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]) / 255; }
  function lin(ctx, x0, y0, x1, y1, stops) {
    var g = ctx.createLinearGradient(x0, y0, x1, y1);
    for (var i = 0; i < stops.length; i++) g.addColorStop(stops[i][0], stops[i][1]);
    return g;
  }
  function rad(ctx, x0, y0, r0, x1, y1, r1, stops) {
    var g = ctx.createRadialGradient(x0, y0, r0, x1, y1, r1);
    for (var i = 0; i < stops.length; i++) g.addColorStop(stops[i][0], stops[i][1]);
    return g;
  }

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
  var LINE_WARM = '#2D2129'; // 순수 검정 대신 따뜻한 진갈색 선화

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

  // ---------------------------------------------------------------- 뒷머리 (다층 스트랜드 + 그라데이션)
  function hairOutline(hair) { return mixHex(shade(hair, -0.62), '#241A22', 0.42); }

  function drawBackHair(ctx, s, geo) {
    var hair = s.hair, rx = geo.rx, ry = geo.ry;
    var outline = hairOutline(hair);
    var strand = rgba(shade(hair, -0.45), 0.55);
    var light = rgba(shade(hair, 0.48), 0.5);

    // 두상 캡(뒤통수)
    var capG = rad(ctx, CX - rx * 0.28, CY - ry * 0.72, 8, CX, CY - 10, rx + 66,
      [[0, shade(hair, 0.16)], [0.6, hair], [1, shade(hair, -0.36)]]);
    ctx.fillStyle = capG;
    ctx.beginPath(); ctx.ellipse(CX, CY - 10, rx + 18, ry + 14, 0, 0, Math.PI * 2); ctx.fill();

    ctx.save();
    ctx.lineJoin = 'round'; ctx.lineCap = 'round';

    if (s.backHair === 'short') {
      [-1, 1].forEach(function (d) {
        ctx.fillStyle = lin(ctx, CX + d * rx, CY - 40, CX + d * rx, CY + 98,
          [[0, shade(hair, 0.08)], [0.55, hair], [1, shade(hair, -0.32)]]);
        ctx.beginPath();
        ctx.moveTo(CX + d * (rx - 6), CY - 36);
        ctx.bezierCurveTo(CX + d * (rx + 32), CY + 4, CX + d * (rx + 26), CY + 64, CX + d * (rx - 4), CY + 98);
        ctx.bezierCurveTo(CX + d * (rx - 22), CY + 62, CX + d * (rx - 12), CY + 10, CX + d * (rx - 6), CY - 36);
        ctx.closePath(); ctx.fill();
        ctx.strokeStyle = outline; ctx.lineWidth = 2.4; ctx.stroke();
        ctx.strokeStyle = strand; ctx.lineWidth = 2.2;
        ctx.beginPath(); ctx.moveTo(CX + d * (rx + 6), CY - 12);
        ctx.quadraticCurveTo(CX + d * (rx + 18), CY + 34, CX + d * (rx + 4), CY + 78); ctx.stroke();
      });
    } else if (s.backHair === 'bob') {
      var bw = rx + 30;
      var bobPath = function () {
        ctx.beginPath();
        ctx.moveTo(CX - bw, CY - 30);
        ctx.quadraticCurveTo(CX - bw - 16, CY + ry * 0.5, CX - bw + 8, CY + ry * 0.86);
        ctx.quadraticCurveTo(CX - bw * 0.55, CY + ry * 0.99, CX - 30, CY + ry * 0.90);
        ctx.quadraticCurveTo(CX, CY + ry * 1.01, CX + 30, CY + ry * 0.90);
        ctx.quadraticCurveTo(CX + bw * 0.55, CY + ry * 0.99, CX + bw - 8, CY + ry * 0.86);
        ctx.quadraticCurveTo(CX + bw + 16, CY + ry * 0.5, CX + bw, CY - 30);
        ctx.closePath();
      };
      bobPath();
      ctx.fillStyle = lin(ctx, 0, CY - 40, 0, CY + ry * 1.02,
        [[0, shade(hair, 0.12)], [0.45, hair], [1, shade(hair, -0.34)]]);
      ctx.fill();
      ctx.strokeStyle = outline; ctx.lineWidth = 2.4; ctx.stroke();
      ctx.save(); bobPath(); ctx.clip();
      ctx.fillStyle = lin(ctx, 0, CY + 16, 0, CY + ry,
        [[0, 'rgba(22,12,30,0)'], [1, rgba(shade(hair, -0.5), 0.48)]]);
      ctx.fillRect(CX - bw - 20, CY, (bw + 20) * 2, ry + 40);
      ctx.strokeStyle = strand; ctx.lineWidth = 2.4;
      [-1, 1].forEach(function (d) {
        for (var i = 0; i < 2; i++) {
          var off = 16 + i * 20;
          ctx.beginPath();
          ctx.moveTo(CX + d * (bw - off), CY + 6);
          ctx.quadraticCurveTo(CX + d * (bw - off + 8), CY + ry * 0.62, CX + d * (bw - off - 4), CY + ry * 0.88 - i * 10);
          ctx.stroke();
        }
      });
      ctx.strokeStyle = light; ctx.lineWidth = 3.4;
      ctx.beginPath(); ctx.moveTo(CX - bw * 0.62, CY + 48);
      ctx.quadraticCurveTo(CX - bw * 0.64, CY + ry * 0.5, CX - bw + 26, CY + ry * 0.78); ctx.stroke();
      ctx.restore();
    } else if (s.backHair === 'long') {
      var lw = rx + 40;
      var longPath = function () {
        ctx.beginPath();
        ctx.moveTo(CX - lw, CY - 34);
        ctx.bezierCurveTo(CX - lw - 18, CY + ry * 0.55, CX - lw - 8, 420, CX - lw + 2, 512);
        ctx.lineTo(CX + lw - 2, 512);
        ctx.bezierCurveTo(CX + lw + 8, 420, CX + lw + 18, CY + ry * 0.55, CX + lw, CY - 34);
        ctx.closePath();
      };
      longPath();
      ctx.fillStyle = lin(ctx, 0, CY - 40, 0, 512,
        [[0, shade(hair, 0.14)], [0.4, hair], [0.82, shade(hair, -0.2)], [1, shade(hair, -0.42)]]);
      ctx.fill();
      ctx.strokeStyle = outline; ctx.lineWidth = 2.4; ctx.stroke();
      ctx.save(); longPath(); ctx.clip();
      ctx.fillStyle = lin(ctx, 0, CY + 40, 0, 512,
        [[0, 'rgba(22,12,30,0)'], [1, rgba(shade(hair, -0.55), 0.55)]]);
      ctx.fillRect(CX - lw - 20, CY + 20, (lw + 20) * 2, 300);
      ctx.strokeStyle = strand; ctx.lineWidth = 2.6;
      [-1, 1].forEach(function (d) {
        for (var i = 0; i < 3; i++) {
          var x0 = CX + d * (lw - 18 - i * 20);
          ctx.beginPath();
          ctx.moveTo(x0, CY - 4 + i * 8);
          ctx.bezierCurveTo(x0 + d * 6, 300 + i * 6, x0 - d * 8, 410, x0 + d * 4, 496);
          ctx.stroke();
        }
      });
      ctx.strokeStyle = light; ctx.lineWidth = 4;
      [-1, 1].forEach(function (d) {
        ctx.beginPath();
        ctx.moveTo(CX + d * (lw - 14), CY + 70);
        ctx.quadraticCurveTo(CX + d * (lw + 2), 300, CX + d * (lw - 18), 430);
        ctx.stroke();
      });
      ctx.restore();
    } else if (s.backHair === 'twintails') {
      [1, -1].forEach(function (dir) {
        var tailPath = function () {
          ctx.beginPath();
          ctx.moveTo(CX + dir * (rx + 2), CY - 58);
          ctx.bezierCurveTo(CX + dir * (rx + 92), CY - 44, CX + dir * (rx + 118), CY + 84, CX + dir * (rx + 66), CY + 196);
          ctx.bezierCurveTo(CX + dir * (rx + 44), CY + 244, CX + dir * (rx + 22), CY + ry + 82, CX + dir * (rx + 10), CY + ry + 78);
          ctx.bezierCurveTo(CX + dir * (rx + 26), CY + 144, CX + dir * (rx + 34), CY + 92, CX + dir * (rx + 12), CY + 24);
          ctx.bezierCurveTo(CX + dir * (rx + 6), CY - 12, CX + dir * (rx + 2), CY - 38, CX + dir * (rx + 2), CY - 58);
          ctx.closePath();
        };
        tailPath();
        ctx.fillStyle = lin(ctx, CX + dir * (rx + 40), CY - 60, CX + dir * (rx + 40), CY + ry + 80,
          [[0, shade(hair, 0.12)], [0.45, hair], [0.85, shade(hair, -0.26)], [1, shade(hair, -0.44)]]);
        ctx.fill();
        ctx.strokeStyle = outline; ctx.lineWidth = 2.4; ctx.stroke();
        ctx.save(); tailPath(); ctx.clip();
        ctx.strokeStyle = strand; ctx.lineWidth = 2.4;
        for (var i = 0; i < 2; i++) {
          ctx.beginPath();
          ctx.moveTo(CX + dir * (rx + 48 + i * 18), CY - 20);
          ctx.bezierCurveTo(CX + dir * (rx + 86 + i * 6), CY + 60, CX + dir * (rx + 70 - i * 6), CY + 130, CX + dir * (rx + 30 + i * 8), CY + ry + 40);
          ctx.stroke();
        }
        ctx.strokeStyle = light; ctx.lineWidth = 3.5;
        ctx.beginPath(); ctx.moveTo(CX + dir * (rx + 42), CY + 16);
        ctx.quadraticCurveTo(CX + dir * (rx + 96), CY + 88, CX + dir * (rx + 62), CY + 170); ctx.stroke();
        ctx.restore();
        // 머리끈 (광택)
        var tx = CX + dir * (rx + 14), ty = CY - 42;
        ctx.fillStyle = rad(ctx, tx - 4, ty - 5, 1, tx, ty, 22,
          [[0, shade(s.eyeColor, 0.55)], [0.5, s.eyeColor], [1, shade(s.eyeColor, -0.35)]]);
        ctx.beginPath(); ctx.ellipse(tx, ty, 14, 18, dir * 0.3, 0, Math.PI * 2); ctx.fill();
        ctx.strokeStyle = shade(s.eyeColor, -0.45); ctx.lineWidth = 2; ctx.stroke();
        ctx.fillStyle = 'rgba(255,255,255,0.65)';
        ctx.beginPath(); ctx.ellipse(tx - 4, ty - 6, 3.5, 5, 0.3, 0, Math.PI * 2); ctx.fill();
      });
    } else if (s.backHair === 'ponytail') {
      var pPath = function () {
        ctx.beginPath();
        ctx.moveTo(CX + rx * 0.78, CY - 96);
        ctx.bezierCurveTo(CX + rx * 1.64, CY - 84, CX + rx * 1.80, CY + 62, CX + rx * 1.42, CY + 196);
        ctx.bezierCurveTo(CX + rx * 1.32, CY + 242, CX + rx * 1.26, CY + ry + 100, CX + rx * 1.16, CY + ry + 112);
        ctx.bezierCurveTo(CX + rx * 1.08, CY + 150, CX + rx * 1.14, CY + 60, CX + rx * 0.86, CY - 14);
        ctx.bezierCurveTo(CX + rx * 0.84, CY - 48, CX + rx * 0.78, CY - 72, CX + rx * 0.78, CY - 96);
        ctx.closePath();
      };
      pPath();
      ctx.fillStyle = lin(ctx, CX + rx, CY - 90, CX + rx * 1.3, CY + ry + 100,
        [[0, shade(hair, 0.14)], [0.45, hair], [0.85, shade(hair, -0.28)], [1, shade(hair, -0.46)]]);
      ctx.fill(); ctx.strokeStyle = outline; ctx.lineWidth = 2.4; ctx.stroke();
      ctx.save(); pPath(); ctx.clip();
      ctx.strokeStyle = strand; ctx.lineWidth = 2.4;
      ctx.beginPath(); ctx.moveTo(CX + rx * 1.06, CY - 60);
      ctx.bezierCurveTo(CX + rx * 1.5, CY - 10, CX + rx * 1.52, CY + 100, CX + rx * 1.3, CY + ry + 70); ctx.stroke();
      ctx.strokeStyle = light; ctx.lineWidth = 3.5;
      ctx.beginPath(); ctx.moveTo(CX + rx * 1.16, CY - 26);
      ctx.quadraticCurveTo(CX + rx * 1.62, CY + 60, CX + rx * 1.36, CY + 150); ctx.stroke();
      ctx.restore();
      var px = CX + rx * 0.86, py = CY - 80;
      ctx.fillStyle = rad(ctx, px - 5, py - 5, 1, px, py, 22,
        [[0, shade(s.eyeColor, 0.55)], [0.5, s.eyeColor], [1, shade(s.eyeColor, -0.35)]]);
      ctx.beginPath(); ctx.ellipse(px, py, 15, 19, -0.4, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = shade(s.eyeColor, -0.45); ctx.lineWidth = 2; ctx.stroke();
    }
    ctx.restore();
  }

  // ---------------------------------------------------------------- 옆머리 (얼굴 옆 잔머리 스트랜드)
  function drawSideLocks(ctx, s, geo) {
    var hair = s.hair, rx = geo.rx, ry = geo.ry;
    var outline = hairOutline(hair);
    var endY;
    if (s.backHair === 'short') endY = CY + ry * 0.46;
    else if (s.backHair === 'bob') endY = CY + ry * 0.72;
    else endY = Math.min(486, CY + ry * 1.0);
    if (s.bangs === 'swept') endY = Math.min(endY, CY + ry * 0.52);
    [-1, 1].forEach(function (d) {
      var xIn = CX + d * (rx * 0.80);
      var xOut = CX + d * (rx + 12);
      ctx.beginPath();
      ctx.moveTo(xIn, CY - ry * 0.70);
      ctx.quadraticCurveTo(xOut + d * 8, CY - ry * 0.2, xOut + d * 2, CY + ry * 0.18);
      ctx.quadraticCurveTo(xOut - d * 2, endY - 34, CX + d * (rx * 0.86), endY);
      ctx.quadraticCurveTo(CX + d * (rx * 0.76), CY + ry * 0.32, CX + d * (rx * 0.78), CY - ry * 0.48);
      ctx.closePath();
      ctx.fillStyle = lin(ctx, CX + d * rx * 0.7, CY - ry * 0.7, CX + d * rx * 0.9, endY,
        [[0, shade(hair, 0.12)], [0.5, hair], [1, shade(hair, -0.3)]]);
      ctx.fill();
      ctx.strokeStyle = outline; ctx.lineWidth = 2.2; ctx.lineJoin = 'round'; ctx.stroke();
      ctx.strokeStyle = rgba(shade(hair, 0.5), 0.5); ctx.lineWidth = 3; ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.moveTo(CX + d * (rx + 1), CY - ry * 0.34);
      ctx.quadraticCurveTo(CX + d * (rx + 6), CY, CX + d * (rx * 0.94), Math.min(endY - 12, CY + ry * 0.5));
      ctx.stroke();
      ctx.strokeStyle = rgba(shade(hair, -0.45), 0.45); ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(CX + d * (rx * 0.86), CY - ry * 0.42);
      ctx.quadraticCurveTo(CX + d * (rx * 0.88), CY + ry * 0.1, CX + d * (rx * 0.88), endY - 26);
      ctx.stroke();
    });
  }

  // ---------------------------------------------------------------- 의상 / 몸통
  function bodyPath(ctx) {
    ctx.beginPath();
    ctx.moveTo(CX - 180, SIZE);
    ctx.lineTo(CX - 174, 488);
    ctx.quadraticCurveTo(CX - 160, 430, CX - 70, 410);
    ctx.quadraticCurveTo(CX - 40, 398, CX - 34, 386);
    ctx.lineTo(CX + 34, 386);
    ctx.quadraticCurveTo(CX + 40, 398, CX + 70, 410);
    ctx.quadraticCurveTo(CX + 160, 430, CX + 174, 488);
    ctx.lineTo(CX + 180, SIZE);
    ctx.closePath();
  }

  function drawChestOpening(ctx, s, shape) {
    var skin = s.skin;
    ctx.save();
    ctx.beginPath();
    if (shape === 'v') {
      ctx.moveTo(CX - 46, 392); ctx.lineTo(CX + 46, 392); ctx.lineTo(CX + 5, 462); ctx.lineTo(CX - 5, 462);
    } else if (shape === 'round') {
      ctx.moveTo(CX - 50, 392); ctx.quadraticCurveTo(CX, 444, CX + 50, 392);
    } else {
      ctx.moveTo(CX - 34, 392); ctx.lineTo(CX + 34, 392); ctx.lineTo(CX, 450);
    }
    ctx.closePath();
    ctx.fillStyle = lin(ctx, 0, 392, 0, 462, [[0, shade(skin, -0.24)], [0.42, shade(skin, -0.06)], [1, shade(skin, 0.08)]]);
    ctx.fill();
    ctx.save(); ctx.clip();
    ctx.fillStyle = lin(ctx, 0, 388, 0, 436, [[0, 'rgba(86,38,54,0.46)'], [0.6, 'rgba(86,38,54,0.16)'], [1, 'rgba(86,38,54,0)']]);
    ctx.fillRect(CX - 70, 386, 140, 56);
    ctx.strokeStyle = rgba(shade(skin, -0.44), 0.55); ctx.lineWidth = 2.6; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(CX - 38, 416); ctx.quadraticCurveTo(CX - 22, 423, CX - 7, 419); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(CX + 38, 416); ctx.quadraticCurveTo(CX + 22, 423, CX + 7, 419); ctx.stroke();
    ctx.restore();
    ctx.strokeStyle = rgba(shade(skin, -0.5), 0.45); ctx.lineWidth = 2; ctx.stroke();
    ctx.restore();
  }

  function drawRibbonBow(ctx, x, y, col, scale) {
    var sc = scale || 1;
    var dark = shade(col, -0.36), light = shade(col, 0.42);
    ctx.save();
    ctx.translate(x, y); ctx.scale(sc, sc);
    ctx.lineJoin = 'round';
    ctx.strokeStyle = shade(col, -0.52); ctx.lineWidth = 2.6;
    // 꼬리
    ctx.fillStyle = lin(ctx, 0, 0, 0, 44, [[0, col], [1, dark]]);
    ctx.beginPath(); ctx.moveTo(-8, 8); ctx.lineTo(-22, 42); ctx.lineTo(-6, 36); ctx.lineTo(0, 14); ctx.closePath(); ctx.fill(); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(8, 8); ctx.lineTo(22, 42); ctx.lineTo(6, 36); ctx.lineTo(0, 14); ctx.closePath(); ctx.fill(); ctx.stroke();
    // 날개
    ctx.fillStyle = lin(ctx, -44, -22, 44, 22, [[0, light], [0.45, col], [1, dark]]);
    ctx.beginPath(); ctx.moveTo(0, 0); ctx.quadraticCurveTo(-24, -26, -46, -20); ctx.quadraticCurveTo(-40, 0, -46, 20); ctx.quadraticCurveTo(-24, 24, 0, 0); ctx.closePath(); ctx.fill(); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, 0); ctx.quadraticCurveTo(24, -26, 46, -20); ctx.quadraticCurveTo(40, 0, 46, 20); ctx.quadraticCurveTo(24, 24, 0, 0); ctx.closePath(); ctx.fill(); ctx.stroke();
    // 접힘 주름
    ctx.strokeStyle = 'rgba(45,20,35,0.32)'; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(-10, -2); ctx.quadraticCurveTo(-24, -8, -34, -8); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(10, -2); ctx.quadraticCurveTo(24, -8, 34, -8); ctx.stroke();
    // 매듭
    ctx.strokeStyle = shade(col, -0.5); ctx.lineWidth = 2.6;
    ctx.fillStyle = rad(ctx, -4, -4, 1, 0, 0, 16, [[0, light], [0.6, col], [1, dark]]);
    ctx.beginPath(); ctx.arc(0, 0, 12, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    ctx.restore();
  }

  function drawOutfit(ctx, s) {
    var o = s.outfit;
    ctx.save();
    bodyPath(ctx);
    var g;
    if (o === 'sailor') g = lin(ctx, 0, 388, 0, 512, [[0, '#41568F'], [0.55, '#2E3D6B'], [1, '#1E2848']]);
    else if (o === 'hoodie') g = lin(ctx, 0, 388, 0, 512, [[0, '#8CA8FF'], [0.5, '#6F8FF7'], [1, '#4C68D4']]);
    else if (o === 'shirt') g = lin(ctx, 0, 388, 0, 512, [[0, '#FFFFFF'], [0.55, '#F1F2F8'], [1, '#D7DAE6']]);
    else if (o === 'sweater') g = lin(ctx, 0, 388, 0, 512, [[0, '#F9F0DE'], [0.55, '#EFE3CF'], [1, '#D6C2A2']]);
    else g = lin(ctx, 0, 388, 0, 512, [[0, '#3B3E47'], [0.5, '#2B2D33'], [1, '#181A1F']]);
    ctx.fillStyle = g; ctx.fill();

    // 클립: 셀 셰이딩 + 의상 디테일
    ctx.save(); bodyPath(ctx); ctx.clip();
    // 어깨 입체 셰이딩 (왼쪽 하이라이트 → 오른쪽 음영)
    ctx.fillStyle = lin(ctx, CX - 180, 400, CX + 180, 512,
      [[0, 'rgba(255,255,255,0.18)'], [0.42, 'rgba(255,255,255,0)'], [1, 'rgba(0,0,0,0.20)']]);
    ctx.fillRect(0, 380, 512, 140);
    // 어깨 견봉 하이라이트 아크
    ctx.strokeStyle = 'rgba(255,255,255,0.22)'; ctx.lineWidth = 5; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(CX - 160, 436); ctx.quadraticCurveTo(CX - 120, 412, CX - 76, 408); ctx.stroke();

    if (o === 'sailor') {
      drawChestOpening(ctx, s, 'v');
      var cg = lin(ctx, 0, 400, 0, 476, [[0, '#FFFFFF'], [0.6, '#F3F5FB'], [1, '#D5DCEC']]);
      [-1, 1].forEach(function (d) {
        ctx.beginPath();
        ctx.moveTo(CX + d * 76, 399);
        ctx.quadraticCurveTo(CX + d * 44, 424, CX + d * 8, 468);
        ctx.lineTo(CX - d * 4, 458);
        ctx.quadraticCurveTo(CX + d * 26, 430, CX + d * 44, 400);
        ctx.closePath();
        ctx.fillStyle = cg; ctx.fill();
        ctx.strokeStyle = 'rgba(45,33,41,0.35)'; ctx.lineWidth = 2; ctx.stroke();
        ctx.strokeStyle = '#2E3D6B'; ctx.lineWidth = 4;
        ctx.beginPath();
        ctx.moveTo(CX + d * 66, 404);
        ctx.quadraticCurveTo(CX + d * 38, 428, CX + d * 10, 456);
        ctx.stroke();
      });
      drawRibbonBow(ctx, CX, 466, '#E5484D', 0.72);
    } else if (o === 'hoodie') {
      // 후드 안쪽 그늘
      ctx.fillStyle = lin(ctx, 0, 388, 0, 446, [[0, '#3D55B8'], [1, '#5E7BE6']]);
      ctx.beginPath(); ctx.ellipse(CX, 398, 72, 34, 0, 0, Math.PI); ctx.fill();
      ctx.strokeStyle = 'rgba(45,33,41,0.3)'; ctx.lineWidth = 2; ctx.stroke();
      // 후드 테두리 림
      ctx.strokeStyle = 'rgba(255,255,255,0.35)'; ctx.lineWidth = 5;
      ctx.beginPath(); ctx.ellipse(CX, 400, 78, 38, 0, 0.08 * Math.PI, 0.92 * Math.PI); ctx.stroke();
      // 끈
      [-1, 1].forEach(function (d) {
        ctx.strokeStyle = '#FFFFFF'; ctx.lineWidth = 7; ctx.lineCap = 'round';
        ctx.beginPath(); ctx.moveTo(CX + d * 20, 430); ctx.lineTo(CX + d * 23, 492); ctx.stroke();
        ctx.strokeStyle = 'rgba(160,172,215,0.75)'; ctx.lineWidth = 2.5;
        ctx.beginPath(); ctx.moveTo(CX + d * 21, 434); ctx.lineTo(CX + d * 24, 490); ctx.stroke();
        ctx.fillStyle = '#E8ECFA'; ctx.beginPath(); ctx.arc(CX + d * 23, 494, 5.5, 0, Math.PI * 2); ctx.fill();
      });
      // 주머니
      ctx.strokeStyle = '#425EC9'; ctx.lineWidth = 5; ctx.lineCap = 'round';
      ctx.beginPath(); ctx.moveTo(CX - 64, 498); ctx.quadraticCurveTo(CX, 478, CX + 64, 498); ctx.stroke();
      ctx.strokeStyle = 'rgba(255,255,255,0.25)'; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.moveTo(CX - 60, 502); ctx.quadraticCurveTo(CX, 482, CX + 60, 502); ctx.stroke();
    } else if (o === 'shirt') {
      drawChestOpening(ctx, s, 'v');
      [-1, 1].forEach(function (d) {
        ctx.fillStyle = lin(ctx, 0, 398, 0, 448, [[0, '#FFFFFF'], [1, '#DDE1EE']]);
        ctx.strokeStyle = 'rgba(45,33,41,0.32)'; ctx.lineWidth = 2.2; ctx.lineJoin = 'round';
        ctx.beginPath();
        ctx.moveTo(CX + d * 42, 398);
        ctx.lineTo(CX + d * 2, 444);
        ctx.lineTo(CX + d * 58, 440);
        ctx.quadraticCurveTo(CX + d * 54, 416, CX + d * 42, 398);
        ctx.closePath(); ctx.fill(); ctx.stroke();
      });
      // 넥타이
      ctx.fillStyle = lin(ctx, CX - 16, 0, CX + 16, 0, [[0, '#E5677A'], [0.5, '#D9485F'], [1, '#A9374C']]);
      ctx.strokeStyle = 'rgba(45,20,35,0.45)'; ctx.lineWidth = 2.4; ctx.lineJoin = 'round';
      ctx.beginPath(); ctx.moveTo(CX - 11, 426); ctx.lineTo(CX + 11, 426); ctx.lineTo(CX + 18, 450); ctx.lineTo(CX, 504); ctx.lineTo(CX - 18, 450); ctx.closePath(); ctx.fill(); ctx.stroke();
      ctx.fillStyle = '#E5677A';
      ctx.beginPath(); ctx.moveTo(CX - 13, 424); ctx.lineTo(CX + 13, 424); ctx.lineTo(CX + 8, 440); ctx.lineTo(CX - 8, 440); ctx.closePath(); ctx.fill(); ctx.stroke();
      ctx.strokeStyle = 'rgba(255,255,255,0.35)'; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(CX - 5, 446); ctx.lineTo(CX - 2, 486); ctx.stroke();
      ctx.strokeStyle = 'rgba(120,126,148,0.5)'; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(CX, 448); ctx.lineTo(CX, 512); ctx.stroke();
    } else if (o === 'sweater') {
      drawChestOpening(ctx, s, 'round');
      // 목 밴딩
      ctx.strokeStyle = '#D9C6A7'; ctx.lineWidth = 11; ctx.lineCap = 'round';
      ctx.beginPath(); ctx.arc(CX, 386, 52, 0.14 * Math.PI, 0.86 * Math.PI); ctx.stroke();
      ctx.strokeStyle = 'rgba(255,255,255,0.5)'; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(CX, 390, 52, 0.18 * Math.PI, 0.82 * Math.PI); ctx.stroke();
      // 밑단 짜임
      for (var row = 0; row < 2; row++) {
        ctx.strokeStyle = 'rgba(200,178,144,0.8)'; ctx.lineWidth = 4;
        ctx.beginPath(); ctx.moveTo(CX - 150, 480 + row * 18); ctx.lineTo(CX + 150, 480 + row * 18); ctx.stroke();
        ctx.strokeStyle = 'rgba(255,255,255,0.5)'; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(CX - 150, 476 + row * 18); ctx.lineTo(CX + 150, 476 + row * 18); ctx.stroke();
      }
      // 케이블 결
      ctx.strokeStyle = 'rgba(200,178,144,0.55)'; ctx.lineWidth = 3;
      [-70, -24, 24, 70].forEach(function (dx) {
        ctx.beginPath(); ctx.moveTo(CX + dx, 446); ctx.quadraticCurveTo(CX + dx + 6, 470, CX + dx, 512); ctx.stroke();
      });
    } else { // jacket
      ctx.fillStyle = lin(ctx, 0, 396, 0, 512, [[0, '#FFFFFF'], [1, '#DDE1EC']]);
      ctx.beginPath(); ctx.moveTo(CX - 48, 396); ctx.lineTo(CX + 48, 396); ctx.lineTo(CX + 14, 512); ctx.lineTo(CX - 14, 512); ctx.closePath(); ctx.fill();
      [-1, 1].forEach(function (d) {
        ctx.fillStyle = lin(ctx, 0, 398, 0, 500, [[0, '#3B3E48'], [1, '#1C1E24']]);
        ctx.strokeStyle = 'rgba(18,14,20,0.55)'; ctx.lineWidth = 2.4; ctx.lineJoin = 'round';
        ctx.beginPath();
        ctx.moveTo(CX + d * 50, 398);
        ctx.lineTo(CX + d * 118, 426);
        ctx.lineTo(CX + d * 66, 464);
        ctx.lineTo(CX + d * 16, 512);
        ctx.lineTo(CX + d * 30, 438);
        ctx.closePath(); ctx.fill(); ctx.stroke();
        ctx.strokeStyle = 'rgba(255,255,255,0.20)'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.moveTo(CX + d * 54, 402); ctx.lineTo(CX + d * 110, 428); ctx.stroke();
      });
    }
    // 어깨 솔기선
    ctx.strokeStyle = 'rgba(45,33,41,0.18)'; ctx.lineWidth = 2.5;
    [-1, 1].forEach(function (d) {
      ctx.beginPath(); ctx.moveTo(CX + d * 120, 418);
      ctx.quadraticCurveTo(CX + d * 134, 460, CX + d * 130, 512); ctx.stroke();
    });
    ctx.restore();

    // 따뜻한 외곽선
    ctx.strokeStyle = 'rgba(45,33,41,0.38)'; ctx.lineWidth = 2.2; ctx.lineJoin = 'round';
    bodyPath(ctx); ctx.stroke();
    ctx.restore();
  }

  function drawNeck(ctx, s, geo) {
    var skin = s.skin;
    var top = CY + geo.ry - 26;
    var g = lin(ctx, 0, top, 0, 432, [[0, shade(skin, -0.30)], [0.45, shade(skin, -0.16)], [1, shade(skin, -0.02)]]);
    ctx.beginPath();
    ctx.moveTo(CX - 28, top);
    ctx.quadraticCurveTo(CX - 29, 392, CX - 36, 404);
    ctx.quadraticCurveTo(CX - 30, 430, CX - 22, 436);
    ctx.lineTo(CX + 22, 436);
    ctx.quadraticCurveTo(CX + 30, 430, CX + 36, 404);
    ctx.quadraticCurveTo(CX + 29, 392, CX + 28, top);
    ctx.closePath();
    ctx.fillStyle = g; ctx.fill();
    // 턱 아래 드롭 섀도우
    ctx.save(); ctx.clip();
    ctx.fillStyle = lin(ctx, 0, top - 4, 0, top + 46,
      [[0, 'rgba(92,40,58,0.52)'], [0.55, 'rgba(92,40,58,0.22)'], [1, 'rgba(92,40,58,0)']]);
    ctx.fillRect(CX - 44, top - 6, 88, 60);
    ctx.fillStyle = lin(ctx, CX - 32, 0, CX + 32, 0,
      [[0, 'rgba(92,40,58,0.20)'], [0.3, 'rgba(92,40,58,0)'], [0.7, 'rgba(92,40,58,0)'], [1, 'rgba(92,40,58,0.20)']]);
    ctx.fillRect(CX - 40, top, 80, 60);
    ctx.restore();
    // 목선 (따뜻한 선화)
    ctx.strokeStyle = rgba(mixHex(shade(skin, -0.55), '#5A3340', 0.5), 0.55); ctx.lineWidth = 2; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(CX - 28, top + 8); ctx.quadraticCurveTo(CX - 29, 394, CX - 34, 404); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(CX + 28, top + 8); ctx.quadraticCurveTo(CX + 29, 394, CX + 34, 404); ctx.stroke();
  }

  function drawEars(ctx, s, geo) {
    var skin = s.skin;
    [-1, 1].forEach(function (d) {
      var ex = CX + d * (geo.rx - 2), ey = CY + geo.ry * 0.10;
      ctx.fillStyle = lin(ctx, 0, ey - 26, 0, ey + 26, [[0, shade(skin, 0.06)], [1, shade(skin, -0.14)]]);
      ctx.beginPath(); ctx.ellipse(ex, ey, 18, 26, d * 0.1, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = rgba(shade(skin, -0.55), 0.55); ctx.lineWidth = 2; ctx.stroke();
      ctx.fillStyle = rad(ctx, ex + d * 2, ey, 1, ex + d * 2, ey, 15,
        [[0, rgba(shade(skin, -0.38), 0.75)], [1, rgba(shade(skin, -0.2), 0)]]);
      ctx.beginPath(); ctx.ellipse(ex + d * 2, ey, 8, 14, d * 0.1, 0, Math.PI * 2); ctx.fill();
    });
  }

  function drawFaceShape(ctx, s, geo) {
    var skin = s.skin, hi = shade(skin, 0.26), lo = shade(skin, -0.12);
    var rx = geo.rx, ry = geo.ry;
    ctx.save();
    ctx.beginPath(); facePath(ctx, geo);
    ctx.fillStyle = lin(ctx, 0, CY - ry, 0, CY + ry,
      [[0, hi], [0.42, skin], [0.82, shade(skin, -0.04)], [1, lo]]);
    ctx.fill();
    // 클립: 입체 셀 음영
    ctx.save(); ctx.beginPath(); facePath(ctx, geo); ctx.clip();
    // 중앙 부드러운 방사광 + 측면 음영
    ctx.fillStyle = rad(ctx, CX, CY - ry * 0.12, rx * 0.12, CX, CY, rx * 1.15,
      [[0, 'rgba(255,255,255,0.22)'], [0.55, 'rgba(255,255,255,0.04)'], [0.82, 'rgba(255,255,255,0)'], [1, rgba(shade(skin, -0.34), 0.46)]]);
    ctx.fillRect(CX - rx - 4, CY - ry - 4, rx * 2 + 8, ry * 2 + 8);
    // 턱 아래 웜 섀도우
    ctx.fillStyle = lin(ctx, 0, CY + ry * 0.5, 0, CY + ry, [[0, 'rgba(176,78,84,0)'], [1, 'rgba(176,78,84,0.20)']]);
    ctx.fillRect(CX - rx, CY + ry * 0.4, rx * 2, ry);
    // 왼쪽 위 림 라이트
    ctx.fillStyle = rad(ctx, CX - rx * 0.72, CY - ry * 0.45, 2, CX - rx * 0.72, CY - ry * 0.45, rx * 0.7,
      [[0, 'rgba(255,255,255,0.28)'], [1, 'rgba(255,255,255,0)']]);
    ctx.fillRect(CX - rx, CY - ry, rx * 2, ry * 2);
    ctx.restore();
    // 따뜻한 선화
    ctx.strokeStyle = rgba(mixHex(shade(skin, -0.52), '#6B3A46', 0.45), 0.62);
    ctx.lineWidth = 2.2; ctx.lineJoin = 'round';
    ctx.beginPath(); facePath(ctx, geo); ctx.stroke();
    ctx.restore();
  }

  // 앞머리 아래 이마 그림자 (얼굴 클립 안에서 그라데이션)
  function drawForeheadShadow(ctx, s, geo) {
    var rx = geo.rx, ry = geo.ry;
    var yB = CY - ry * 0.30;
    var strong = s.bangs !== 'swept';
    ctx.save();
    ctx.beginPath(); facePath(ctx, geo); ctx.clip();
    var top = CY - ry * 1.05;
    ctx.fillStyle = lin(ctx, 0, top, 0, strong ? yB + 12 : CY - ry * 0.52,
      [[0, 'rgba(90,42,58,0.16)'], [0.72, 'rgba(90,42,58,' + (strong ? 0.13 : 0.02) + ')'], [1, 'rgba(90,42,58,0)']]);
    ctx.fillRect(CX - rx, top, rx * 2, ry);
    if (strong) {
      ctx.fillStyle = lin(ctx, 0, yB - 28, 0, yB + 16,
        [[0, 'rgba(90,42,58,0)'], [0.55, 'rgba(90,42,58,0.17)'], [1, 'rgba(90,42,58,0)']]);
      ctx.fillRect(CX - rx, yB - 28, rx * 2, 46);
    }
    ctx.restore();
  }

  // ---------------------------------------------------------------- 볼터치 (부드러운 방사형 블러시)
  function drawBlush(ctx, s, expr, geo, lines) {
    var level = Math.max(s.blush ? s.blushLevel : 0, expr.blush);
    if (level <= 0.01) return;
    var bx = geo.rx * 0.60, by = CY + geo.ry * 0.30;
    var radX = geo.rx * 0.31, radY = 21;
    [-1, 1].forEach(function (d) {
      ctx.save();
      ctx.translate(CX + d * bx, by);
      ctx.scale(1, radY / radX);
      var g = ctx.createRadialGradient(0, 0, 0, 0, 0, radX);
      g.addColorStop(0, 'rgba(255,116,140,' + (0.62 * level).toFixed(3) + ')');
      g.addColorStop(0.55, 'rgba(255,130,150,' + (0.34 * level).toFixed(3) + ')');
      g.addColorStop(1, 'rgba(255,140,160,0)');
      ctx.fillStyle = g;
      ctx.beginPath(); ctx.arc(0, 0, radX, 0, Math.PI * 2); ctx.fill();
      ctx.restore();
    });
    if (lines) {
      ctx.strokeStyle = 'rgba(220,70,100,0.82)'; ctx.lineWidth = 3.6; ctx.lineCap = 'round';
      [-1, 1].forEach(function (d) {
        for (var i = -1; i <= 1; i++) {
          var x = CX + d * bx + i * 13;
          ctx.beginPath(); ctx.moveTo(x - 4, by + 8); ctx.lineTo(x + 4, by - 8); ctx.stroke();
        }
      });
    }
  }

  // ---------------------------------------------------------------- 눈 (v2 보석 같은 입체 눈동자)
  function eyeCenter(side, geo) {
    return { x: CX + side * (geo.rx * 0.46), y: CY + 2 };
  }
  var LASH = '#2A1B26';

  function eyeMetrics(s, mode) {
    var shape = s.eyeShape;
    var rx = 25, ry = 29, irisR = 17;
    if (shape === 'almond') { rx = 30; ry = 23.5; irisR = 15.5; }
    else if (shape === 'sharp') { rx = 29; ry = 25; irisR = 15.5; }
    else if (shape === 'droopy') { rx = 29; ry = 25; irisR = 15.5; }
    else if (shape === 'sparkle') { rx = 27; ry = 31; irisR = 19; }
    else if (shape === 'cat') { rx = 27; ry = 27; irisR = 16.5; }
    if (mode === 'wide') { rx *= 1.10; ry *= 1.14; irisR *= 0.74; }
    if (mode === 'angry') { ry *= 0.88; }
    if (mode === 'sad') { ry *= 0.98; }
    if (mode === 'shy') { ry *= 0.86; }
    if (mode === 'half') { ry *= 0.98; }
    return { rx: rx, ry: ry, irisR: irisR };
  }

  // 위 눈꺼풀 모양으로 눈 흰자/홍채를 잘라 눈 모양 6종 실루엣을 만든다.
  function applyTopLidCut(ctx, x, y, rx, ry, side, shape, mode) {
    ctx.beginPath();
    if (mode === 'half') {
      var lidY = y - ry * 0.12;
      ctx.moveTo(x - rx - 16, lidY + 5);
      ctx.quadraticCurveTo(x, lidY - 6, x + rx + 16, lidY + 5);
      ctx.lineTo(x + rx + 16, y + ry + 30);
      ctx.lineTo(x - rx - 16, y + ry + 30);
    } else if (mode === 'angry') {
      var ix = x - side * rx * 1.25, ox = x + side * rx * 1.25;
      ctx.moveTo(ix, y - ry * 0.30);
      ctx.lineTo(ox, y - ry * 1.12);
      ctx.lineTo(ox + side * 60, y - ry * 1.12);
      ctx.lineTo(ox + side * 60, y + ry + 40);
      ctx.lineTo(ix - side * 60, y + ry + 40);
      ctx.lineTo(ix - side * 60, y - ry * 0.30);
    } else if (shape === 'sharp' || shape === 'cat') {
      var ix2 = x - side * rx * 1.25, ox2 = x + side * rx * 1.25;
      ctx.moveTo(ix2, y - ry * 0.72);
      ctx.quadraticCurveTo(x, y - ry * 1.08, ox2, y - ry * 1.24);
      ctx.lineTo(ox2 + side * 60, y - ry * 1.24);
      ctx.lineTo(ox2 + side * 60, y + ry + 40);
      ctx.lineTo(ix2 - side * 60, y + ry + 40);
      ctx.lineTo(ix2 - side * 60, y - ry * 0.72);
    } else if (shape === 'droopy') {
      var ix3 = x - side * rx * 1.25, ox3 = x + side * rx * 1.25;
      ctx.moveTo(ix3, y - ry * 1.20);
      ctx.quadraticCurveTo(x + side * rx * 0.2, y - ry * 1.08, ox3, y - ry * 0.52);
      ctx.lineTo(ox3 + side * 60, y - ry * 0.52);
      ctx.lineTo(ox3 + side * 60, y + ry + 40);
      ctx.lineTo(ix3 - side * 60, y + ry + 40);
      ctx.lineTo(ix3 - side * 60, y - ry * 1.20);
    } else {
      var ix4 = x - side * rx * 1.25, ox4 = x + side * rx * 1.25;
      ctx.moveTo(ix4, y - ry * 0.86);
      ctx.quadraticCurveTo(x, y - ry * 1.22, ox4, y - ry * 0.86);
      ctx.lineTo(ox4 + side * 60, y - ry * 0.86);
      ctx.lineTo(ox4 + side * 60, y + ry + 40);
      ctx.lineTo(ix4 - side * 60, y + ry + 40);
      ctx.lineTo(ix4 - side * 60, y - ry * 0.86);
    }
    ctx.closePath();
    ctx.clip();
  }

  function drawJewelEye(ctx, x, y, s, mode, geo, side) {
    var shape = s.eyeShape;
    var m = eyeMetrics(s, mode);
    var rx = m.rx, ry = m.ry, irisR = m.irisR;
    var eyeC = s.eyeColor;
    var outer = side;
    var gazeX = 0, gazeY = 0;
    if (mode === 'shy') { gazeX = side * -3.5; gazeY = 1.5; }
    if (mode === 'sad') { gazeY = 2.5; }
    if (mode === 'half') { gazeY = 1.2; }

    // 1) 눈 흰자 + 홍채 (눈꺼풀 클립)
    ctx.save();
    ctx.beginPath(); ctx.ellipse(x, y, rx, ry, 0, 0, Math.PI * 2); ctx.clip();
    applyTopLidCut(ctx, x, y, rx, ry, side, shape, mode);

    // 흰자 (윗부분 옅은 그림자 + 아래 웜 틴트)
    ctx.fillStyle = lin(ctx, 0, y - ry, 0, y + ry, [[0, '#D6D1E4'], [0.34, '#FFFFFF'], [0.8, '#FFFFFF'], [1, '#F4EAEF']]);
    ctx.fillRect(x - rx - 4, y - ry - 4, rx * 2 + 8, ry * 2 + 8);
    ctx.fillStyle = lin(ctx, 0, y - ry, 0, y - ry * 0.30, [[0, 'rgba(84,66,112,0.42)'], [1, 'rgba(84,66,112,0)']]);
    ctx.fillRect(x - rx - 4, y - ry - 4, rx * 2 + 8, ry * 0.9);

    // 2) 홍채 (상단 진한 음영 → 하단 발광)
    var ix = x + gazeX, iy = y + 1.5 + gazeY;
    var irx = irisR, iry = irisR * 1.13;
    ctx.fillStyle = shade(eyeC, -0.52);
    ctx.beginPath(); ctx.ellipse(ix, iy, irx * 1.07, iry * 1.05, 0, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = lin(ctx, 0, iy - iry, 0, iy + iry,
      [[0, shade(eyeC, -0.34)], [0.36, shade(eyeC, -0.04)], [0.68, eyeC], [0.9, shade(eyeC, 0.42)], [1, shade(eyeC, 0.62)]]);
    ctx.beginPath(); ctx.ellipse(ix, iy, irx, iry, 0, 0, Math.PI * 2); ctx.fill();

    ctx.save();
    ctx.beginPath(); ctx.ellipse(ix, iy, irx, iry, 0, 0, Math.PI * 2); ctx.clip();
    // 아래쪽 발광 반사광
    ctx.fillStyle = rad(ctx, ix, iy + iry * 0.52, 0.5, ix, iy + iry * 0.52, irx * 0.92,
      [[0, 'rgba(255,255,255,0.80)'], [0.4, rgba(shade(eyeC, 0.72), 0.72)], [1, rgba(shade(eyeC, 0.5), 0)]]);
    ctx.fillRect(ix - irx * 1.1, iy - iry, irx * 2.2, iry * 2);
    // 위쪽 진한 음영
    ctx.fillStyle = lin(ctx, 0, iy - iry, 0, iy - iry * 0.08, [[0, 'rgba(16,8,28,0.55)'], [1, 'rgba(16,8,28,0)']]);
    ctx.fillRect(ix - irx * 1.1, iy - iry, irx * 2.2, iry * 1.05);
    // 하이라이트 아크 (아래쪽 밝은 반사 테두리)
    ctx.strokeStyle = 'rgba(255,255,255,0.85)'; ctx.lineWidth = 2.4; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.ellipse(ix, iy, irx * 0.78, iry * 0.80, 0, Math.PI * 0.14, Math.PI * 0.86); ctx.stroke();
    ctx.strokeStyle = rgba(shade(eyeC, 0.8), 0.55); ctx.lineWidth = 1.6;
    ctx.beginPath(); ctx.ellipse(ix, iy, irx * 0.62, iry * 0.66, 0, Math.PI * 0.2, Math.PI * 0.8); ctx.stroke();
    // 3) 동공
    ctx.fillStyle = '#1A1222';
    if (shape === 'cat') {
      ctx.beginPath(); ctx.ellipse(ix, iy, irx * 0.24, iry * 0.84, 0, 0, Math.PI * 2); ctx.fill();
    } else if (shape === 'sparkle') {
      ctx.beginPath(); ctx.ellipse(ix, iy, irx * 0.40, iry * 0.46, 0, 0, Math.PI * 2); ctx.fill();
    } else {
      ctx.beginPath(); ctx.ellipse(ix, iy, irx * 0.42, iry * 0.48, 0, 0, Math.PI * 2); ctx.fill();
    }
    ctx.fillStyle = 'rgba(255,255,255,0.10)';
    ctx.beginPath(); ctx.ellipse(ix, iy - iry * 0.1, irx * 0.30, iry * 0.34, 0, 0, Math.PI * 2); ctx.fill();
    ctx.restore();

    // 4) 2~3중 하이라이트 (물방울 + 별)
    ctx.fillStyle = '#FFFFFF';
    ctx.beginPath(); ctx.ellipse(ix - irx * 0.40, iy - iry * 0.44, irx * 0.33, irx * 0.40, -0.35, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath(); ctx.arc(ix + irx * 0.40, iy + iry * 0.30, irx * 0.16, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = 'rgba(255,255,255,0.92)';
    ctx.beginPath(); ctx.arc(ix + irx * 0.10, iy - iry * 0.62, irx * 0.09, 0, Math.PI * 2); ctx.fill();
    if (shape === 'sparkle') {
      star(ctx, ix + irx * 0.26, iy - iry * 0.06, irx * 0.46, '#FFFFFF');
      star(ctx, ix - irx * 0.30, iy + iry * 0.36, irx * 0.22, '#FFFFFF');
    } else if (shape === 'round' || shape === 'almond' || shape === 'cat') {
      star(ctx, ix + irx * 0.30, iy - iry * 0.12, irx * 0.20, 'rgba(255,255,255,0.92)');
    }
    if (mode === 'sad') {
      ctx.fillStyle = 'rgba(180,232,255,0.9)';
      ctx.beginPath(); ctx.ellipse(ix, iy + iry * 0.66, irx * 0.80, irx * 0.26, 0, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = 'rgba(255,255,255,0.85)';
      ctx.beginPath(); ctx.arc(ix - irx * 0.30, iy + iry * 0.62, irx * 0.10, 0, Math.PI * 2); ctx.fill();
    }
    ctx.restore(); // 눈꺼풀 클립 해제

    // 5) 쌍꺼풀 주름선
    if (mode !== 'half') {
      ctx.strokeStyle = 'rgba(150,92,92,0.45)'; ctx.lineWidth = 2.2; ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.moveTo(x - rx * 0.72, y - ry * 0.86);
      ctx.quadraticCurveTo(x, y - ry * 1.14 - 1, x + rx * 0.74, y - ry * 0.84);
      ctx.stroke();
    }

    // 6) 윗속눈썹 라인 (눈 모양 6종 + 감정별)
    ctx.strokeStyle = LASH; ctx.fillStyle = LASH; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    function lashArc(innerY, ctrlY, outerY, outerWing, width, innerStart) {
      ctx.lineWidth = width;
      ctx.beginPath();
      ctx.moveTo(x - outer * rx * (innerStart || 1.0), innerY);
      ctx.quadraticCurveTo(x, ctrlY, x + outer * rx, outerY);
      ctx.stroke();
      // 바깥 눈꼬리 날개(윙)
      ctx.beginPath();
      ctx.moveTo(x + outer * rx * 0.94, outerY + 1);
      ctx.quadraticCurveTo(x + outer * (rx + outerWing * 0.55), outerY - outerWing * 0.28, x + outer * (rx + outerWing), outerY - outerWing * 0.72);
      ctx.quadraticCurveTo(x + outer * (rx + outerWing * 0.5), outerY + outerWing * 0.14, x + outer * rx * 0.90, outerY + 5.5);
      ctx.closePath(); ctx.fill();
      // 속눈썹 가닥 2개
      ctx.lineWidth = Math.max(2.4, width * 0.36);
      for (var i = 0; i < 2; i++) {
        var bx = x + outer * rx * (0.70 + i * 0.16);
        var by = y - ry * (0.96 - i * 0.06);
        ctx.beginPath();
        ctx.moveTo(bx, by + 2);
        ctx.lineTo(bx + outer * (5 + i * 2), by - 7 - i * 2);
        ctx.stroke();
      }
    }
    if (mode === 'half') {
      var lidY2 = y - ry * 0.12;
      ctx.lineWidth = 7.5;
      ctx.beginPath();
      ctx.moveTo(x - outer * rx * 1.02, lidY2 + 4);
      ctx.quadraticCurveTo(x, lidY2 - 7, x + outer * rx * 1.02, lidY2 + 2);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(x + outer * rx * 0.94, lidY2 + 3);
      ctx.quadraticCurveTo(x + outer * (rx + 7), lidY2 - 2, x + outer * (rx + 14), lidY2 - 9);
      ctx.quadraticCurveTo(x + outer * (rx + 6), lidY2 + 4, x + outer * rx * 0.88, lidY2 + 8);
      ctx.closePath(); ctx.fill();
    } else if (shape === 'sharp') {
      lashArc(y - ry * 0.46, y - ry * 1.06, y - ry * 0.88, 15, 8.2, 1.04);
      ctx.beginPath(); ctx.moveTo(x + outer * rx * 0.86, y - ry * 0.86);
      ctx.quadraticCurveTo(x + outer * (rx + 6), y - ry * 1.42, x + outer * (rx + 18), y - ry * 1.64);
      ctx.lineTo(x + outer * (rx + 8), y - ry * 1.02); ctx.closePath(); ctx.fill();
    } else if (shape === 'cat') {
      lashArc(y - ry * 0.52, y - ry * 1.08, y - ry * 0.82, 17, 8.2, 1.04);
      ctx.beginPath(); ctx.moveTo(x + outer * rx * 0.86, y - ry * 0.80);
      ctx.quadraticCurveTo(x + outer * (rx + 8), y - ry * 1.36, x + outer * (rx + 20), y - ry * 1.70);
      ctx.lineTo(x + outer * (rx + 10), y - ry * 0.98); ctx.closePath(); ctx.fill();
    } else if (shape === 'droopy') {
      lashArc(y - ry * 0.62, y - ry * 1.18, y - ry * 0.28, 9, 8, 1.0);
    } else if (shape === 'almond') {
      lashArc(y - ry * 0.56, y - ry * 1.16, y - ry * 0.62, 14, 8, 1.04);
    } else if (shape === 'sparkle') {
      lashArc(y - ry * 0.52, y - ry * 1.18, y - ry * 0.56, 13, 8, 1.04);
    } else { // round
      lashArc(y - ry * 0.48, y - ry * 1.24, y - ry * 0.50, 12, 8, 1.04);
    }
    if (mode === 'angry') {
      ctx.lineWidth = 6.5;
      ctx.beginPath();
      ctx.moveTo(x - outer * rx * 1.02, y - ry * 0.34);
      ctx.quadraticCurveTo(x - outer * rx * 0.2, y - ry * 0.88, x + outer * rx * 0.96, y - ry * 0.92);
      ctx.stroke();
    }

    // 7) 아래 속눈썹 (바깥쪽 얇게)
    ctx.strokeStyle = 'rgba(42,27,38,0.55)'; ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(x + outer * rx * 0.62, y + ry * 0.86);
    ctx.quadraticCurveTo(x + outer * rx * 0.98, y + ry * 0.58, x + outer * rx * 1.0, y + ry * 0.10);
    ctx.stroke();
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

  function drawClosedEye(ctx, x, y, archUp, color, w, side) {
    var outer = side || 1;
    ctx.strokeStyle = color; ctx.lineWidth = w || 7.5; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    if (archUp) {
      // 웃는 눈 (∩) — 바깥쪽 속눈썹 강조
      ctx.beginPath();
      ctx.moveTo(x - 26, y + 10);
      ctx.quadraticCurveTo(x, y - 24, x + 26, y + 10);
      ctx.stroke();
      ctx.lineWidth = 4.2;
      ctx.beginPath(); ctx.moveTo(x + outer * 22, y + 4); ctx.quadraticCurveTo(x + outer * 31, y - 2, x + outer * 36, y - 8); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(x + outer * 11, y - 8); ctx.quadraticCurveTo(x + outer * 18, y - 14, x + outer * 22, y - 18); ctx.stroke();
      ctx.strokeStyle = 'rgba(150,92,92,0.35)'; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(x - 16, y + 18); ctx.quadraticCurveTo(x, y + 24, x + 16, y + 18); ctx.stroke();
    } else {
      // 깜빡임 (⌣)
      ctx.beginPath();
      ctx.moveTo(x - 25, y + 3);
      ctx.quadraticCurveTo(x, y + 19, x + 25, y + 3);
      ctx.stroke();
      ctx.lineWidth = 3.6;
      ctx.beginPath(); ctx.moveTo(x + outer * 22, y + 12); ctx.lineTo(x + outer * 31, y + 15); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(x + outer * 14, y + 15); ctx.lineTo(x + outer * 20, y + 21); ctx.stroke();
      ctx.strokeStyle = 'rgba(150,92,92,0.30)'; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(x - 18, y - 8); ctx.quadraticCurveTo(x, y - 14, x + 18, y - 8); ctx.stroke();
    }
  }

  function drawEyes(ctx, s, expr, geo) {
    var L = eyeCenter(-1, geo), R = eyeCenter(1, geo);
    var mode = expr.eyes;
    var leftMode = mode, rightMode = mode;
    if (mode === 'winkL') { leftMode = 'happy'; rightMode = 'open'; }
    else if (mode === 'winkR') { rightMode = 'happy'; leftMode = 'open'; }

    [
      { p: L, m: leftMode, side: -1 },
      { p: R, m: rightMode, side: 1 }
    ].forEach(function (it) {
      if (it.m === 'blink') drawClosedEye(ctx, it.p.x, it.p.y, false, LASH, 7.5, it.side);
      else if (it.m === 'happy') drawClosedEye(ctx, it.p.x, it.p.y, true, LASH, 7.5, it.side);
      else drawJewelEye(ctx, it.p.x, it.p.y, s, it.m, geo, it.side);
    });
  }

  // ---------------------------------------------------------------- 눈썹
  function drawBrows(ctx, s, expr, geo) {
    var col = mixHex(shade(s.hair, -0.5), '#3A2830', 0.45);
    var by = CY - geo.ry * 0.30;
    var span = 26;
    var raise = 0, tilt = 0; // tilt>0 바깥쪽 올라감(화남), tilt<0 안쪽 올라감(슬픔)
    if (expr.brow === 'up') raise = -4;
    else if (expr.brow === 'upBig') raise = -13;
    else if (expr.brow === 'angry') { tilt = 10; raise = 2; }
    else if (expr.brow === 'sad') tilt = -8;
    var w = s.brow === 'thick' ? 10 : s.brow === 'straight' ? 7 : 5.5;
    if (s.brow === 'straight') span = 24;

    [-1, 1].forEach(function (side) {
      var x = CX + side * (geo.rx * 0.46), y = by + raise;
      var outerX = x + side * span, innerX = x - side * span;
      var outerY = y - tilt, innerY = y + tilt;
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
    var line = '#9A3B58', fillDark = '#9E2F4E', fill = '#C24262', tongue = '#F58BA4', tongueDark = '#E06F8C';
    ctx.strokeStyle = line; ctx.lineWidth = 5.2; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    switch (expr.mouth) {
      case 'smile':
        ctx.beginPath(); ctx.moveTo(CX - 18, my - 3); ctx.quadraticCurveTo(CX, my + 13, CX + 18, my - 3); ctx.stroke();
        ctx.strokeStyle = rgba(line, 0.65); ctx.lineWidth = 3;
        ctx.beginPath(); ctx.moveTo(CX - 18, my - 3); ctx.lineTo(CX - 23, my - 6); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(CX + 18, my - 3); ctx.lineTo(CX + 23, my - 6); ctx.stroke();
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
      case 'open': {
        var og = lin(ctx, 0, my - 16, 0, my + 24, [[0, fillDark], [1, fill]]);
        ctx.fillStyle = og;
        ctx.beginPath(); ctx.ellipse(CX, my + 4, 17, 20, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.save(); ctx.beginPath(); ctx.ellipse(CX, my + 4, 17, 20, 0, 0, Math.PI * 2); ctx.clip();
        ctx.fillStyle = tongue; ctx.beginPath(); ctx.ellipse(CX, my + 17, 11, 8, 0, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = 'rgba(255,255,255,0.55)'; ctx.beginPath(); ctx.ellipse(CX - 5, my - 11, 5, 2.4, -0.2, 0, Math.PI * 2); ctx.fill();
        ctx.restore();
        break;
      }
      case 'bigSmile': {
        ctx.fillStyle = lin(ctx, 0, my - 8, 0, my + 34, [[0, fillDark], [0.6, fill], [1, tongueDark]]);
        ctx.beginPath(); ctx.moveTo(CX - 34, my - 8); ctx.quadraticCurveTo(CX, my + 42, CX + 34, my - 8); ctx.closePath(); ctx.fill(); ctx.stroke();
        ctx.save(); ctx.beginPath(); ctx.moveTo(CX - 34, my - 8); ctx.quadraticCurveTo(CX, my + 42, CX + 34, my - 8); ctx.closePath(); ctx.clip();
        ctx.fillStyle = tongue; ctx.beginPath(); ctx.ellipse(CX, my + 19, 17, 9, 0, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = 'rgba(255,255,255,0.92)';
        ctx.beginPath(); ctx.moveTo(CX - 24, my - 8); ctx.quadraticCurveTo(CX, my + 4, CX + 24, my - 8);
        ctx.lineTo(CX + 30, my - 12); ctx.lineTo(CX - 30, my - 12); ctx.closePath(); ctx.fill();
        ctx.restore();
        break;
      }
      case 'o':
        ctx.fillStyle = lin(ctx, 0, my - 12, 0, my + 20, [[0, fillDark], [1, fill]]);
        ctx.beginPath(); ctx.ellipse(CX, my + 4, 12, 16, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        break;
      case 'smallO':
        ctx.fillStyle = lin(ctx, 0, my - 6, 0, my + 14, [[0, fillDark], [1, fill]]);
        ctx.beginPath(); ctx.ellipse(CX, my + 3, 7, 9, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        break;
      default:
        ctx.beginPath(); ctx.moveTo(CX - 17, my - 2); ctx.quadraticCurveTo(CX, my + 12, CX + 17, my - 2); ctx.stroke();
    }
    // 코 (작은 그림자 + 포인트)
    ctx.strokeStyle = rgba(shade(s.skin, -0.42), 0.8); ctx.lineWidth = 3.2; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(CX - 3, CY + geo.ry * 0.24); ctx.quadraticCurveTo(CX, CY + geo.ry * 0.26, CX + 3, CY + geo.ry * 0.25); ctx.stroke();
    // 입 아래 은은한 그림자
    ctx.fillStyle = 'rgba(150,70,80,0.10)';
    ctx.beginPath(); ctx.ellipse(CX, my + 42, 16, 4, 0, 0, Math.PI * 2); ctx.fill();
  }

  // ---------------------------------------------------------------- 앞머리 (다층 스트랜드 + 엔젤링)
  function bangsPath(ctx, s, geo) {
    var rx = geo.rx, ry = geo.ry;
    var top = CY - 20;
    var capRx = rx + 12;
    var yB = CY - ry * 0.30;

    if (s.bangs === 'straight' || s.bangs === 'hime') {
      ctx.moveTo(CX - capRx, top - 4);
      ctx.lineTo(CX - capRx - 2, yB - 18);
      var pts = [
        [-1.00, -16], [-0.78, 4], [-0.58, -8], [-0.30, 10], [-0.06, -6],
        [0.20, 10], [0.46, -8], [0.70, 4], [1.00, -16]
      ];
      for (var i = 0; i < pts.length; i++) ctx.lineTo(CX + pts[i][0] * capRx, yB + pts[i][1]);
      ctx.lineTo(CX + capRx, top - 4);
      ctx.closePath();
    } else if (s.bangs === 'side') {
      ctx.moveTo(CX - capRx, top - 4);
      ctx.quadraticCurveTo(CX - capRx * 1.02, yB - 2, CX - capRx * 0.42, yB + 14);
      ctx.quadraticCurveTo(CX + capRx * 0.34, yB + 26, CX + capRx * 0.86, yB - 46);
      ctx.quadraticCurveTo(CX + capRx * 0.72, top - 22, CX + capRx, top - 4);
      ctx.closePath();
    } else if (s.bangs === 'curtain') {
      ctx.moveTo(CX - 4, top);
      ctx.quadraticCurveTo(CX - capRx * 0.22, yB - 30, CX - capRx * 0.96, yB + 8);
      ctx.lineTo(CX - capRx, top - 4);
      ctx.closePath();
      ctx.moveTo(CX + 4, top);
      ctx.quadraticCurveTo(CX + capRx * 0.22, yB - 30, CX + capRx * 0.96, yB + 8);
      ctx.lineTo(CX + capRx, top - 4);
      ctx.closePath();
      ctx.moveTo(CX - 10, top);
      ctx.quadraticCurveTo(CX - 4, yB - 8, CX - 12, yB + 16);
      ctx.quadraticCurveTo(CX + 2, yB - 2, CX + 10, top);
      ctx.closePath();
    } else if (s.bangs === 'spiky') {
      ctx.moveTo(CX - capRx, top - 4);
      ctx.lineTo(CX - capRx - 2, yB - 6);
      var sp = [
        [-0.92, 24], [-0.70, -12], [-0.50, 22], [-0.28, -14], [-0.06, 20],
        [0.18, -14], [0.42, 22], [0.66, -12], [0.90, 22]
      ];
      for (var j = 0; j < sp.length; j++) ctx.lineTo(CX + sp[j][0] * capRx, yB + sp[j][1]);
      ctx.lineTo(CX + capRx, top - 4);
      ctx.closePath();
    } else { // swept
      ctx.moveTo(CX - capRx, top - 4);
      ctx.quadraticCurveTo(CX - capRx * 0.96, CY - ry * 0.56, CX - capRx * 0.30, CY - ry * 0.66);
      ctx.quadraticCurveTo(CX + capRx * 0.42, CY - ry * 0.74, CX + capRx * 0.94, CY - ry * 0.40);
      ctx.lineTo(CX + capRx, top - 4);
      ctx.closePath();
    }
  }

  // 앞머리 테두리(윗면 닫힘선 제외 — 정수리 캡과 이어지도록)
  function bangsEdgePath(ctx, s, geo) {
    var rx = geo.rx, ry = geo.ry;
    var top = CY - 20;
    var capRx = rx + 12;
    var yB = CY - ry * 0.30;
    if (s.bangs === 'straight' || s.bangs === 'hime') {
      ctx.moveTo(CX - capRx, top - 4);
      ctx.lineTo(CX - capRx - 2, yB - 18);
      var pts = [[-1.00, -16], [-0.78, 4], [-0.58, -8], [-0.30, 10], [-0.06, -6], [0.20, 10], [0.46, -8], [0.70, 4], [1.00, -16]];
      for (var i = 0; i < pts.length; i++) ctx.lineTo(CX + pts[i][0] * capRx, yB + pts[i][1]);
      ctx.lineTo(CX + capRx, top - 4);
    } else if (s.bangs === 'side') {
      ctx.moveTo(CX - capRx, top - 4);
      ctx.quadraticCurveTo(CX - capRx * 1.02, yB - 2, CX - capRx * 0.42, yB + 14);
      ctx.quadraticCurveTo(CX + capRx * 0.34, yB + 26, CX + capRx * 0.86, yB - 46);
      ctx.quadraticCurveTo(CX + capRx * 0.72, top - 22, CX + capRx, top - 4);
    } else if (s.bangs === 'curtain') {
      ctx.moveTo(CX - 4, top);
      ctx.quadraticCurveTo(CX - capRx * 0.22, yB - 30, CX - capRx * 0.96, yB + 8);
      ctx.lineTo(CX - capRx, top - 4);
      ctx.moveTo(CX + 4, top);
      ctx.quadraticCurveTo(CX + capRx * 0.22, yB - 30, CX + capRx * 0.96, yB + 8);
      ctx.lineTo(CX + capRx, top - 4);
      ctx.moveTo(CX - 10, top);
      ctx.quadraticCurveTo(CX - 4, yB - 8, CX - 12, yB + 16);
      ctx.quadraticCurveTo(CX + 2, yB - 2, CX + 10, top);
    } else if (s.bangs === 'spiky') {
      ctx.moveTo(CX - capRx, top - 4);
      ctx.lineTo(CX - capRx - 2, yB - 6);
      var sp = [[-0.92, 24], [-0.70, -12], [-0.50, 22], [-0.28, -14], [-0.06, 20], [0.18, -14], [0.42, 22], [0.66, -12], [0.90, 22]];
      for (var j = 0; j < sp.length; j++) ctx.lineTo(CX + sp[j][0] * capRx, yB + sp[j][1]);
      ctx.lineTo(CX + capRx, top - 4);
    } else { // swept
      ctx.moveTo(CX - capRx, top - 4);
      ctx.quadraticCurveTo(CX - capRx * 0.96, CY - ry * 0.56, CX - capRx * 0.30, CY - ry * 0.66);
      ctx.quadraticCurveTo(CX + capRx * 0.42, CY - ry * 0.74, CX + capRx * 0.94, CY - ry * 0.40);
      ctx.lineTo(CX + capRx, top - 4);
    }
  }

  // 애니메 엔젤링(정수리 광택 밴드) — 정수리 캡 클립 안에서 호출
  function drawAngelRing(ctx, s, geo) {
    var hair = s.hair;
    var capRx = geo.rx + 12, capRy = geo.ry + 12;
    var cy = CY - 20;
    var lum = lumOf(hair);
    var isLight = lum > 0.7;
    var hiCol = isLight ? '#FFFFFF' : mixHex(shade(hair, 0.62), '#FFFFFF', 0.32);
    var hi2Col = isLight ? '#FFFFFF' : mixHex(shade(hair, 0.36), '#FFFFFF', 0.18);
    var y0 = cy - capRy * 0.56;
    var w = capRx * 0.74;
    var N = 36;
    var i, x, u;
    function archY(xx) {
      u = (xx - CX) / w;
      return y0 - 12 + 14 * u * u;
    }
    // 메인 엔젤링 밴드 (윗선 매끄럽게, 아랫선은 물결 톱니 — 아래로 갈수록 부드럽게 사라짐)
    ctx.beginPath();
    for (i = 0; i <= N; i++) {
      x = CX - w + (2 * w) * i / N;
      if (i === 0) ctx.moveTo(x, archY(x)); else ctx.lineTo(x, archY(x));
    }
    for (i = N; i >= 0; i--) {
      x = CX - w + (2 * w) * i / N;
      var tooth = (i % 2 === 0) ? 13 : 5;
      ctx.lineTo(x, archY(x) + tooth);
    }
    ctx.closePath();
    var ringG = lin(ctx, 0, y0 - 14, 0, y0 + 22,
      [[0, rgba(hiCol, isLight ? 0.78 : 0.62)], [0.55, rgba(hiCol, isLight ? 0.52 : 0.40)], [1, rgba(hiCol, 0.06)]]);
    ctx.fillStyle = ringG;
    ctx.fill();
    // 두 번째 옅은 밴드
    ctx.beginPath();
    var w2 = w * 0.92;
    for (i = 0; i <= N; i++) {
      u = (i / N) * 2 - 1;
      x = CX + u * w2;
      var yy = y0 + 20 + 14 * u * u;
      if (i === 0) ctx.moveTo(x, yy); else ctx.lineTo(x, yy);
    }
    for (i = N; i >= 0; i--) {
      u = (i / N) * 2 - 1;
      x = CX + u * w2;
      var tooth2 = (i % 2 === 0) ? 7 : 2;
      ctx.lineTo(x, y0 + 20 + 14 * u * u + tooth2);
    }
    ctx.closePath();
    ctx.fillStyle = rgba(hi2Col, isLight ? 0.34 : 0.26);
    ctx.fill();
    // 가닥 윤기 스트릭
    ctx.strokeStyle = rgba(hiCol, 0.46); ctx.lineWidth = 3.6; ctx.lineCap = 'round';
    [-0.52, -0.20, 0.14, 0.46].forEach(function (k) {
      var sx = CX + k * w;
      var sy = archY(sx) + 26;
      ctx.beginPath(); ctx.moveTo(sx, sy); ctx.quadraticCurveTo(sx + 4, sy + 12, sx + 1, sy + 24); ctx.stroke();
    });
    // 작은 글린트
    ctx.fillStyle = 'rgba(255,255,255,0.85)';
    [[-0.44, -0.5], [-0.08, -0.1], [0.30, -0.4], [0.56, 0.2]].forEach(function (p) {
      var gx = CX + p[0] * w;
      var gy = archY(gx) + 6 + p[1] * 8;
      ctx.beginPath(); ctx.arc(gx, gy, 3.2, 0, Math.PI * 2); ctx.fill();
    });
  }

  function drawBangs(ctx, s, geo) {
    var hair = s.hair, rx = geo.rx, ry = geo.ry;
    var outline = hairOutline(hair);
    var strand = rgba(shade(hair, -0.42), 0.55);
    var top = CY - 20, capRx = rx + 12, capRy = ry + 12;
    var yB = CY - ry * 0.30;

    // 정수리 캡 (위쪽 반원)
    ctx.fillStyle = lin(ctx, 0, top - capRy, 0, top, [[0, shade(hair, 0.18)], [0.55, hair], [1, shade(hair, -0.14)]]);
    ctx.beginPath(); ctx.ellipse(CX, top, capRx, capRy, 0, Math.PI, 2 * Math.PI); ctx.closePath(); ctx.fill();

    // 정수리 캡 클립: 엔젤링 하이라이트 + 결 스트랜드
    ctx.save();
    ctx.beginPath(); ctx.ellipse(CX, top, capRx, capRy, 0, Math.PI, 2 * Math.PI); ctx.closePath(); ctx.clip();
    drawAngelRing(ctx, s, geo);
    // 정수리 결 가닥
    ctx.strokeStyle = strand; ctx.lineWidth = 2.4; ctx.lineCap = 'round';
    [-0.78, -0.42, -0.06, 0.32, 0.66].forEach(function (k) {
      ctx.beginPath();
      ctx.moveTo(CX + k * capRx * 0.42, top - capRy * 0.96);
      ctx.quadraticCurveTo(CX + k * capRx * 0.86, top - capRy * 0.6, CX + k * capRx, top - 8);
      ctx.stroke();
    });
    ctx.restore();
    // 캡 테두리
    ctx.strokeStyle = outline; ctx.lineWidth = 2.5; ctx.lineJoin = 'round';
    ctx.beginPath(); ctx.ellipse(CX, top, capRx, capRy, 0, Math.PI, 2 * Math.PI); ctx.closePath(); ctx.stroke();

    // 앞머리 실루엣 (그라데이션) — 윗면 닫힘선 없이 채우고, 테두리만 따로 그린다
    ctx.save();
    ctx.beginPath(); bangsPath(ctx, s, geo);
    ctx.fillStyle = lin(ctx, CX - capRx, top - capRy * 0.6, CX + capRx * 0.5, yB + 34,
      [[0, shade(hair, 0.10)], [0.42, hair], [1, shade(hair, -0.26)]]);
    ctx.fill();
    ctx.strokeStyle = outline; ctx.lineWidth = 2.5; ctx.lineJoin = 'round'; ctx.lineCap = 'round';
    ctx.beginPath(); bangsEdgePath(ctx, s, geo); ctx.stroke();
    // 프린지 클립: 결 가닥
    ctx.save();
    ctx.beginPath(); bangsPath(ctx, s, geo); ctx.clip();
    ctx.strokeStyle = strand; ctx.lineWidth = 2.2;
    if (s.bangs === 'straight' || s.bangs === 'hime') {
      [-0.72, -0.36, 0.02, 0.38, 0.72].forEach(function (k) {
        var bx = CX + k * capRx;
        ctx.beginPath(); ctx.moveTo(bx - 4, top - 6); ctx.quadraticCurveTo(bx + 2, yB - 14, bx + k * 8, yB + 8); ctx.stroke();
      });
    } else if (s.bangs === 'spiky') {
      [-0.80, -0.40, 0.0, 0.40, 0.80].forEach(function (k) {
        var bx = CX + k * capRx;
        ctx.beginPath(); ctx.moveTo(bx, top - 6); ctx.quadraticCurveTo(bx + 6, yB - 12, bx + k * 6, yB + 12); ctx.stroke();
      });
    } else if (s.bangs === 'curtain') {
      [-0.66, -0.36, 0.36, 0.66].forEach(function (k) {
        var bx = CX + k * capRx;
        ctx.beginPath(); ctx.moveTo(bx * 0.4, top - 6); ctx.quadraticCurveTo(bx * 0.9, yB - 20, bx, yB + 4); ctx.stroke();
      });
    } else if (s.bangs === 'swept') {
      [0.02, 0.3, 0.58, 0.82].forEach(function (k) {
        var bx = CX + k * capRx;
        ctx.beginPath(); ctx.moveTo(CX - capRx * 0.2, CY - ry * 0.72);
        ctx.quadraticCurveTo(bx, CY - ry * 0.7, bx + 12, CY - ry * 0.36); ctx.stroke();
      });
    } else { // side
      [0.1, 0.42, 0.72].forEach(function (k) {
        var bx = CX - capRx * 0.6 + k * capRx * 1.5;
        ctx.beginPath(); ctx.moveTo(CX - capRx * 0.2, top - 8);
        ctx.quadraticCurveTo(bx, yB - 6, bx + 10, yB + 12); ctx.stroke();
      });
    }
    ctx.restore();
    ctx.restore();

    // 히메컷 옆머리 (얼굴 옆 긴 앞머리)
    if (s.bangs === 'hime') {
      [-1, 1].forEach(function (d) {
        var x0 = CX + d * (rx + 2), x1 = CX + d * (rx + 30);
        ctx.beginPath();
        ctx.moveTo(x0, top - 4);
        ctx.lineTo(x1, top - 4);
        ctx.quadraticCurveTo(x1 + d * 4, CY + ry * 0.72, x1 - d * 4, CY + ry * 0.98);
        ctx.quadraticCurveTo(x0 + d * 4, CY + ry * 1.02, x0, CY + ry * 0.92);
        ctx.closePath();
        ctx.fillStyle = lin(ctx, 0, top - 4, 0, CY + ry, [[0, shade(hair, 0.1)], [0.55, hair], [1, shade(hair, -0.28)]]);
        ctx.fill();
        ctx.strokeStyle = outline; ctx.lineWidth = 2.4; ctx.stroke();
        ctx.strokeStyle = rgba(shade(hair, 0.5), 0.5); ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(CX + d * (rx + 16), top + 26);
        ctx.quadraticCurveTo(CX + d * (rx + 22), CY + ry * 0.6, CX + d * (rx + 10), CY + ry * 0.88);
        ctx.stroke();
      });
    }
  }

  // ---------------------------------------------------------------- 액세서리
  function drawAccessories(ctx, s, geo) {
    var acc = s.accessories;
    if (acc.indexOf('halo') >= 0) {
      ctx.save();
      var hg = lin(ctx, CX - 64, 0, CX + 64, 0, [[0, '#F8D778'], [0.5, '#F4B740'], [1, '#D9952A']]);
      ctx.strokeStyle = hg; ctx.lineWidth = 9;
      ctx.shadowColor = 'rgba(244,183,64,0.6)'; ctx.shadowBlur = 14;
      ctx.beginPath(); ctx.ellipse(CX, CY - geo.ry - 42, 64, 15, 0, 0, Math.PI * 2); ctx.stroke();
      ctx.shadowBlur = 0;
      ctx.strokeStyle = 'rgba(255,255,255,0.75)'; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.ellipse(CX, CY - geo.ry - 45, 52, 9, 0, Math.PI * 1.1, Math.PI * 1.9); ctx.stroke();
      ctx.restore();
    }
    if (acc.indexOf('catEars') >= 0) {
      var hair = s.hair, dark = hairOutline(hair);
      [-1, 1].forEach(function (d) {
        ctx.fillStyle = lin(ctx, 0, CY - geo.ry - 74, 0, CY - geo.ry * 0.74,
          [[0, shade(hair, 0.08)], [1, shade(hair, -0.24)]]);
        ctx.strokeStyle = dark; ctx.lineWidth = 3; ctx.lineJoin = 'round';
        ctx.beginPath();
        ctx.moveTo(CX + d * geo.rx * 0.70, CY - geo.ry * 0.74);
        ctx.lineTo(CX + d * geo.rx * 0.66, CY - geo.ry - 74);
        ctx.lineTo(CX + d * geo.rx * 0.20, CY - geo.ry * 0.92);
        ctx.closePath(); ctx.fill(); ctx.stroke();
        ctx.fillStyle = lin(ctx, 0, CY - geo.ry - 44, 0, CY - geo.ry * 0.8, [[0, '#FFD0DA'], [1, '#FF9DB2']]);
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
      ctx.strokeStyle = 'rgba(255,255,255,0.22)'; ctx.lineWidth = 4;
      ctx.beginPath(); ctx.ellipse(CX, CY - 24, geo.rx + 22, geo.ry + 14, 0, Math.PI * 1.25, Math.PI * 1.75); ctx.stroke();
      [-1, 1].forEach(function (d) {
        roundRect(ctx, CX + d * (geo.rx + 12) - 24, CY - 30, 48, 78, 20);
        ctx.fillStyle = lin(ctx, CX + d * (geo.rx + 12) - 24, 0, CX + d * (geo.rx + 12) + 24, 0,
          [[0, '#5A5E6B'], [0.5, '#474A55'], [1, '#33353D']]);
        ctx.fill();
        ctx.strokeStyle = 'rgba(20,16,24,0.5)'; ctx.lineWidth = 2.4; ctx.stroke();
        ctx.fillStyle = rad(ctx, CX + d * (geo.rx + 12) - 4, CY + 5, 1, CX + d * (geo.rx + 12), CY + 9, 14,
          [[0, shade(s.eyeColor, 0.5)], [0.6, s.eyeColor], [1, shade(s.eyeColor, -0.3)]]);
        ctx.beginPath(); ctx.arc(CX + d * (geo.rx + 12), CY + 9, 13, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = 'rgba(255,255,255,0.7)';
        ctx.beginPath(); ctx.arc(CX + d * (geo.rx + 12) - 4, CY + 4, 3.4, 0, Math.PI * 2); ctx.fill();
      });
      ctx.restore();
    }
    if (acc.indexOf('ribbon') >= 0) {
      ctx.save();
      ctx.translate(CX - geo.rx * 0.58, CY - geo.ry * 0.90);
      ctx.rotate(-0.32);
      drawRibbonBow(ctx, 0, 0, s.eyeColor, 0.72);
      ctx.restore();
    }
    if (acc.indexOf('glasses') >= 0) {
      var L = eyeCenter(-1, geo), R = eyeCenter(1, geo);
      var r = 40;
      ctx.save();
      [L, R].forEach(function (p) {
        ctx.fillStyle = lin(ctx, p.x - r, p.y + 2 - r, p.x + r, p.y + 2 + r,
          [[0, 'rgba(255,255,255,0.34)'], [0.45, 'rgba(210,230,255,0.14)'], [1, 'rgba(255,255,255,0.22)']]);
        ctx.beginPath(); ctx.arc(p.x, p.y + 2, r, 0, Math.PI * 2); ctx.fill();
      });
      ctx.strokeStyle = '#2D2129'; ctx.lineWidth = 7; ctx.lineCap = 'round';
      [L, R].forEach(function (p) {
        ctx.beginPath(); ctx.arc(p.x, p.y + 2, r, 0, Math.PI * 2); ctx.stroke();
      });
      ctx.beginPath(); ctx.moveTo(L.x + r, L.y - 2); ctx.quadraticCurveTo(CX, L.y - 16, R.x - r, R.y - 2); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(L.x - r, L.y); ctx.lineTo(CX - geo.rx - 8, L.y - 6); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(R.x + r, R.y); ctx.lineTo(CX + geo.rx + 8, R.y - 6); ctx.stroke();
      // 렌즈 하이라이트
      ctx.strokeStyle = 'rgba(255,255,255,0.7)'; ctx.lineWidth = 4;
      [L, R].forEach(function (p) {
        ctx.beginPath(); ctx.arc(p.x, p.y + 2, r - 10, Math.PI * 1.12, Math.PI * 1.42); ctx.stroke();
      });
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
      [[L.x - 26, L.y + 22], [R.x + 26, R.y + 22]].forEach(function (p) {
        var cy = p[1];
        ctx.fillStyle = 'rgba(127,211,255,0.95)';
        ctx.beginPath();
        ctx.moveTo(p[0], cy - 18);
        ctx.bezierCurveTo(p[0] + 12, cy - 2, p[0] + 10, cy + 14, p[0], cy + 14);
        ctx.bezierCurveTo(p[0] - 10, cy + 14, p[0] - 12, cy - 2, p[0], cy - 18);
        ctx.closePath(); ctx.fill();
        ctx.strokeStyle = 'rgba(70,150,200,0.55)'; ctx.lineWidth = 1.6; ctx.stroke();
        ctx.fillStyle = 'rgba(255,255,255,0.95)';
        ctx.beginPath(); ctx.ellipse(p[0] - 3, cy + 1, 2.6, 4, 0.2, 0, Math.PI * 2); ctx.fill();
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
      ctx.fillStyle = 'rgba(255,255,255,0.85)';
      ctx.beginPath(); ctx.arc(CX - geo.rx - 16, CY - geo.ry * 0.34, 4, 0, Math.PI * 2); ctx.fill();
      ctx.beginPath(); ctx.arc(CX + geo.rx + 16, CY - geo.ry * 0.06, 3, 0, Math.PI * 2); ctx.fill();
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
    drawForeheadShadow(ctx, s, geo);
    drawBrows(ctx, s, expr, geo);
    drawBlush(ctx, s, expr, geo, (expr.extra || []).indexOf('blushLines') >= 0);
    drawEyes(ctx, s, expr, geo);
    drawMouth(ctx, s, expr, geo);
    drawSideLocks(ctx, s, geo);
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
    VERSION: RENDERER_VERSION,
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
