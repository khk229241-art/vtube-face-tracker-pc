/* Avatar Studio — 3D VRM(.vrm = GLB+JSON) 순수 JS 점검기 (외부 라이브러리 0 · 오프라인 100%)
 *
 * vtube-face-tracker-pc/tracker_core/avatar_studio.py 의 inspect_vrm_file() 과 같은 규칙으로
 * VRM 0.x / 1.0 버전·이름/작가·ARKit 52·핵심 12·세부 감정 프리셋 누락을 진단한다.
 * 손상되었거나 VRM이 아닌 파일은 예외 없이 { ok:false, error } 로 안전하게 거부한다.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.VRMInspector = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  // openxr_arkit_mapper.py: ARKIT_52 (순서 동일)
  var ARKIT_52 = [
    'browDownLeft', 'browDownRight', 'browInnerUp', 'browOuterUpLeft', 'browOuterUpRight',
    'cheekPuff', 'cheekSquintLeft', 'cheekSquintRight', 'eyeBlinkLeft', 'eyeBlinkRight',
    'eyeLookDownLeft', 'eyeLookDownRight', 'eyeLookInLeft', 'eyeLookInRight',
    'eyeLookOutLeft', 'eyeLookOutRight', 'eyeLookUpLeft', 'eyeLookUpRight',
    'eyeSquintLeft', 'eyeSquintRight', 'eyeWideLeft', 'eyeWideRight',
    'jawForward', 'jawLeft', 'jawOpen', 'jawRight', 'mouthClose',
    'mouthDimpleLeft', 'mouthDimpleRight', 'mouthFrownLeft', 'mouthFrownRight',
    'mouthFunnel', 'mouthLeft', 'mouthLowerDownLeft', 'mouthLowerDownRight',
    'mouthPressLeft', 'mouthPressRight', 'mouthPucker', 'mouthRight',
    'mouthRollLower', 'mouthRollUpper', 'mouthShrugLower', 'mouthShrugUpper',
    'mouthSmileLeft', 'mouthSmileRight', 'mouthStretchLeft', 'mouthStretchRight',
    'mouthUpperUpLeft', 'mouthUpperUpRight', 'noseSneerLeft', 'noseSneerRight', 'tongueOut'
  ];
  // performance.py: LOW_12 (순서 동일)
  var LOW_12 = [
    'eyeBlinkLeft', 'eyeBlinkRight', 'eyeSquintLeft', 'eyeSquintRight', 'jawOpen',
    'mouthSmileLeft', 'mouthSmileRight', 'mouthFrownLeft', 'mouthFrownRight',
    'browInnerUp', 'browDownLeft', 'browDownRight'
  ];
  // avatar_studio.py: EXTENDED_EMOTION_ALIASES
  var EXTENDED_EMOTION_ALIASES = {
    'joy/happy': ['joy', 'happy'],
    'sorrow/sad': ['sorrow', 'sad'],
    'angry': ['angry'],
    'fun/relaxed': ['fun', 'relaxed'],
    'surprised': ['surprised', 'surprise']
  };
  // emotion_engine.py 의 EMOTION_TO_VMC(9감정 → VRM 프리셋) 기준 대응표
  var VMC_EMOTION_MAP = [
    { emotion: 'neutral', label: '무표정', aliases: ['neutral'] },
    { emotion: 'happy', label: '기쁨', aliases: ['joy', 'happy'] },
    { emotion: 'sad', label: '슬픔', aliases: ['sorrow', 'sad'] },
    { emotion: 'angry', label: '화남', aliases: ['angry'] },
    { emotion: 'surprised', label: '놀람', aliases: ['surprised', 'surprise'] },
    { emotion: 'shy', label: '수줍음', aliases: ['fun', 'relaxed'] },
    { emotion: 'sleepy', label: '졸림', aliases: [] },
    { emotion: 'wink_left', label: '왼눈 윙크', aliases: ['blink_l', 'eyeblinkleft'] },
    { emotion: 'wink_right', label: '오른눈 윙크', aliases: ['blink_r', 'eyeblinkright'] }
  ];

  var CHUNK_JSON = 0x4E4F534A; // 'JSON'
  var CHUNK_BIN = 0x004E4942;  // 'BIN\0'

  function vErr(msg) {
    var e = new Error(msg);
    e.name = 'ValueError';
    return e;
  }

  function baseReport() {
    return {
      ok: false,
      is_vrm: false,
      format: null,
      version: null,
      meta: { name: '', author: '', authors: [] },
      expressions: [],
      preset_expressions: [],
      custom_expressions: [],
      morph_target_names: [],
      arkit52_present: [],
      arkit52_missing: ARKIT_52.slice(),
      arkit52_coverage: 0,
      core12_present: [],
      core12_missing: LOW_12.slice(),
      extended_emotions: {},
      extended_emotions_missing: [],
      emotion9: [],
      emotion9_missing: [],
      expression_groups: [],
      thumbnail: null,
      warnings: [],
      error: null
    };
  }

  /* GLB → { doc, bin }  (손상 시 Error throw) */
  function parseGlb(input) {
    var bytes = input instanceof Uint8Array ? input
      : (input instanceof ArrayBuffer ? new Uint8Array(input) : null);
    if (!bytes) throw vErr('ArrayBuffer 또는 Uint8Array가 필요합니다');
    var len = bytes.length;
    if (len < 20) throw vErr('파일이 너무 작습니다 (GLB 헤더 없음)');
    var dv = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    var magic = String.fromCharCode(bytes[0], bytes[1], bytes[2], bytes[3]);
    if (magic !== 'glTF') throw vErr('glTF/GLB 매직 헤더가 아닙니다 (VRM/GLB 파일이 아님)');
    var version = dv.getUint32(4, true);
    if (version !== 2) throw vErr('지원하지 않는 glTF 버전입니다: ' + version);
    var declared = dv.getUint32(8, true);
    if (declared > len) throw vErr('파일이 잘렸습니다 (선언 길이 ' + declared + ' > 실제 ' + len + ')');

    var off = 12, doc = null, bin = null, jsonError = null;
    while (off + 8 <= len) {
      var clen = dv.getUint32(off, true);
      var ctype = dv.getUint32(off + 4, true);
      off += 8;
      if (off + clen > len) throw vErr('청크 길이가 파일 범위를 벗어났습니다 (손상된 파일)');
      if (ctype === CHUNK_JSON && doc === null) {
        var slice = bytes.subarray(off, off + clen);
        var text;
        try {
          text = new TextDecoder('utf-8', { fatal: true }).decode(slice);
        } catch (e) {
          throw vErr('JSON 청크 파싱 실패: ' + (e && e.message ? e.message : e));
        }
        try {
          doc = JSON.parse(text);
        } catch (e2) {
          jsonError = 'JSON 청크 파싱 실패: ' + (e2 && e2.message ? e2.message : e2);
        }
        if (jsonError) throw vErr(jsonError);
        if (!doc || typeof doc !== 'object' || Array.isArray(doc)) throw vErr('JSON 청크가 객체가 아닙니다');
      } else if (ctype === CHUNK_BIN && bin === null) {
        bin = bytes.subarray(off, off + clen);
      }
      off += clen;
    }
    if (!doc) throw vErr('JSON 청크가 없습니다');
    return { doc: doc, bin: bin };
  }

  function isPlainObject(v) { return !!v && typeof v === 'object' && !Array.isArray(v); }

  function collectMorphTargetNames(doc) {
    var names = [], seen = {};
    var meshes = Array.isArray(doc.meshes) ? doc.meshes : [];
    function push(list) {
      if (!Array.isArray(list)) return;
      for (var i = 0; i < list.length; i++) {
        var n = list[i];
        if (typeof n === 'string' && !seen[n]) { seen[n] = true; names.push(n); }
      }
    }
    for (var m = 0; m < meshes.length; m++) {
      var mesh = meshes[m];
      if (!isPlainObject(mesh)) continue;
      if (isPlainObject(mesh.extras)) push(mesh.extras.targetNames);
      var prims = Array.isArray(mesh.primitives) ? mesh.primitives : [];
      for (var p = 0; p < prims.length; p++) {
        var prim = prims[p];
        if (isPlainObject(prim) && isPlainObject(prim.extras)) push(prim.extras.targetNames);
      }
    }
    return names;
  }

  function pickThumbnail(doc, bin, imageIndex) {
    try {
      if (!isPlainObject(doc) || typeof imageIndex !== 'number' || imageIndex < 0) return null;
      var images = Array.isArray(doc.images) ? doc.images : [];
      var img = images[imageIndex];
      if (!isPlainObject(img)) return null;
      var bvIdx = img.bufferView;
      var bvs = Array.isArray(doc.bufferViews) ? doc.bufferViews : [];
      if (typeof bvIdx !== 'number' || !bvs[bvIdx] || !bin) return null;
      var bv = bvs[bvIdx];
      var start = (bv.byteOffset || 0) + 0;
      var blen = bv.byteLength || 0;
      if (blen <= 0 || start + blen > bin.length) return null;
      var data = bin.subarray(start, start + blen);
      var mime = null;
      if (data.length >= 8 && data[0] === 0x89 && data[1] === 0x50 && data[2] === 0x4E && data[3] === 0x47) mime = 'image/png';
      else if (data.length >= 3 && data[0] === 0xFF && data[1] === 0xD8 && data[2] === 0xFF) mime = 'image/jpeg';
      else if (typeof img.mimeType === 'string' && img.mimeType.indexOf('image/') === 0) mime = img.mimeType;
      if (!mime) return null;
      return { mime: mime, data: data };
    } catch (e) {
      return null;
    }
  }

  /* inspect(input) — ArrayBuffer / Uint8Array → 리포트 객체 (절대 throw 하지 않음) */
  function inspect(input) {
    var report = baseReport();
    var parsed;
    try {
      parsed = parseGlb(input);
    } catch (e) {
      report.error = (e && e.name ? e.name : 'Error') + ': ' + (e && e.message ? e.message : e);
      return report;
    }
    var doc = parsed.doc, bin = parsed.bin;
    var exts = isPlainObject(doc.extensions) ? doc.extensions : {};
    var vrm0 = isPlainObject(exts.VRM) ? exts.VRM : null;
    var vrm1 = isPlainObject(exts.VRMC_vrm) ? exts.VRMC_vrm : null;

    var presets = [], customs = [], allExpr = [], groups = [];
    var thumbIdx = null;

    if (vrm0) {
      report.is_vrm = true;
      report.format = 'VRM 0.x';
      var ver = vrm0.exporterVersion;
      if (!ver && isPlainObject(vrm0.meta)) ver = vrm0.meta.exporterVersion;
      report.version = ver ? String(ver) : '0.x';
      var meta0 = isPlainObject(vrm0.meta) ? vrm0.meta : null;
      if (meta0) {
        report.meta.name = typeof meta0.title === 'string' ? meta0.title : '';
        var author0 = typeof meta0.author === 'string' ? meta0.author : '';
        report.meta.author = author0;
        report.meta.authors = author0 ? [author0] : [];
        if (typeof meta0.texture === 'number') thumbIdx = meta0.texture;
      }
      var bsm = isPlainObject(vrm0.blendShapeMaster) ? vrm0.blendShapeMaster : null;
      var blGroups = bsm && Array.isArray(bsm.blendShapeGroups) ? bsm.blendShapeGroups : [];
      for (var i = 0; i < blGroups.length; i++) {
        var g = blGroups[i];
        if (!isPlainObject(g)) continue;
        var preset = String(g.presetName == null ? '' : g.presetName).toLowerCase();
        var gname = String(g.name || preset || '');
        allExpr.push(gname);
        if (preset && preset !== 'unknown' && preset !== 'neutral') presets.push(preset);
        else if (preset !== 'neutral') customs.push(gname);
        var binds0 = [];
        if (Array.isArray(g.binds)) {
          for (var b = 0; b < g.binds.length; b++) {
            var bd = g.binds[b];
            if (!isPlainObject(bd)) continue;
            binds0.push({ node: Number(bd.mesh), index: Number(bd.index), weight: bd.weight == null ? 1 : Number(bd.weight) });
          }
        }
        groups.push({ name: gname, preset: preset, binds: binds0, isBinary: !!g.isBinary });
      }
    } else if (vrm1) {
      report.is_vrm = true;
      report.format = 'VRM 1.0';
      report.version = String(vrm1.specVersion || '1.0');
      var meta1 = isPlainObject(vrm1.meta) ? vrm1.meta : null;
      if (meta1) {
        report.meta.name = typeof meta1.name === 'string' ? meta1.name : '';
        if (Array.isArray(meta1.authors)) report.meta.authors = meta1.authors.filter(function (a) { return typeof a === 'string'; });
        else if (typeof meta1.authors === 'string') report.meta.authors = [meta1.authors];
        report.meta.author = report.meta.authors.join(', ');
        if (typeof meta1.thumbnailImage === 'number') thumbIdx = meta1.thumbnailImage;
      }
      var exprs = isPlainObject(vrm1.expressions) ? vrm1.expressions : {};
      var presetMap = isPlainObject(exprs.preset) ? exprs.preset : {};
      var customMap = isPlainObject(exprs.custom) ? exprs.custom : {};
      function addGroup(key, obj, isCustom) {
        if (!isPlainObject(obj) || Object.keys(obj).length === 0) return;
        var k = String(key);
        if (isCustom) { customs.push(k); presets.push(k.toLowerCase()); }
        else { presets.push(k.toLowerCase()); }
        allExpr.push(k);
        var binds1 = [];
        if (Array.isArray(obj.morphTargetBinds)) {
          for (var q = 0; q < obj.morphTargetBinds.length; q++) {
            var b1 = obj.morphTargetBinds[q];
            if (!isPlainObject(b1)) continue;
            binds1.push({ node: Number(b1.node), index: Number(b1.index), weight: b1.weight == null ? 1 : Number(b1.weight) });
          }
        }
        groups.push({ name: k, preset: isCustom ? '' : k.toLowerCase(), binds: binds1, isBinary: !!obj.isBinary });
      }
      Object.keys(presetMap).forEach(function (k) { addGroup(k, presetMap[k], false); });
      Object.keys(customMap).forEach(function (k) { addGroup(k, customMap[k], true); });
    } else {
      report.format = 'glTF (VRM 확장 없음)';
      report.warnings.push('VRM 확장(VRM / VRMC_vrm)이 없는 일반 glTF/GLB입니다 — VRM 아바타가 아닐 수 있습니다.');
      report.error = 'VRM 확장이 없습니다';
      return report;
    }

    var morphNames = collectMorphTargetNames(doc);
    report.morph_target_names = morphNames;
    report.preset_expressions = presets;
    report.custom_expressions = customs;
    report.expressions = allExpr;
    report.expression_groups = groups;
    report.thumbnail = pickThumbnail(doc, bin, thumbIdx);

    var pool = {};
    morphNames.forEach(function (n) { pool[String(n).toLowerCase()] = true; });
    allExpr.forEach(function (n) { pool[String(n).toLowerCase()] = true; });
    presets.forEach(function (n) { pool[String(n)] = true; });

    report.arkit52_present = ARKIT_52.filter(function (n) { return !!pool[n.toLowerCase()]; });
    report.arkit52_missing = ARKIT_52.filter(function (n) { return !pool[n.toLowerCase()]; });
    report.arkit52_coverage = Math.round((report.arkit52_present.length / ARKIT_52.length) * 1000) / 10;
    report.core12_present = LOW_12.filter(function (n) { return !!pool[n.toLowerCase()]; });
    report.core12_missing = LOW_12.filter(function (n) { return !pool[n.toLowerCase()]; });

    var ext = {}, missingExt = [];
    Object.keys(EXTENDED_EMOTION_ALIASES).forEach(function (label) {
      var aliases = EXTENDED_EMOTION_ALIASES[label], matched = null;
      for (var a = 0; a < aliases.length; a++) {
        if (pool[aliases[a]]) { matched = aliases[a]; break; }
      }
      ext[label] = { found: matched !== null, matched: matched };
      if (matched === null) missingExt.push(label);
    });
    report.extended_emotions = ext;
    report.extended_emotions_missing = missingExt;

    // tracker 9감정(happy/sad/angry/surprised/shy/sleepy/wink_left/wink_right/neutral) 대응
    report.emotion9 = VMC_EMOTION_MAP.map(function (m) {
      if (m.emotion === 'sleepy') return { emotion: m.emotion, label: m.label, status: 'none', matched: null };
      if (m.emotion === 'neutral' && report.format === 'VRM 1.0') {
        return { emotion: m.emotion, label: m.label, status: 'base', matched: '(기본 표정)' };
      }
      var hit = null;
      for (var q = 0; q < m.aliases.length; q++) {
        if (pool[m.aliases[q]]) { hit = m.aliases[q]; break; }
      }
      return { emotion: m.emotion, label: m.label, status: hit ? 'found' : 'missing', matched: hit };
    });
    report.emotion9_missing = report.emotion9.filter(function (e) { return e.status === 'missing'; }).map(function (e) { return e.emotion; });

    if (report.arkit52_missing.length) {
      report.warnings.push('ARKit 52 중 ' + report.arkit52_missing.length + '개가 모프타깃에 없습니다 — PerfectSync 표정은 일부만 동작합니다.');
    }
    if (missingExt.length) {
      report.warnings.push('세부 감정 프리셋 누락: ' + missingExt.join(', '));
    }
    report.ok = true;
    return report;
  }

  function summaryText(report) {
    if (!report || !report.ok) return '진단 실패: ' + (report && report.error ? report.error : '알 수 없는 오류');
    var lines = [];
    lines.push((report.format || '') + ' ' + (report.version || '') + ' · 표정 ' + (report.expressions || []).length + '개');
    lines.push('ARKit 52: ' + (report.arkit52_present || []).length + '/52 (' + report.arkit52_coverage + '%) · 핵심 12: ' + (report.core12_present || []).length + '/12');
    var miss = report.arkit52_missing || [];
    if (miss.length) lines.push('누락 ARKit: ' + miss.slice(0, 10).join(', ') + (miss.length > 10 ? ' …' : ''));
    var ext = report.extended_emotions || {};
    var have = [], lack = [];
    Object.keys(ext).forEach(function (k) { (ext[k].found ? have : lack).push(k); });
    lines.push('세부 감정 프리셋: 있음 ' + (have.join(', ') || '없음') + ' / 누락 ' + (lack.join(', ') || '없음'));
    return lines.join('\n');
  }

  return {
    ARKIT_52: ARKIT_52,
    LOW_12: LOW_12,
    EXTENDED_EMOTION_ALIASES: EXTENDED_EMOTION_ALIASES,
    VMC_EMOTION_MAP: VMC_EMOTION_MAP,
    inspect: inspect,
    parseGlb: parseGlb,
    summaryText: summaryText
  };
});
