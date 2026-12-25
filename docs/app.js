/* VTuber Face Tracker PC — docs web app logic (no external deps) */
(function () {
  "use strict";

  var PRESETS = {
    low: {
      label: "저사양",
      oneLine: "320×240 · 15fps · 기본 표정 12개 — 오래된 노트북도 가볍게",
      res: "320×240", fps: 15, out: "60Hz", tier: 1, tierLabel: "12개", preview: "꺼짐", delta: "0.025"
    },
    standard: {
      label: "일반",
      oneLine: "480×360 · 30fps · 표정 24개 — 대부분의 PC에 딱 맞아요 (추천)",
      res: "480×360", fps: 30, out: "60Hz", tier: 1, tierLabel: "24개", preview: "켜짐", delta: "0.012"
    },
    high: {
      label: "고사양",
      oneLine: "640×480 · 60fps · 표정 52개 + OpenXR 68개 — 고성능 PC용",
      res: "640×480", fps: 60, out: "60Hz", tier: 2, tierLabel: "52개 + OpenXR 68", preview: "켜짐", delta: "0.005"
    }
  };
  var TIER_LABELS = ["12개", "24개", "52개", "52개 + OpenXR 68"];
  var TIER_NAMES = [12, 24, 52, 68];
  var state = { preset: "standard" };

  function $(id) { return document.getElementById(id); }

  /* ---------- accordions ---------- */
  function setAccordion(btn, open) {
    var panel = $(btn.getAttribute("aria-controls"));
    btn.setAttribute("aria-expanded", open ? "true" : "false");
    if (!panel) return;
    if (open) {
      panel.hidden = false;
      // next frame so the transition runs from 0fr
      window.requestAnimationFrame(function () { panel.classList.add("open"); });
    } else {
      panel.classList.remove("open");
      panel.hidden = true;
    }
  }
  function initAccordions() {
    var buttons = Array.prototype.slice.call(document.querySelectorAll(".acc-btn"));
    buttons.forEach(function (btn) {
      btn.addEventListener("click", function () {
        var open = btn.getAttribute("aria-expanded") !== "true";
        setAccordion(btn, open);
      });
    });
    var all = $("expand-all"), none = $("collapse-all");
    if (all) all.addEventListener("click", function () { buttons.forEach(function (b) { setAccordion(b, true); }); });
    if (none) none.addEventListener("click", function () { buttons.forEach(function (b) { setAccordion(b, false); }); });
  }

  /* ---------- preset explorer + custom preview ---------- */
  function presetDefaults(key) {
    var p = PRESETS[key];
    return { tier: p.tier, fps: p.fps, micro: true, emotion: true, interp: true, preview: p.preview === "켜짐" };
  }
  function applyPreset(key) {
    state.preset = key;
    var p = PRESETS[key];
    var d = presetDefaults(key);
    Array.prototype.slice.call(document.querySelectorAll(".seg-btn")).forEach(function (b) {
      b.setAttribute("aria-selected", b.getAttribute("data-preset") === key ? "true" : "false");
    });
    $("spec-res").textContent = p.res;
    $("spec-fps").textContent = String(p.fps);
    $("spec-out").textContent = p.out;
    $("spec-tier").textContent = p.tierLabel;
    $("spec-preview").textContent = p.preview;
    $("spec-delta").textContent = p.delta;
    $("preset-oneline").textContent = p.oneLine;
    if ($("c-tier")) $("c-tier").value = String(d.tier);
    if ($("c-tier-out")) $("c-tier-out").textContent = TIER_LABELS[d.tier];
    if ($("c-fps")) $("c-fps").value = String(d.fps);
    if ($("c-fps-out")) $("c-fps-out").textContent = String(d.fps);
    if ($("c-micro")) $("c-micro").checked = true;
    if ($("c-emotion")) $("c-emotion").checked = true;
    if ($("c-interp")) $("c-interp").checked = true;
    if ($("c-preview")) $("c-preview").checked = d.preview;
    refreshBadge();
  }
  function readCustom() {
    return {
      tier: parseInt($("c-tier").value, 10),
      fps: parseInt($("c-fps").value, 10),
      micro: $("c-micro").checked,
      emotion: $("c-emotion").checked,
      interp: $("c-interp").checked,
      preview: $("c-preview").checked
    };
  }
  function refreshBadge() {
    var p = PRESETS[state.preset];
    var d = presetDefaults(state.preset);
    var c = readCustom();
    var custom = c.tier !== d.tier || c.fps !== d.fps || !c.micro || !c.emotion || !c.interp || c.preview !== d.preview;
    var badge = $("preset-badge");
    if (!badge) return;
    badge.textContent = custom ? p.label + " · 사용자 조정" : p.label;
    badge.className = custom ? "badge custom" : "badge";
    $("spec-tier").textContent = TIER_LABELS[c.tier];
    $("spec-fps").textContent = String(c.fps);
    $("spec-preview").textContent = c.preview ? "켜짐" : "꺼짐";
    // 추천 초기값과 비교한 한 줄 설명 (커스텀 상태에서도 프리셋 원문은 유지)
    $("preset-oneline").textContent = custom
      ? p.oneLine + " — 지금은 세부 설정을 바꾼 상태예요 (저장 시 그대로 유지)"
      : p.oneLine;
  }
  function initPresets() {
    Array.prototype.slice.call(document.querySelectorAll(".seg-btn")).forEach(function (btn) {
      btn.addEventListener("click", function () { applyPreset(btn.getAttribute("data-preset")); });
    });
    ["c-micro", "c-emotion", "c-interp", "c-preview"].forEach(function (id) {
      var el = $(id);
      if (el) el.addEventListener("change", refreshBadge);
    });
    var tier = $("c-tier");
    if (tier) tier.addEventListener("input", function () {
      $("c-tier-out").textContent = TIER_LABELS[parseInt(tier.value, 10)];
      refreshBadge();
    });
    var fps = $("c-fps");
    if (fps) fps.addEventListener("input", function () {
      $("c-fps-out").textContent = String(fps.value);
      refreshBadge();
    });
    applyPreset("standard");
  }

  /* ---------- SHA-256 copy ---------- */
  function initSha() {
    var codeEl = $("sha-code");
    var copyBtn = $("copy-sha");
    var status = $("copy-status");
    if (!codeEl) return;
    fetch("latest-sha256.txt", { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("no sha file"); return r.text(); })
      .then(function (t) {
        var sha = t.trim().split(/\s+/)[0];
        if (/^[0-9a-fA-F]{64}$/.test(sha)) codeEl.textContent = sha;
        else throw new Error("bad sha");
      })
      .catch(function () {
        codeEl.textContent = "Release 페이지에서 확인하세요 (로컬 미리보기)";
      });
    function showStatus(msg) { if (status) { status.textContent = msg; } }
    function fallbackCopy(text) {
      var ta = document.createElement("textarea");
      ta.value = text; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.top = "-1000px";
      document.body.appendChild(ta); ta.select();
      var ok = false;
      try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
      document.body.removeChild(ta);
      return ok;
    }
    if (copyBtn) copyBtn.addEventListener("click", function () {
      var text = codeEl.textContent.trim();
      if (!/^[0-9a-fA-F]{64}$/.test(text)) { showStatus("복사할 SHA-256이 아직 없어요 — Release 페이지를 확인해 주세요."); return; }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () { showStatus("SHA-256을 복사했어요."); }, function () {
          showStatus(fallbackCopy(text) ? "SHA-256을 복사했어요." : "복사하지 못했어요. 길게 눌러 직접 복사해 주세요.");
        });
      } else {
        showStatus(fallbackCopy(text) ? "SHA-256을 복사했어요." : "복사하지 못했어요. 길게 눌러 직접 복사해 주세요.");
      }
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initAccordions();
    initPresets();
    initSha();
  });
})();
