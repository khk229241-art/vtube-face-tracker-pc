/* 3D VRM 웹 스테이지 — VTuber Face Tracker PC (docs/vrm-stage.js)
 * - ws://127.0.0.1:39540 로 로컬 WS 브리지에 연결해 트래킹 프레임을 받는다.
 * - Three.js + @pixiv/three-vrm 을 CDN에서 동적 import (실패해도 페이지 오류 0 — 안내만 표시)
 * - .vrm 드래그앤드롭/파일 선택으로 아바타 로드 (VRM 0.x / 1.0 버전 배지)
 * - 360° 카메라 궤도 회전(드래그) + 휠/핀치 줌 + 정면 리셋
 * - 360° 표정/고개 테스트 (트래커 미연결 상태에서도 고개 상하·좌우·대각선 + 9감정 표시)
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
  var PRESET_EXPRESSIONS = ["happy", "sad", "angry", "relaxed", "surprised", "neutral"];

  /* ---------------- camera orbit defaults ---------------- */
  var VIEW_TARGET = { x: 0, y: 1.28, z: 0 };
  var DEFAULT_VIEW = { yaw: 0, pitch: 0.0154, dist: 2.6 };
  var MIN_DIST = 1.35;
  var MAX_DIST = 5.5;
  var MAX_PITCH = 1.05;
  var ORBIT_SPEED = 0.0085;
  var PITCH_SPEED = 0.006;
  var ZOOM_SPEED = 0.0012;
  var ORBIT_EASE = 14;

  /* ---------------- 360° test cycle ---------------- */
  var TEST_STEP_MS = 700;
  var TEST_STEPS = [
    { label: "고개 정면", head: { yaw: 0, pitch: 0, roll: 0 }, emotion: "neutral" },
    { label: "고개 위", head: { yaw: 0, pitch: -22, roll: 0 }, emotion: "neutral" },
    { label: "고개 아래", head: { yaw: 0, pitch: 22, roll: 0 }, emotion: "neutral" },
    { label: "고개 왼쪽", head: { yaw: -28, pitch: 0, roll: 0 }, emotion: "neutral" },
    { label: "고개 오른쪽", head: { yaw: 28, pitch: 0, roll: 0 }, emotion: "neutral" },
    { label: "대각선 위-왼쪽", head: { yaw: -22, pitch: -18, roll: -8 }, emotion: "neutral" },
    { label: "대각선 위-오른쪽", head: { yaw: 22, pitch: -18, roll: 8 }, emotion: "neutral" },
    { label: "대각선 아래-왼쪽", head: { yaw: -22, pitch: 18, roll: 8 }, emotion: "neutral" },
    { label: "대각선 아래-오른쪽", head: { yaw: 22, pitch: 18, roll: -8 }, emotion: "neutral" },
    { label: "표정 기쁨", head: { yaw: 0, pitch: 0, roll: 0 }, emotion: "happy" },
    { label: "표정 슬픔", head: { yaw: 0, pitch: 0, roll: 0 }, emotion: "sad" },
    { label: "표정 화남", head: { yaw: 0, pitch: 0, roll: 0 }, emotion: "angry" },
    { label: "표정 놀람", head: { yaw: 0, pitch: 0, roll: 0 }, emotion: "surprised" },
    { label: "표정 수줍음", head: { yaw: 0, pitch: 0, roll: 0 }, emotion: "shy" },
    { label: "표정 졸림", head: { yaw: 0, pitch: 0, roll: 0 }, emotion: "sleepy" },
    { label: "표정 왼눈 윙크", head: { yaw: 0, pitch: 0, roll: 0 }, emotion: "wink_left" },
    { label: "표정 오른눈 윙크", head: { yaw: 0, pitch: 0, roll: 0 }, emotion: "wink_right" },
    { label: "표정 무표정", head: { yaw: 0, pitch: 0, roll: 0 }, emotion: "neutral" }
  ];

  var params = new URLSearchParams(window.location.search);
  var sign = {
    yaw: params.get("yaw") ? parseFloat(params.get("yaw")) : -1,
    pitch: params.get("pitch") ? parseFloat(params.get("pitch")) : 1,
    roll: params.get("roll") ? parseFloat(params.get("roll")) : 1
  };
  if (!isFinite(sign.yaw)) sign.yaw = -1;
  if (!isFinite(sign.pitch)) sign.pitch = 1;
  if (!isFinite(sign.roll)) sign.roll = 1;

  var view = {
    yaw: DEFAULT_VIEW.yaw, pitch: DEFAULT_VIEW.pitch, dist: DEFAULT_VIEW.dist,
    targetYaw: DEFAULT_VIEW.yaw, targetPitch: DEFAULT_VIEW.pitch, targetDist: DEFAULT_VIEW.dist
  };

  var state = {
    three: null, vrm: null, renderer: null, scene: null, camera: null, clock: null,
    latestFrame: null, lastFrameAt: 0, frameCounter: 0, fpsAt: 0, connected: false,
    quality: params.get("quality") === "high" ? "high" : "standard", ready3d: false,
    avatarName: "", vrmVersion: "", vrmVersionLabel: ""
  };

  var test = { active: false, startedAt: 0, index: -1, label: "" };

  function $(id) { return document.getElementById(id); }
  function setMsg(text) { var el = $("stage-message"); if (el) el.textContent = text; }
  function setPill(id, text, cls) {
    var el = $(id);
    if (!el) return;
    el.textContent = text;
    el.className = "pill" + (cls ? " " + cls : "");
  }
  function showPill(id, text, cls) {
    var el = $(id);
    if (!el) return;
    el.hidden = false;
    setPill(id, text, cls);
  }
  function hidePill(id) {
    var el = $(id);
    if (!el) return;
    el.hidden = true;
    el.textContent = "";
    el.className = "pill";
  }
  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }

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
        if (!test.active) updateHudEmotion(msg);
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
    var key = new THREE.DirectionalLight(0xffffff, 1.6);
    key.position.set(1.2, 2.4, 2.0);
    scene.add(key);
    scene.add(new THREE.AmbientLight(0xffffff, 1.1));
    state.scene = scene;
    state.camera = camera;
    state.keyLight = key;
    state.clock = new THREE.Clock();
    applyCamera();
  }

  function applyCamera() {
    var camera = state.camera;
    if (!camera) return;
    var cp = Math.cos(view.pitch);
    camera.position.set(
      VIEW_TARGET.x + Math.sin(view.yaw) * cp * view.dist,
      VIEW_TARGET.y + Math.sin(view.pitch) * view.dist,
      VIEW_TARGET.z + Math.cos(view.yaw) * cp * view.dist
    );
    camera.lookAt(VIEW_TARGET.x, VIEW_TARGET.y, VIEW_TARGET.z);
  }

  /* 부드러운 360° 궤도 회전: 목표값(target*)으로 현재값을 프레임마다 이징 */
  function updateCamera(dt) {
    if (!state.ready3d) return;
    var step = Math.max(0, Math.min(1, dt || 0));
    var k = 1 - Math.exp(-step * ORBIT_EASE);
    view.yaw += (view.targetYaw - view.yaw) * k;
    view.pitch += (view.targetPitch - view.pitch) * k;
    view.dist += (view.targetDist - view.dist) * k;
    applyCamera();
  }

  function resetView() {
    view.targetYaw = DEFAULT_VIEW.yaw;
    view.targetPitch = DEFAULT_VIEW.pitch;
    view.targetDist = DEFAULT_VIEW.dist;
    if (!state.ready3d) {
      setMsg("3D 엔진(Three.js CDN)을 불러오지 못해 시점을 움직일 수 없어요 — 인터넷 연결을 확인한 뒤 새로고침하세요.");
      return;
    }
    setMsg("시점을 정면으로 되돌렸어요.");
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
      var vrm = gltf.userData.vrm || gltf.userData.VRM || null;
      if (!vrm) throw new Error("VRM 데이터를 찾지 못했습니다 (VRM 0.x / 1.0 확장이 없는 파일)");
      if (state.vrm) {
        state.scene.remove(state.vrm.scene);
        try { if (state.vrm.dispose) state.vrm.dispose(); } catch (e2) { /* noop */ }
      }
      state.vrm = vrm;
      state.scene.add(vrm.scene);
      if (vrm.scene.traverse) {
        vrm.scene.traverse(function (o) { if (o.isMesh) { o.castShadow = state.quality === "high"; o.frustumCulled = false; } });
      }
      // VRM 0.x 는 -Z 를 바라보도록 내보내므로 카메라 쪽(+Z)으로 회전
      if (vrm.meta && String(vrm.meta.metaVersion) === "0") vrm.scene.rotation.y = Math.PI;
      state.avatarName = name || "avatar";
      state.vrmVersion = vrm.meta && String(vrm.meta.metaVersion) === "0" ? "0" : "1";
      state.vrmVersionLabel = state.vrmVersion === "0" ? "VRM 0.x" : "VRM 1.0";
      showPill("hud-vrm", "아바타: " + state.avatarName, "ok");
      showPill("hud-vrm-ver", state.vrmVersionLabel, "ok");
      var hint = $("drop-hint");
      if (hint) hint.style.display = "none";
      setMsg("아바타 '" + state.avatarName + "' (" + state.vrmVersionLabel + ") 로드 완료 — 트래커 프레임을 기다리는 중입니다. '360° 표정/고개 테스트'로 바로 확인해 보세요.");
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
        showPill("hud-vrm", "로드 실패", "err");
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
      // three-vrm v3: expressionMap 이 이름→표현식 객체 맵. 없는 이름은 setValue 가 무시한다.
      em.setValue(name, Math.max(0, Math.min(1, weight)));
    } catch (e) { /* 알 수 없는 표현식은 무시 */ }
  }

  function resetEmotions() {
    for (var i = 0; i < PRESET_EXPRESSIONS.length; i++) setExpression(PRESET_EXPRESSIONS[i], 0);
    setExpression("blinkLeft", 0);
    setExpression("blinkRight", 0);
  }

  function applyFrameToAvatar(frame, forceFresh) {
    var vrm = state.vrm;
    if (!vrm) return;
    var fresh = forceFresh === true ? true : !!(frame && frame.found && (performance.now() - state.lastFrameAt < 1500));
    var bs = (frame && frame.blendshapes) || {};
    for (var key in bs) {
      if (Object.prototype.hasOwnProperty.call(bs, key)) {
        var w = fresh ? Number(bs[key]) || 0 : 0;
        // ARKit 이름 그대로 + 소문자 시작 이름(three-vrm custom expression) 모두 시도
        setExpression(key, w);
      }
    }
    // 감정 → VRM preset expression (매 프레임 초기화 후 현재 감정만 적용)
    resetEmotions();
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
    if (head && frame && frame.head) {
      var THREE = state.three;
      var yaw = fresh ? (Number(frame.head.yaw) || 0) * sign.yaw : 0;
      var pitch = fresh ? (Number(frame.head.pitch) || 0) * sign.pitch : 0;
      var roll = fresh ? (Number(frame.head.roll) || 0) * sign.roll : 0;
      head.rotation.set(THREE.MathUtils.degToRad(pitch), THREE.MathUtils.degToRad(yaw), THREE.MathUtils.degToRad(roll), "YXZ");
    }
  }

  /* ---------------- 360° 표정/고개 테스트 ---------------- */
  function currentTestStep(now) {
    var n = TEST_STEPS.length;
    var idx = Math.floor(Math.max(0, now - test.startedAt) / TEST_STEP_MS) % n;
    return { idx: idx, step: TEST_STEPS[idx] };
  }

  function testFrameFor(step) {
    return {
      type: "frame", found: true, t: 0,
      head: step.head, emotion: step.emotion, emotion_score: 1.0, blendshapes: {}
    };
  }

  function updateTestHud(cur) {
    test.index = cur.idx;
    test.label = cur.step.label;
    showPill("hud-test", "테스트: " + cur.step.label + " (" + (cur.idx + 1) + "/" + TEST_STEPS.length + ")", "ok");
  }

  function startTest() {
    test.active = true;
    test.startedAt = performance.now();
    test.index = -1;
    test.label = "";
    var btn = $("btn-test-360");
    if (btn) btn.setAttribute("aria-pressed", "true");
    showPill("hud-test", "테스트 준비…", "ok");
    setMsg("360° 표정/고개 테스트 실행 중 — 고개 상하·좌우·대각선과 9감정 표정을 차례로 보여줘요. 버튼을 다시 누르면 멈춰요.");
  }

  function stopTest() {
    test.active = false;
    test.index = -1;
    test.label = "";
    var btn = $("btn-test-360");
    if (btn) btn.setAttribute("aria-pressed", "false");
    hidePill("hud-test");
    if (state.vrm) {
      applyFrameToAvatar({ found: false, head: { yaw: 0, pitch: 0, roll: 0 }, blendshapes: {}, emotion: "neutral" }, false);
    }
    setPill("hud-emotion", "감정: —");
    setMsg("테스트를 멈췄어요. 트래커에 연결되면 실시간 입력으로 다시 움직입니다.");
  }

  function toggleTest() {
    if (!state.ready3d) {
      setMsg("3D 엔진(Three.js CDN)을 불러오지 못해 테스트를 실행할 수 없어요 — 인터넷 연결을 확인한 뒤 새로고침하세요.");
      return;
    }
    if (!state.vrm) {
      setMsg("먼저 .vrm 파일을 끌어다 놓거나 '아바타 파일'을 선택한 뒤 360° 테스트를 눌러 주세요.");
      return;
    }
    if (test.active) stopTest(); else startTest();
  }

  /* ---------------- render loop ---------------- */
  function renderLoop() {
    if (!state.ready3d) return;
    window.requestAnimationFrame(renderLoop);
    var dt = state.clock.getDelta();
    var now = performance.now();
    if (test.active) {
      if (state.vrm) {
        var cur = currentTestStep(now);
        updateTestHud(cur);
        var tf = testFrameFor(cur.step);
        updateHudEmotion(tf);
        applyFrameToAvatar(tf, true);
      }
    } else if (state.latestFrame) {
      applyFrameToAvatar(state.latestFrame, false);
    }
    updateCamera(dt);
    if (state.vrm && state.vrm.update) {
      try { state.vrm.update(dt); } catch (e) { /* noop */ }
    }
    state.renderer.render(state.scene, state.camera);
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
      setMsg("3D 준비 완료 — .vrm 파일을 끌어다 놓거나 '아바타 파일'을 선택하세요. 드래그로 360° 회전, 휠·핀치로 확대·축소할 수 있어요.");
    }).catch(function (err) {
      state.ready3d = false;
      setPill("hud-vrm", "3D 엔진 오프라인", "warn");
      setMsg("3D 엔진(Three.js / three-vrm CDN)을 불러오지 못했어요. 인터넷 연결을 확인한 뒤 새로고침하세요. (연결 상태·감정 표시는 계속 동작합니다)");
      // eslint-disable-next-line no-console
      if (window.console && console.warn) console.warn("vrm-stage: 3D init failed", err && err.message);
    });
  }

  /* ---------------- interaction: orbit / zoom / buttons ---------------- */
  function initViewControls() {
    var canvas = $("stage-canvas");
    var resetBtn = $("btn-reset-view");
    var testBtn = $("btn-test-360");
    if (resetBtn) resetBtn.addEventListener("click", resetView);
    if (testBtn) testBtn.addEventListener("click", toggleTest);
    if (!canvas) return;

    var active = {};
    var dragId = null;
    var lastX = 0, lastY = 0, pinchDist = 0;

    function ids() { return Object.keys(active); }
    function dist2(a, b) { var dx = a.x - b.x, dy = a.y - b.y; return Math.sqrt(dx * dx + dy * dy); }

    canvas.addEventListener("pointerdown", function (e) {
      if (e.pointerType === "mouse" && e.button !== 0) return;
      active[e.pointerId] = { x: e.clientX, y: e.clientY };
      try { canvas.setPointerCapture(e.pointerId); } catch (err) { /* noop */ }
      var list = ids();
      if (list.length === 1) {
        dragId = e.pointerId;
        lastX = e.clientX; lastY = e.clientY;
        canvas.classList.add("grabbing");
      } else if (list.length === 2) {
        dragId = null;
        pinchDist = dist2(active[list[0]], active[list[1]]);
      }
      if (e.cancelable) e.preventDefault();
    });

    canvas.addEventListener("pointermove", function (e) {
      if (!active[e.pointerId]) return;
      active[e.pointerId].x = e.clientX;
      active[e.pointerId].y = e.clientY;
      var list = ids();
      if (list.length >= 2) {
        // 두 손가락 핀치 줌
        var d = dist2(active[list[0]], active[list[1]]);
        if (pinchDist > 0 && d > 0) view.targetDist = clamp(view.targetDist * (pinchDist / d), MIN_DIST, MAX_DIST);
        pinchDist = d;
        return;
      }
      if (dragId !== e.pointerId) return;
      var dx = e.clientX - lastX;
      var dy = e.clientY - lastY;
      lastX = e.clientX; lastY = e.clientY;
      view.targetYaw -= dx * ORBIT_SPEED;
      view.targetPitch = clamp(view.targetPitch + dy * PITCH_SPEED, -MAX_PITCH, MAX_PITCH);
    });

    function endPointer(e) {
      if (!active[e.pointerId]) return;
      delete active[e.pointerId];
      try { canvas.releasePointerCapture(e.pointerId); } catch (err) { /* noop */ }
      var list = ids();
      if (list.length < 2) pinchDist = 0;
      if (dragId === e.pointerId) dragId = null;
      if (list.length === 0) canvas.classList.remove("grabbing");
    }
    canvas.addEventListener("pointerup", endPointer);
    canvas.addEventListener("pointercancel", endPointer);

    canvas.addEventListener("wheel", function (e) {
      e.preventDefault();
      view.targetDist = clamp(view.targetDist * Math.exp(e.deltaY * ZOOM_SPEED), MIN_DIST, MAX_DIST);
    }, { passive: false });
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

  /* 테스트·디버깅용 읽기 전용 상태 창구 (16줄) */
  window.VRMStage = {
    is3DReady: function () { return !!state.ready3d; },
    getView: function () {
      return {
        yaw: view.yaw, pitch: view.pitch, dist: view.dist,
        targetYaw: view.targetYaw, targetPitch: view.targetPitch, targetDist: view.targetDist,
        defaultView: { yaw: DEFAULT_VIEW.yaw, pitch: DEFAULT_VIEW.pitch, dist: DEFAULT_VIEW.dist }
      };
    },
    getAvatar: function () {
      return {
        loaded: !!state.vrm, name: state.avatarName,
        vrmVersion: state.vrmVersion, versionLabel: state.vrmVersionLabel,
        rotated: !!(state.vrm && state.vrm.scene && Math.abs(state.vrm.scene.rotation.y - Math.PI) < 0.001)
      };
    },
    isTestRunning: function () { return !!test.active; },
    getTestInfo: function () {
      return { active: !!test.active, index: test.index, label: test.label, total: TEST_STEPS.length, stepMs: TEST_STEP_MS };
    },
    getHeadRotationDeg: function () {
      try {
        var head = state.vrm && state.vrm.humanoid ? state.vrm.humanoid.getNormalizedBoneNode("head") : null;
        if (!head) return null;
        var r = head.rotation;
        return { x: r.x * 180 / Math.PI, y: r.y * 180 / Math.PI, z: r.z * 180 / Math.PI };
      } catch (e) { return null; }
    },
    getExpressionWeight: function (name) {
      try {
        if (!state.vrm || !state.vrm.expressionManager) return null;
        var v = state.vrm.expressionManager.getValue(name);
        return typeof v === "number" ? v : null;
      } catch (e) { return null; }
    },
    resetView: resetView,
    toggleTest: toggleTest
  };

  document.addEventListener("DOMContentLoaded", function () {
    initUI();
    initViewControls();
    connectWS();
    init3D();
  });
})();
