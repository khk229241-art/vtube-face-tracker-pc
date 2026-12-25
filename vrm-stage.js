/* 3D VRM 웹 스테이지 — VTuber Face Tracker PC (docs/vrm-stage.js)
 * - ws://127.0.0.1:39540 로 로컬 WS 브리지에 연결해 트래킹 프레임을 받는다.
 * - Three.js + @pixiv/three-vrm 을 CDN에서 동적 import (실패해도 페이지 오류 0 — 안내만 표시)
 * - .vrm 드래그앤드롭/파일 선택으로 아바타 로드
 * 작성: ES module import 를 dynamic import() 로만 사용해 node --check(CommonJS 파싱)도 통과.
 */
(function () {
  "use strict";

  var WS_URL = "ws://127.0.0.1:39540";
  var EMOTION_LABEL = {
    neutral: "무표정", happy: "기쁨", sad: "슬픔", angry: "화남", surprised: "놀람",
    shy: "수줍음", sleepy: "졸림", wink_left: "왼눈 윙크", wink_right: "오른눈 윙크"
  };
  var EMOTION_TO_PRESET = {
    happy: "happy", sad: "sad", angry: "angry", surprised: "surprised",
    shy: "relaxed", sleepy: "relaxed", neutral: "neutral"
  };
  var params = new URLSearchParams(window.location.search);
  var sign = {
    yaw: params.get("yaw") ? parseFloat(params.get("yaw")) : -1,
    pitch: params.get("pitch") ? parseFloat(params.get("pitch")) : 1,
    roll: params.get("roll") ? parseFloat(params.get("roll")) : 1
  };
  if (!isFinite(sign.yaw)) sign.yaw = -1;
  if (!isFinite(sign.pitch)) sign.pitch = 1;
  if (!isFinite(sign.roll)) sign.roll = 1;

  var state = {
    three: null, vrm: null, renderer: null, scene: null, camera: null, clock: null,
    latestFrame: null, lastFrameAt: 0, frameCounter: 0, fpsAt: 0, connected: false,
    quality: params.get("quality") === "high" ? "high" : "standard", ready3d: false,
    avatarName: ""
  };

  function $(id) { return document.getElementById(id); }
  function setMsg(text) { var el = $("stage-message"); if (el) el.textContent = text; }
  function setPill(id, text, cls) {
    var el = $(id);
    if (!el) return;
    el.textContent = text;
    el.className = "pill" + (cls ? " " + cls : "");
  }

  /* ---------------- WebSocket (always on, independent of 3D) ---------------- */
  function connectWS() {
    if (!("WebSocket" in window)) { setPill("hud-ws", "WS 미지원 브라우저", "err"); return; }
    var ws;
    try {
      ws = new WebSocket(WS_URL);
    } catch (e) {
      setPill("hud-ws", "연결 실패", "err");
      return;
    }
    setPill("hud-ws", "연결 중…");
    ws.onopen = function () {
      state.connected = true;
      setPill("hud-ws", "트래커 연결됨", "ok");
      setMsg("트래커에 연결됐어요. .vrm 파일을 끌어다 놓으면 아바타가 움직입니다.");
    };
    ws.onmessage = function (ev) {
      var msg;
      try { msg = JSON.parse(ev.data); } catch (e) { return; }
      if (!msg || typeof msg !== "object") return;
      if (msg.type === "hello") {
        if (msg.quality === "high" || msg.quality === "standard") applyQuality(msg.quality, false);
        return;
      }
      if (msg.type === "frame") {
        state.latestFrame = msg;
        state.lastFrameAt = performance.now();
        state.frameCounter += 1;
        updateHudEmotion(msg);
      }
    };
    ws.onclose = function () {
      state.connected = false;
      setPill("hud-ws", "트래커 연결 끊김 — 3초 후 재시도", "warn");
      window.setTimeout(connectWS, 3000);
    };
    ws.onerror = function () {
      // onclose 가 뒤따라 호출된다
      setPill("hud-ws", "트래커 미연결 (PC 앱에서 송출 시작을 누르세요)", "warn");
    };
  }

  function updateHudEmotion(frame) {
    var label = EMOTION_LABEL[frame.emotion] || frame.emotion || "—";
    var score = typeof frame.emotion_score === "number" ? " " + Math.round(frame.emotion_score * 100) + "%" : "";
    setPill("hud-emotion", "감정: " + label + score, frame.emotion && frame.emotion !== "neutral" ? "ok" : "");
  }

  /* ---------------- rendering ---------------- */
  function applyQuality(quality, rebuildRenderer) {
    state.quality = quality === "high" ? "high" : "standard";
    var sel = $("quality-select");
    if (sel) sel.value = state.quality;
    if (!state.ready3d) return;
    var THREE = state.three;
    if (rebuildRenderer && state.renderer) {
      try { state.renderer.dispose(); } catch (e) { /* noop */ }
      buildRenderer(THREE, true);
    }
    if (state.renderer) {
      state.renderer.setPixelRatio(state.quality === "high" ? Math.min(2, window.devicePixelRatio || 1) * 1.5 : Math.min(1, window.devicePixelRatio || 1));
      if (state.renderer.shadowMap) {
        state.renderer.shadowMap.enabled = state.quality === "high";
      }
    }
    if (state.keyLight) {
      state.keyLight.castShadow = state.quality === "high";
    }
  }

  function buildRenderer(THREE, antialias) {
    var canvas = $("stage-canvas");
    var wrap = $("stage-wrap");
    var renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: !!antialias, alpha: true, preserveDrawingBuffer: false });
    renderer.setSize(wrap.clientWidth || 640, wrap.clientHeight || 420, false);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.setClearColor(0x000000, 0);
    if (renderer.shadowMap) renderer.shadowMap.enabled = state.quality === "high";
    state.renderer = renderer;
    // 반투명 배경일 때만 alpha; 체크 배경은 CSS, chroma 는 CSS 배경색을 그대로 비춘다
  }

  function setupScene(THREE) {
    var scene = new THREE.Scene();
    var camera = new THREE.PerspectiveCamera(28, 1, 0.1, 50);
    camera.position.set(0, 1.32, 2.6);
    camera.lookAt(0, 1.28, 0);
    var key = new THREE.DirectionalLight(0xffffff, 1.6);
    key.position.set(1.2, 2.4, 2.0);
    scene.add(key);
    scene.add(new THREE.AmbientLight(0xffffff, 1.1));
    state.scene = scene;
    state.camera = camera;
    state.keyLight = key;
    state.clock = new THREE.Clock();
  }

  function resize() {
    if (!state.ready3d) return;
    var wrap = $("stage-wrap");
    var w = wrap.clientWidth || 640;
    var h = wrap.clientHeight || 420;
    state.renderer.setSize(w, h, false);
    state.camera.aspect = w / h;
    state.camera.updateProjectionMatrix();
  }

  function loadVRMFromArrayBuffer(buffer, name) {
    return state.vrmLoader.parseAsync(buffer, "").then(function (gltf) {
      var VRMPlugin = state.vrmPlugin;
      var vrm = gltf.userData.vrm || gltf.userData.VRM || null;
      if (!vrm && VRMPlugin && VRMPlugin.VRMLoaderPlugin) {
        // older plugin stores under vrm in userData; nothing else to do
      }
      if (!vrm) throw new Error("VRM 데이터를 찾지 못했습니다");
      if (state.vrm) {
        state.scene.remove(state.vrm.scene);
        try { if (state.vrm.dispose) state.vrm.dispose(); } catch (e2) { /* noop */ }
      }
      state.vrm = vrm;
      state.scene.add(vrm.scene);
      if (vrm.scene.traverse) {
        vrm.scene.traverse(function (o) { if (o.isMesh) { o.castShadow = state.quality === "high"; o.frustumCulled = false; } });
      }
      // 공통: VRM 1.0 은 +Z 를 바라보도록 내보내므로 카메라 쪽(+Z)으로 회전
      if (vrm.meta && vrm.meta.metaVersion === "0") vrm.scene.rotation.y = Math.PI;
      state.avatarName = name || "avatar";
      setPill("hud-vrm", "아바타: " + state.avatarName, "ok");
      var hint = $("drop-hint");
      if (hint) hint.style.display = "none";
      setMsg("아바타 '" + state.avatarName + "' 로드 완료 — 트래커 프레임을 기다리는 중입니다.");
      return true;
    });
  }

  function handleFile(file) {
    if (!file) return;
    if (!state.ready3d) { setMsg("3D 엔진(Three.js CDN)을 불러오지 못해 아바타를 표시할 수 없어요 — 인터넷 연결을 확인하세요."); return; }
    var reader = new FileReader();
    reader.onload = function () {
      setMsg("아바타 불러오는 중…");
      loadVRMFromArrayBuffer(reader.result, file.name).catch(function (err) {
        setMsg("VRM 로드 실패: " + (err && err.message ? err.message : "알 수 없는 오류"));
        setPill("hud-vrm", "로드 실패", "err");
      });
    };
    reader.onerror = function () { setMsg("파일을 읽지 못했어요."); };
    reader.readAsArrayBuffer(file);
  }

  function setExpression(name, weight) {
    var vrm = state.vrm;
    if (!vrm || !vrm.expressionManager) return;
    var em = vrm.expressionManager;
    try {
      var known = em.expressions || (em._expressions);
      if (known && typeof known.has === "function" && !known.has(name)) return;
      if (known && !(name in known) && !(known instanceof Map)) return;
      em.setValue(name, Math.max(0, Math.min(1, weight)));
    } catch (e) { /* 알 수 없는 표현식은 무시 */ }
  }

  function applyFrameToAvatar(frame) {
    var vrm = state.vrm;
    if (!vrm) return;
    var fresh = frame.found && (performance.now() - state.lastFrameAt < 1500);
    var bs = frame.blendshapes || {};
    for (var key in bs) {
      if (Object.prototype.hasOwnProperty.call(bs, key)) {
        var w = fresh ? Number(bs[key]) || 0 : 0;
        // ARKit 이름 그대로 + 소문자 시작 이름(three-vrm custom expression) 모두 시도
        setExpression(key, w);
      }
    }
    // 감정 → VRM preset expression
    var presetKeys = ["happy", "sad", "angry", "relaxed", "surprised", "neutral"];
    presetKeys.forEach(function (k) { setExpression(k, 0); });
    if (fresh && frame.emotion) {
      var p = EMOTION_TO_PRESET[frame.emotion];
      if (p) setExpression(p, 0.8);
      if (frame.emotion === "wink_left") setExpression("blinkLeft", 1);
      if (frame.emotion === "wink_right") setExpression("blinkRight", 1);
    }
    // 머리 회전
    var head = null;
    try {
      head = vrm.humanoid ? vrm.humanoid.getNormalizedBoneNode("head") : null;
    } catch (e) { head = null; }
    if (head && frame.head) {
      var THREE = state.three;
      var yaw = fresh ? (Number(frame.head.yaw) || 0) * sign.yaw : 0;
      var pitch = fresh ? (Number(frame.head.pitch) || 0) * sign.pitch : 0;
      var roll = fresh ? (Number(frame.head.roll) || 0) * sign.roll : 0;
      head.rotation.set(THREE.MathUtils.degToRad(pitch), THREE.MathUtils.degToRad(yaw), THREE.MathUtils.degToRad(roll), "YXZ");
    }
  }

  function renderLoop() {
    if (!state.ready3d) return;
    window.requestAnimationFrame(renderLoop);
    var dt = state.clock.getDelta();
    if (state.latestFrame) applyFrameToAvatar(state.latestFrame);
    if (state.vrm && state.vrm.update) {
      try { state.vrm.update(dt); } catch (e) { /* noop */ }
    }
    state.renderer.render(state.scene, state.camera);
    var now = performance.now();
    if (now - state.fpsAt >= 1000) {
      var fps = Math.round(state.frameCounter * 1000 / (now - state.fpsAt));
      setPill("hud-fps", fps + " fps");
      state.frameCounter = 0;
      state.fpsAt = now;
    }
  }

  function init3D() {
    return Promise.all([
      import("three"),
      import("three/addons/loaders/GLTFLoader.js"),
      import("@pixiv/three-vrm")
    ]).then(function (mods) {
      var THREE = mods[0];
      var GLTFLoader = mods[1].GLTFLoader;
      var vrmMod = mods[2];
      state.three = THREE;
      state.vrmPlugin = vrmMod;
      setupScene(THREE);
      buildRenderer(THREE, true);
      state.vrmLoader = new GLTFLoader();
      state.vrmLoader.register(function (parser) { return new vrmMod.VRMLoaderPlugin(parser); });
      state.ready3d = true;
      applyQuality(state.quality, false);
      resize();
      window.addEventListener("resize", resize);
      state.fpsAt = performance.now();
      renderLoop();
      setMsg("3D 준비 완료 — .vrm 파일을 끌어다 놓거나 '아바타 파일'을 선택하세요.");
    }).catch(function (err) {
      state.ready3d = false;
      setPill("hud-vrm", "3D 엔진 오프라인", "warn");
      setMsg("3D 엔진(Three.js / three-vrm CDN)을 불러오지 못했어요. 인터넷 연결을 확인한 뒤 새로고침하세요. (연결 상태·감정 표시는 계속 동작합니다)");
      // eslint-disable-next-line no-console
      if (window.console && console.warn) console.warn("vrm-stage: 3D init failed", err && err.message);
    });
  }

  function initUI() {
    var wrap = $("stage-wrap");
    var bgSel = $("bg-select");
    var qSel = $("quality-select");
    var fileInput = $("file-input");
    if (bgSel) bgSel.addEventListener("change", function () {
      wrap.className = "stage-wrap stage-bg-" + bgSel.value;
    });
    if (qSel) qSel.addEventListener("change", function () { applyQuality(qSel.value, false); });
    if (fileInput) fileInput.addEventListener("change", function () {
      if (fileInput.files && fileInput.files[0]) handleFile(fileInput.files[0]);
    });
    ["dragenter", "dragover"].forEach(function (evt) {
      wrap.addEventListener(evt, function (e) { e.preventDefault(); e.stopPropagation(); });
    });
    wrap.addEventListener("drop", function (e) {
      e.preventDefault(); e.stopPropagation();
      var files = e.dataTransfer && e.dataTransfer.files;
      if (files && files.length) handleFile(files[0]);
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initUI();
    connectWS();
    init3D();
  });
})();
