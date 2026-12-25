/* Avatar Studio — 미니 ZIP 빌더 (외부 CDN 0 · 오프라인 100%)
 * Store(무압축, method 0) + CRC32 방식의 표준 ZIP을 순수 JS로 만든다.
 * UTF-8 파일 이름(플래그 0x0800)을 지원하며, Python zipfile / Windows 탐색기 / macOS에서 그대로 열린다.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.ZipBuilder = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var CRC_TABLE = (function () {
    var t = new Uint32Array(256);
    for (var n = 0; n < 256; n++) {
      var c = n;
      for (var k = 0; k < 8; k++) c = (c & 1) ? (0xEDB88320 ^ (c >>> 1)) : (c >>> 1);
      t[n] = c >>> 0;
    }
    return t;
  })();

  function crc32(bytes) {
    var c = 0xFFFFFFFF;
    for (var i = 0; i < bytes.length; i++) c = CRC_TABLE[(c ^ bytes[i]) & 0xFF] ^ (c >>> 8);
    return (c ^ 0xFFFFFFFF) >>> 0;
  }

  function utf8(str) {
    if (typeof TextEncoder !== 'undefined') return new TextEncoder().encode(String(str));
    // 아주 오래된 환경 폴백
    var esc = unescape(encodeURIComponent(String(str)));
    var out = new Uint8Array(esc.length);
    for (var i = 0; i < esc.length; i++) out[i] = esc.charCodeAt(i);
    return out;
  }

  function toBytes(data) {
    if (data instanceof Uint8Array) return data;
    if (data instanceof ArrayBuffer) return new Uint8Array(data);
    if (ArrayBuffer.isView(data)) return new Uint8Array(data.buffer, data.byteOffset, data.byteLength);
    if (typeof data === 'string') return utf8(data);
    throw new TypeError('ZIP 항목 데이터는 Uint8Array / string / ArrayBuffer 여야 합니다.');
  }

  function dosDateTime(date) {
    var d = date instanceof Date ? date : new Date();
    var year = Math.max(1980, d.getFullYear());
    var time = ((d.getHours() & 0x1F) << 11) | ((d.getMinutes() & 0x3F) << 5) | ((Math.floor(d.getSeconds() / 2)) & 0x1F);
    var day = (((year - 1980) & 0x7F) << 9) | (((d.getMonth() + 1) & 0x0F) << 5) | (d.getDate() & 0x1F);
    return { time: time, date: day };
  }

  function safeName(name) {
    var n = String(name == null ? '' : name).replace(/\\/g, '/').replace(/^\/+/, '');
    if (!n || /(^|\/)\.\.(\/|$)/.test(n)) throw new Error('잘못된 ZIP 파일 이름: ' + name);
    return n;
  }

  /* buildZip(files, opts) → Uint8Array
   * files: [{ name: 'idle_open.png', data: Uint8Array | string }]
   * opts: { date?: Date }
   */
  function buildZip(files, opts) {
    if (!Array.isArray(files) || files.length === 0) throw new Error('ZIP에 넣을 파일이 없습니다.');
    if (files.length > 0xFFFF) throw new Error('ZIP 항목이 너무 많습니다(최대 65535).');
    opts = opts || {};
    var dt = dosDateTime(opts.date);

    var entries = [];
    var localTotal = 0, centralTotal = 0;
    for (var i = 0; i < files.length; i++) {
      var f = files[i] || {};
      var name = safeName(f.name);
      var nameBytes = utf8(name);
      var data = toBytes(f.data);
      entries.push({ nameBytes: nameBytes, data: data, crc: crc32(data), offset: localTotal });
      localTotal += 30 + nameBytes.length + data.length;
      centralTotal += 46 + nameBytes.length;
    }
    var total = localTotal + centralTotal + 22;
    if (total > 0xFFFFFFFF) throw new Error('ZIP이 4GB를 넘습니다.');

    var out = new Uint8Array(total);
    var view = new DataView(out.buffer);
    var p = 0;

    // ---- 로컬 파일 헤더 + 데이터
    for (var j = 0; j < entries.length; j++) {
      var e = entries[j];
      view.setUint32(p, 0x04034B50, true); p += 4;          // signature
      view.setUint16(p, 20, true); p += 2;                  // version needed 2.0
      view.setUint16(p, 0x0800, true); p += 2;              // flags: UTF-8 이름
      view.setUint16(p, 0, true); p += 2;                   // method: store
      view.setUint16(p, dt.time, true); p += 2;
      view.setUint16(p, dt.date, true); p += 2;
      view.setUint32(p, e.crc, true); p += 4;
      view.setUint32(p, e.data.length, true); p += 4;       // compressed
      view.setUint32(p, e.data.length, true); p += 4;       // uncompressed
      view.setUint16(p, e.nameBytes.length, true); p += 2;
      view.setUint16(p, 0, true); p += 2;                   // extra len
      out.set(e.nameBytes, p); p += e.nameBytes.length;
      out.set(e.data, p); p += e.data.length;
    }

    // ---- 중앙 디렉터리
    var cdOffset = p;
    for (var m = 0; m < entries.length; m++) {
      var c = entries[m];
      view.setUint32(p, 0x02014B50, true); p += 4;          // signature
      view.setUint16(p, 20, true); p += 2;                  // version made by
      view.setUint16(p, 20, true); p += 2;                  // version needed
      view.setUint16(p, 0x0800, true); p += 2;
      view.setUint16(p, 0, true); p += 2;
      view.setUint16(p, dt.time, true); p += 2;
      view.setUint16(p, dt.date, true); p += 2;
      view.setUint32(p, c.crc, true); p += 4;
      view.setUint32(p, c.data.length, true); p += 4;
      view.setUint32(p, c.data.length, true); p += 4;
      view.setUint16(p, c.nameBytes.length, true); p += 2;
      view.setUint16(p, 0, true); p += 2;                   // extra
      view.setUint16(p, 0, true); p += 2;                   // comment
      view.setUint16(p, 0, true); p += 2;                   // disk start
      view.setUint16(p, 0, true); p += 2;                   // internal attrs
      view.setUint32(p, 0, true); p += 4;                   // external attrs
      view.setUint32(p, c.offset, true); p += 4;            // local header offset
      out.set(c.nameBytes, p); p += c.nameBytes.length;
    }

    // ---- EOCD
    view.setUint32(p, 0x06054B50, true); p += 4;
    view.setUint16(p, 0, true); p += 2;                     // disk
    view.setUint16(p, 0, true); p += 2;                     // cd start disk
    view.setUint16(p, entries.length, true); p += 2;
    view.setUint16(p, entries.length, true); p += 2;
    view.setUint32(p, centralTotal, true); p += 4;
    view.setUint32(p, cdOffset, true); p += 4;
    view.setUint16(p, 0, true); p += 2;                     // comment len
    if (p !== total) throw new Error('ZIP 크기 계산이 맞지 않습니다: ' + p + ' / ' + total);
    return out;
  }

  function buildZipBlob(files, opts) {
    return new Blob([buildZip(files, opts)], { type: 'application/zip' });
  }

  return {
    crc32: crc32,
    utf8: utf8,
    buildZip: buildZip,
    buildZipBlob: buildZipBlob,
    dosDateTime: dosDateTime
  };
});
