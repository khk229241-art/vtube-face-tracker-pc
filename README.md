# VTuber Face Tracker PC

**VRoid · Blender · Unity 3D VRM 실시간 트래커 (무료, MIT)**  
웹캠으로 내 표정(눈 깜빡임 · 입 · 고개 회전 · 9감정)을 읽어 **VRoid Studio · Blender · Unity**에서 만든 3D `.vrm` 아바타를 실시간으로 움직입니다.

- **3D VRM 트래킹 중심**: VRoid Studio(가장 추천) · Blender + VRM Add-on · Unity + UniVRM/EVMC4U로 만든 `.vrm`을 그대로 구동
- 저사양 PC도 가볍게: **`저사양 / 일반 / 고사양`** 3단계 프리셋 + **모든 항목 자유 커스텀** (`사용자 조정`)
- 끊김 없이 부드럽게: **자동 보간(15/30fps → 60Hz, 속도 기반 감쇠 외삽, 500ms 미감지 → 중립 복귀)**
- **9감정 자동 판별**(히스테리시스 + 최소 유지) → VMC · VRChat · 2D/3D 스테이지 자동 반영
- **내장 3D VRM 웹 스테이지** (`docs/vrm-stage.html`): `ws://127.0.0.1:39540` 실시간 수신 · **드래그 360° 회전 · 휠/핀치 줌 · 정면 리셋 · 360° 표정/고개 테스트 · VRM 0.x/1.0 로드 배지** · 크로마키 배경
- **내장 2D PNGTuber 스테이지** (크로마키) · **VRM 점검·이미지 스튜디오**(`docs/avatar-studio/`, 직접 업로드 · 12감정 패키징 · AI 원화 · 3D VRM 점검)
- 연결: **VSeeFace / Warudo / VNyan (VMC 39539)** · **웹 스테이지 WS 39540** · **VRChat OSC (9000)** · **VTube Studio (WS 8001)** · JSON UDP
- 선택 확장: **google/GNM `GLR Edge XXS`** LiteRT 어댑터

---

## 다운로드 & 실행 (딱 3단계)

1. [Releases](../../releases/latest) 에서 **`vtube-face-tracker-pc.zip`** 다운로드 → 압축 풀기
2. **`download_models.bat`** 더블클릭 (공식 MediaPipe 모델 약 3.6MB)
3. **`run_tracker.bat`** 더블클릭 → **`▶ 송출 시작`**

> 배포 ZIP 구성: **45개 파일 · 약 230 KB** (소스 전체 + `docs/avatar-studio/` 7개 파일)
> Python 3.10 이상이 먼저 설치되어 있어야 합니다 (설치 시 *Add python.exe to PATH* 체크).  
> 첫 실행에서 필요한 패키지(opencv-python, mediapipe, numpy)를 `.venv`에 자동 설치합니다.

### 첫 화면은 딱 3가지
`▶ 송출 시작` 버튼 · `저사양 / 일반 / 고사양` 3개 버튼 · `자세히 보기 ▾`  
모든 고급 설정(기능별 ON/OFF, 해상도, 표정 개수, 슬라이더, 출력 포트, 캘리브레이션, 스테이지,
아바타 제작, 문제 해결)은 **자세히 보기 ▾** 안에 접혀 있습니다.

| 등급 | 해상도 | 입력 FPS | 표정 | 미리보기 | 델타 임계값 |
|---|---|---|---|---|---|
| 저사양 | 320×240 | 15 | 핵심 12개 | OFF | 0.025 |
| 일반 (추천) | 480×360 | 30 | 24개 | ON | 0.012 |
| 고사양 | 640×480 (1280×720 선택) | 60 | 52개 + OpenXR 68개 | ON | 0.005 |

프리셋 버튼은 **추천 초기값을 한 번 넣어주는 역할만** 합니다. 적용 후에도 해상도·FPS·표정 수·기능
토글·수치를 전부 자유롭게 바꿀 수 있고, 기본값과 달라지면 배지가 **`일반 · 사용자 조정`** 처럼
표시되며 변경값은 `config.json`에 그대로 저장됩니다. `프리셋 기본값으로 복원` 버튼도 있습니다.

---

## 문서

| 파일 | 내용 |
|---|---|
| [`README_KO.txt`](README_KO.txt) | 초보자용 빠른 시작 · 연결법 · SmartScreen 안내 · 한계 |
| [`bat_guide_ko.txt`](bat_guide_ko.txt) | `.bat` 3종 상세 설명 · 오류 대처 · SmartScreen |
| [`세부 설명.txt`](세부%20설명.txt) | 모듈 · 옵션 · 프로토콜 · config 키 · CLI 상세 |
| [`docs/index.html`](docs/index.html) | 소개 · 다운로드 · **3D 제작 툴별 연결 가이드**(VRoid Studio · Blender · Unity 아코디언) · 단계별 가이드 웹앱 (GitHub Pages) |
| [`docs/avatar-studio/index.html`](docs/avatar-studio/index.html) | VRM 점검·이미지 스튜디오 (오프라인 웹앱 · 12장 PNGTuber 세트 + tracker 호환 ZIP + 3D VRM 점검) |
| [`docs/vrm-stage.html`](docs/vrm-stage.html) | 3D VRM 웹 스테이지 (Three.js + @pixiv/three-vrm · 360° 회전/정면 리셋/360° 테스트 · VRM 0.x/1.0 배지) |

---

## Windows SmartScreen / Smart App Control — 정직 안내

- 이 프로그램은 **MIT 라이선스**지만, 라이선스만으로 SmartScreen 경고가 사라지지는 않습니다.
  Windows는 유료 코드 서명 인증서(OV/EV)와 다운로드 평판을 기준으로 판단합니다.
- 이 프로그램은 **`.bat` + `.py` 소스**로 실행되며 서명되지 않은 `.exe`를 직접 실행하지 않습니다.
- 경고가 뜰 때의 정상 절차: ZIP 속성 → **차단 해제(Unblock)** → 압축 풀기 → 경고창에서
  **추가 정보 → 실행**.
- 향후 `.exe` 정식 서명이 필요하면 무료 오픈소스 코드 서명 [SignPath.org (OSS)](https://signpath.org/)를
  사용할 수 있습니다.

---

## 버츄얼 프로그램 연결

- **VSeeFace / Warudo / VNyan** — VMC Protocol `UDP 39539` (기본 켜짐). 상대 프로그램에서 OSC/VMC 수신을 켜세요.
- **VRChat** — OSC `UDP 9000` (체크해서 켜기). `/avatar/parameters/HeadYaw·HeadPitch·HeadRoll·EyeBlinkLeft·JawOpen·EmotionId·FaceTracking` 등.
- **VTube Studio (Live2D)** — WebSocket `ws://127.0.0.1:8001` (선택 패키지 `websockets` 필요).
- **내장 3D 웹 스테이지** — `docs/vrm-stage.html` 을 열면 `ws://127.0.0.1:39540` 으로 자동 연결, `.vrm` 드래그앤드롭. 드래그로 360° 회전 · 휠/핀치 줌 · `정면 리셋` · `360° 표정/고개 테스트`(트래커 미연결 상태에서 고개 상하·좌우·대각선 + 9감정 확인) · `VRM 0.x`/`VRM 1.0` 로드 배지.
- **3D 제작 툴별 연결**: **VRoid Studio**(가장 추천 · 무료 · 난이도 낮음 — 슬라이더 커스터마이징 → `VRM 0.x` & `VRM 1.0` 둘 다 내보내기 → VSeeFace/웹 스테이지) · **Blender + VRM Add-on**(무료 · 중급 — Humanoid 본 매핑 · Shape Key 표정 · SpringBone · MToon → VRM 내보내기 → VMC 39539 / 웹 스테이지) · **Unity + UniVRM / EVMC4U**(무료 개인용 · 고급 — `127.0.0.1:39539` VMC 직접 수신). 자세히는 웹앱의 **3D 제작 툴별 연결 가이드** 참고.
- Live2D `.moc3` 직접 렌더링은 SDK 라이선스 제약으로 내장하지 않습니다(VTube Studio 연동으로 안내).

---

## 아바타 스튜디오 · AI 제작 (기본 꺼짐, 버튼을 누를 때만)

- **오프라인 VRM 점검·이미지 스튜디오 v3**(`docs/avatar-studio/index.html`) — 내장 코드 도형 제작기를 걷어내고 **직접 업로드·크로마키·12감정 패키징·AI 원화·3D VRM 점검**에 집중(무료·100% 오프라인). 직접 그린 PNG·AI 원화 12장을 슬롯에 올리면 크로마키(색상 거리 + 1px 디스필)·512/1024 정규화 후 **PNGTuber 표정 세트 + `manifest.json`** 과 tracker 호환 ZIP으로 묶음(일부 슬롯만 있어도 안전 ZIP, 0장이면 안내). 업로드 이미지 호흡/말하기 바운스 미리보기(움직임 줄이기 자동 정지), AI 프롬프트 v2, **PNGTube Remix · veadotube mini 가이드**, **VRoid Studio 3분 가이드 + `../vrm-stage.html` 3D 웹 스테이지** 바로가기 포함. 웹: [아바타 제작 스튜디오 열기](https://khk229241-art.github.io/vtube-face-tracker-pc/avatar-studio/).
- 무료 제작 앱 카탈로그: **VRoid Studio**(3D `.vrm` 자동 리깅·추천) · **veadotube mini**(2D PNGTuber·추천) ·
  VSeeFace · Live2D Cubism Free · 사용자 지정 `.exe` 경로.
- 캐릭터 한 줄 설명 → **12종 일관성 표정 프롬프트**(기본 4종 + 세부 감정 8종) 자동 생성(무료·오프라인).
- 선택형 이미지 생성: 로컬 Stable Diffusion WebUI API · OpenAI 호환 API(본인 키). 실패 시 프롬프트 폴백.
- **VRM 리깅·표정 점검**: `.vrm`(GLB+JSON)의 VRM 0.x/1.0, 표정 목록, ARKit 52·핵심 12 커버리지, 세부 감정 프리셋 진단.
- **PNGTuber 팩**: 4장/12장 PNG + `manifest.json` → 내장 2D 스테이지가 바로 읽음.
- ⚠ 2D 일러스트 1장 → 프로급 Live2D `.moc3` 완전 자동 리깅은 무료·오픈소스 AI만으로 불안정합니다.
  **VRoid Studio(3D)** 또는 **PNGTuber 4/12장(2D)** 경로를 권장합니다.

---

## 도구

- `update_tracker.bat` — 안전 업데이터: `config.json`, `avatars/`, `logs/`, `models/`, `output/`, `*.vrm`, `*.png`, `*.json` 은
  절대 건드리지 않고 코드·`.bat`·문서만 백업 후 교체(실패 시 롤백, SHA-256 확인, `--dry-run`).
- **진단 로그**: `app.py --diagnose` → `logs/diagnostic-*.log` (API 키·토큰·이메일 자동 `[REDACTED]`).
- **자동 복구**: `app.py --self-heal` 또는 버튼 — 사용자가 누를 때만 실행(손상 `config.json` 복구, 폴더 생성, 포트 충돌 확인·대체 제안).
- 자체 테스트: `python tests/test_tracker.py` (60 tests) · `python app.py --self-test --mock` (3개 프리셋 60프레임 비교).

---

## 현실적 한계 (미검증 항목)

- Linux 개발 환경에서 제작·검증했습니다. **실제 Windows 웹캠 · tkinter GUI · VSeeFace/Warudo/VNyan · VRChat ·
  VTube Studio 실기기 연동은 미검증**입니다.
- MediaPipe 얼굴 추론의 실제 ms/frame은 웹캠 환경에서 측정하지 않았습니다(자체 테스트 값은 Mock 엔진 기준).
- GNM `GLR Edge XXS`는 **729개 2D 랜드마크만** 출력합니다. OpenXR 68 블렌드셰이프는 GNM 전체
  파이프라인(GMR ViT-Large + JAX Fitter + OpenXR Mapper)이 필요하며, 이 앱은 GNM을 선택형 랜드마크
  어댑터로만 제공합니다(실제 가중치 추론 미검증). GNM 전체 ViT-Large + JAX Fitter는 CPU 실시간에 부적합합니다.
- 고개 회전 방향이 반대로 보이면 `config.json`의 `head_sign_yaw/pitch/roll`을 `-1`로 바꾸세요.

---

## 라이선스

- 이 프로젝트: **MIT License** — Copyright (c) 2026 khk229241-art ([LICENSE](LICENSE))
- 제3자: google/GNM (Apache 2.0), MediaPipe (Apache 2.0) 등 — [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt)
