================================================================================
 VTuber Face Tracker PC  v1.0.0  —  VRoid · Blender · Unity 3D VRM 실시간 트래커
 초보자용 빠른 시작 설명서 (README_KO.txt)
================================================================================

VRoid Studio · Blender · Unity 에서 만든 3D VRM(.vrm) 아바타를,
웹캠으로 읽은 내 표정(눈 깜빡임·입 모양·고개 회전·9가지 감정)으로 실시간으로 움직여 주는
무료 Windows PC 프로그램입니다.
· 라이선스: MIT (무료, 소스 공개)
· 기본 엔진: Google MediaPipe Face Landmarker (CPU, 경량)
· 선택 확장: google/GNM GLR Edge XXS (LiteRT 랜드마크 어댑터, 기본 꺼짐)

--------------------------------------------------------------------------------
1. 실행 순서 (딱 3단계)
--------------------------------------------------------------------------------
[1단계] 압축 풀기
  - ZIP 파일을 마우스 오른쪽 클릭 → "압축 풀기"로 폴더를 만드세요.
    (ZIP 안에서 바로 실행하지 말고, 반드시 압축을 풀어서 실행하세요.)
    ※ 배포 ZIP: 45개 파일 · 약 230 KB (소스 전체 + docs\avatar-studio\ 7개 파일)

[2단계] download_models.bat 더블클릭  (약 4MB 다운로드)
  - 공식 Google 모델(face_landmarker.task)을 models\ 폴더에 받습니다.

[3단계] run_tracker.bat 더블클릭
  - 첫 실행에는 필요한 패키지(opencv-python, mediapipe, numpy)를 자동 설치하므로
    인터넷이 필요하고 1~3분 정도 걸립니다. 두 번째부터는 바로 열립니다.
  - 창이 열리면 "▶ 송출 시작" 버튼을누르면 끝!

  ※ Python 3.10 이상이 먼저 설치되어 있어야 합니다.
    https://www.python.org/downloads/windows/  (설치 시 "Add python.exe to PATH" 체크)

--------------------------------------------------------------------------------
2. 첫 화면 사용법 (딱 3가지만 보여요)
--------------------------------------------------------------------------------
  1) "▶ 송출 시작"  : 시작/중지 버튼 (하나뿐인 주 버튼)
  2) 저사양 / 일반 / 고사양 : 컴퓨터 사양에 맞게 고르는 3개 버튼
       · 저사양 : 320×240 · 15fps · 기본 표정 12개 · 미리보기 꺼짐  (오래된 노트북도 OK)
       · 일반   : 480×360 · 30fps · 표정 24개 (추천, 대부분의 PC)
       · 고사양 : 640×480 · 60fps · 표정 52개 + OpenXR 68개 (고성능 PC)
  3) "자세히 보기 ▾" : 고급 설정(기능별 ON/OFF, 해상도, 슬라이더, 출력 포트,
                        캘리브레이션, 스테이지, 아바타 제작, 문제 해결)이 전부 여기 접혀 있어요.

  ★ 저사양 / 일반 / 고사양 버튼은 "추천 초기값을 한 번 넣어주는" 역할만 합니다.
    버튼을 누른 뒤에도 해상도·FPS·표정 개수·기능 ON/OFF·수치를 전부 자유롭게 바꿀 수 있어요.
    기본값과 하나라도 달라지면 상단 배지가 "일반 · 사용자 조정"처럼 바뀌고,
    바꾼 값은 config.json에 그대로 저장됩니다. "프리셋 기본값으로 복원" 버튼도 있어요.

--------------------------------------------------------------------------------
3. 어떤 버츄얼 프로그램과 연결되나요?  (자세히 보기 ▾ → 출력 대상)
--------------------------------------------------------------------------------
  ■ VSeeFace / Warudo / VNyan  —  VMC Protocol (UDP 39539, 기본 켜짐)
      1) VSeeFace 실행 → Settings(설정)에서 "Receive via OSC/VMC protocol" 켜기
      2) 이 앱에서 "송출 시작"
      3) VSeeFace에서 아바타가 이 트래커의 표정·고개 회전(VMC Head 뼈)을 따라갑니다.
      · 표정 이름셋: arkit(기본) 또는 openxr(OpenXR 68 이름) 중 선택 가능
      · 표정 감정은 VMC 블렌드셰이프 Joy / Sorrow / Angry / Fun / Surprised / Blink_L / Blink_R 로도 함께 전송됩니다.

  ■ VRChat  —  OSC (UDP 9000, 기본 꺼짐 → 체크해서 켜기)
      · VRChat 실행 → OSC 사용 설정 → 아바타 Expression Parameter에
        HeadYaw / HeadPitch / HeadRoll (-1~1), EyeBlinkLeft … JawOpen (0~1),
        EmotionId (int 0~8), FaceTracking (0/1) 파라미터를 만들어 매핑하세요.
      · 실제 VRChat 아바타와의 실연동은 미검증입니다(설명서 10장 참고).

  ■ VTube Studio (Live2D)  —  WebSocket API ws://127.0.0.1:8001 (기본 꺼짐)
      · VTube Studio → 설정에서 API 사용 켜기 → 이 앱의 "VTube Studio API(WS)" 체크
      · VTube Studio 화면에 뜬 플러그인 승인 팝업을 한 번 허용하면 토큰이 저장됩니다.
      · 선택 패키지 websockets가 필요합니다: PowerShell에서
        .venv\Scripts\pip install websockets 실행
      · Live2D .moc3을 이 앱이 직접 그리지는 않습니다(라이선스 제약). VTube Studio와 연결해서 쓰세요.

  ■ 우리 앱 하나로 끝내는 내장 스테이지 2종 (자세히 보기 ▾ → 버츄얼 스테이지)
      · 2D PNGTuber 스테이지: "2D PNGTuber 스테이지 열기" 버튼.
        배경을 크로마키 녹색(#00FF00) / 파랑(#0000FF) / 다크(#111827) 중에 고르고
        OBS "윈도우 캡처 + 크로마키(색상 키)"로 방송에 바로 얹으세요.
        이미지가 없어도 기본 내장 캐릭터로 바로 동작합니다.
      · 3D VRM 웹 스테이지: docs\vrm-stage.html 을 Chrome/Edge에서 여세요.
        "송출 시작" 중이면 ws://127.0.0.1:39540 으로 자동 연결되고,
        .vrm 파일을 드래그앤드롭하면 3D 아바타가 실시간으로 움직입니다.
        · 화면을 마우스/터치로 드래그하면 360° 회전, 휠/핀치로 확대·축소, "정면 리셋" 버튼으로 처음 시점.
        · "360° 표정/고개 테스트" 버튼: .vrm 을 올린 뒤 누르면 트래커에 연결되지 않았어도
          고개 상하·좌우·대각선과 9감정 표정을 차례로 보여 줍니다(다시 누르면 중지).
        · 아바타를 불러오면 VRM 0.x / VRM 1.0 로드 버전 배지가 표시됩니다.
        (Three.js는 인터넷 CDN에서 불러옵니다. 오프라인에서는 안내 문구가 보입니다.)

--------------------------------------------------------------------------------
3-1. 3D 제작 툴별 연결 가이드 (VRoid Studio · Blender · Unity)
--------------------------------------------------------------------------------
  ■ VRoid Studio  (가장 추천 · 무료 · 난이도 낮음)
      슬라이더로 캐릭터를 만들고 → VRM 0.x(VSeeFace 등 기존 VMC 앱용)와
      VRM 1.0(웹 스테이지·최신 앱용)을 둘 다 내보냅니다. .vroid 원본 파일은 따로 보관하세요.
      → VSeeFace(VMC 39539) 또는 내장 3D VRM 웹 스테이지(ws 39540)에 연결.
  ■ Blender + VRM Add-on  (무료 · 중급)
      Humanoid 본 매핑 → Shape Key 표정 → SpringBone 물리 → MToon 재질 → VRM 내보내기
      → VMC 39539(VSeeFace·Warudo 실행) 또는 웹 스테이지에 드래그앤드롭.
  ■ Unity + UniVRM / EVMC4U  (무료 개인용 · 고급)
      UniVRM으로 .vrm 임포트 → EVMC4U로 127.0.0.1:39539 VMC 프로토콜을 직접 수신
      → Unity 방송·게임 엔진에서 바로 연동.
  ■ 프로토콜 요약
      · VMC Protocol      UDP 39539          VSeeFace·Warudo·VNyan·Unity(EVMC4U)·Blender
      · 내장 웹 스테이지  ws://127.0.0.1:39540  docs\vrm-stage.html
      · VRChat OSC        UDP 9000           VRChat
      · VTube Studio API  ws://127.0.0.1:8001  VTube Studio (Live2D)

--------------------------------------------------------------------------------
4. 끊김 자동 보간 & 9감정 자동 판별
--------------------------------------------------------------------------------
  ■ 끊김 자동 보간 (기본 켜짐)
      - 15fps/30fps 입력이나 웹캠 프레임 드롭 때도 60Hz로 부드럽게 이어 그려줍니다.
      - 직전 2프레임에서 속도를 추정해 짧게 외삽(최대 120ms, 감쇠)하고,
        500ms 넘게 얼굴이 안 잡히면 눈 뜨고 정면(표정 0)으로 부드럽게 돌아옵니다.
      - "자동 보간 (끊김 채움)" 체크박스로 끄고 켤 수 있어요.

  ■ 9감정 자동 판별 (기본 켜짐 · "감정 엔진" 체크박스)
      - 무표정 / 기쁨 / 슬픔 / 화남 / 놀람 / 수줍음 / 졸림 / 왼눈 윙크 / 오른눈 윙크
      - 순간 깜빡임은 윙크·졸림으로 오인하지 않도록 최소 유지 시간(140ms)을 거칩니다.
      - 출력: VMC(Joy/Sorrow/Angry/Fun/Surprised/Blink_L/Blink_R), VRChat(EmotionId 0~8),
              2D 스테이지 스프라이트 전환, 3D 스테이지 표정에 자동 반영.

  ■ 자동 부하 하향 (기본 꺼짐 — 켰을 때만 동작)
      - 최근 30프레임 평균 처리 시간이 프레임 예산의 85%를 넘으면 한 단계 낮춥니다
        (고사양→일반→저사양, 저사양이 하한). 사용자가 직접 고른 기능을 멋대로 끄지 않아요.

--------------------------------------------------------------------------------
5. 무료 아바타 제작 앱 + AI 이미지/리깅 (자세히 보기 ▾ → 아바타 스튜디오)
--------------------------------------------------------------------------------
  무료 제작 앱 카탈로그(공식 페이지에서 최신 라이선스 확인):
    · VRoid Studio   — 3D 가장 추천 (.vrm 자동 리깅·표정 내장, 무료)  https://vroid.com/en/studio
    · veadotube mini — 2D PNGTuber 초경량 추천 (리깅 0초)                https://veado.tube/
    · VSeeFace       — VMC 39539 수신 실행기                             https://www.vseeface.icu/
    · Live2D Cubism Free — 수동 리깅용 (무료판 제한 있음)
    · 사용자 지정 제작 앱 — .exe 경로를 직접 입력·저장 (앱이 대신 실행하지는 않음)
    · 오프라인 아바타 제작 스튜디오 v3(웹앱) — docs\avatar-studio\index.html 더블클릭
      (웹: https://khk229241-art.github.io/vtube-face-tracker-pc/avatar-studio/) → 직접 업로드·크로마키·
      12감정 패키징·AI 원화·3D VRM 점검에 집중한 v3(내장 코드 도형 제작기 제거). 직접 그린 PNG·AI 원화
      12장을 슬롯에 올리면 크로마키(색상 거리 + 1px 디스필)와 출력 해상도(512×512 / 고화질 1024×1024)
      정규화를 거쳐 tracker 호환 ZIP(manifest.json)으로 묶어요 (무료·100% 오프라인). 일부 슬롯만 있어도
      안내 후 안전 ZIP, 0장이면 안내. 업로드 이미지 호흡/말하기 바운스 미리보기(OS ‘동작 줄이기’ 시 자동
      정지), 감정 12종 그리드·개별 PNG 저장, 프롬프트 v2, PNGTube Remix·veadotube mini 가이드,
      VRoid Studio 3분 가이드 + 3D VRM 웹 스테이지(../vrm-stage.html) 열기 버튼을 넣었어요.

  AI 이미지 생성 (기본 꺼짐 · 프롬프트만 모드가 기본 · 버튼을 누를 때만 실행):
    · 캐릭터 한 줄 설명 입력 → "프롬프트 4/12종 생성" →
        기본 4종: idle_open / blink_closed / talk_open / blink_talk
        세부 감정 8종: happy / sad / angry / surprised / shy / sleepy / wink_left / wink_right
      → output\avatar_studio\prompts.txt 에 저장 (인터넷 필요 없음, 무료)
    · 이미지 생성 모드(선택):
        - 로컬 Stable Diffusion WebUI API (예: http://127.0.0.1:7860, /sdapi/v1/txt2img)
        - OpenAI 호환 이미지 API (본인 API 키 입력 — config.json에 로컬 저장됨, 남과 공유 금지)
      실패하거나 연결이 안 되면 자동으로 "프롬프트 파일"만 남기고 오류를 그대로 보여줍니다.
    · "PNGTuber 팩 만들기" → output\pngtuber\ 에 4장/12장 PNG + manifest.json 정리
      → 2D PNGTuber 스테이지가 이 폴더를 자동으로 읽습니다.
    · "VRM 리깅·표정 점검" → .vrm 파일의 VRM 버전, 표정 목록, ARKit 52/핵심 12 누락,
      세부 감정 프리셋(joy/happy, sorrow/sad, angry, fun/relaxed, surprised) 유무를 진단합니다.

  ★ 솔직한 한계: 2D 일러스트 1장을 프로급 Live2D(.moc3)로 완전 자동 리깅하는 것은
    무료 오픈소스 AI만으로는 불안정합니다. 그래서 ① VRoid Studio(.vrm, 3D 자동 리깅) 또는
    ② PNGTuber 4장/12장(2D, 리깅 0초) 경로를 권장합니다.

--------------------------------------------------------------------------------
6. Windows SmartScreen / Smart App Control — 정직 안내
--------------------------------------------------------------------------------
  · 이 프로그램은 MIT 라이선스(무료·오픈소스)입니다. 하지만 라이선스를 추가하는 것만으로
    Windows SmartScreen이나 Smart App Control 경고가 사라지지는 않습니다.
    SmartScreen은 "유료 유료 코드 서명 인증서(OV/EV)"와 "다운로드 평판"을 기준으로 판단하기 때문입니다.
  · 이 프로그램은 .bat(스크립트) + .py(Python 소스)로 실행되며, 서명되지 않은 .exe를
    직접 실행하지 않습니다. 그래서 미서명 .exe보다 경고를 덜 만나고, 소스를 직접 볼 수 있어 안전합니다.
  · 파란 경고창이 뜰 때 정상 확인 절차:
      1) ZIP 파일을 받은 경우: 파일 우클릭 → 속성 → 맨 아래 "차단 해제(Unblock)" 체크 → 확인
      2) 압축을 푼 뒤 .bat 파일 우클릭 → 속성 → 같은 방법으로 "차단 해제"
      3) 파란 SmartScreen 창이 뜨면 → "추가 정보" 클릭 → "실행" 클릭
      4) Smart App Control 이 켜져 있어 실행이 막히면: Windows 설정 → 개인 정보 및 보안 →
          Windows 보안 → 앱 및 브라우저 컨트롤 → Smart App Control 을 끄거나,
          "어차피" 신뢰할 수 없으면 실행하지 마세요.
  · 향후 .exe로 배포할 경우: 무료 오픈소스용 코드 서명 서비스 SignPath.org (OSS)를
    이용해 정식 서명 인증서로 서명할 수 있습니다.  https://signpath.org/
  · 자동 업데이트는 update_tracker.bat 으로만 합니다(새 버전을 받아 코드·문서만 교체).
    config.json, avatars\, logs\, models\, *.vrm, *.png 는 절대 덮어쓰지 않습니다.

--------------------------------------------------------------------------------
7. CPU 부하를 줄이는 팁
--------------------------------------------------------------------------------
  · 저사양 PC는 "저사양" 프리셋(320×240 @ 15fps, 표정 12개)으로 시작하세요.
  · 해상도는 640×480 이상으로 올리지 않는 것이 좋습니다(웹캠 원본이 720p라도 줄여서 씁니다).
  · 얼굴이 밝고 정면으로 잘 보이게 해 주세요. 역광·형광등 눈부심은 인식률을 떨어뜨립니다.
  · "자동 부하 하향"을 켜 두면 컴퓨터가 바쁠 때 자동으로 한 단계 낮춰 줍니다.
  · 미세 표정(볼·코·입술)을 끄고, 미리보기를 끄면 CPU를 거의 쓰지 않습니다.
  · OBS에서 윈도우 캡처(2D 스테이지)나 브라우저 소스(3D 스테이지)를 쓰면
    여러 프로그램을 동시에 켜지 않아도 됩니다.

--------------------------------------------------------------------------------
8. 자세히 보기 ▾ 안의 도구들
--------------------------------------------------------------------------------
  · 정면 캘리브레이션(1초): 송출 중에 누르면 1초간 정면을 기준으로 머리 오프셋·표정 기준값 저장
  · 진단 로그 내보내기: logs\diagnostic-날짜.log 생성 — API 키·토큰·이메일은 [REDACTED]로 가림
  · 자동 복구 점검 실행: 사용자가 누를 때만 실행! 손상된 config.json 백업·복구, 누락 폴더 생성,
    포트(39539/9000/39540) 충돌 확인·대체 포트 제안, 모델 파일·패키지 확인
  · 업데이트 확인(미리보기): GitHub Release 최신 버전과 비교만 함(파일 변경 없음)

--------------------------------------------------------------------------------
9. 명령줄(고급)
--------------------------------------------------------------------------------
  .venv\Scripts\python app.py                     GUI 실행
  .venv\Scripts\python app.py --headless --mock --seconds 5    콘솔 모의 실행
  .venv\Scripts\python app.py --self-test --mock   3개 프리셋 모의 60프레임 비교 리포트
  .venv\Scripts\python app.py --preset low --engine mediapipe
  .venv\Scripts\python app.py --list-cameras
  .venv\Scripts\python app.py --diagnose | --self-heal | --update-check | --update-apply
  .venv\Scripts\python tests\test_tracker.py      단위 테스트 60개

--------------------------------------------------------------------------------
10. 현실적 한계 (꼭 읽어 주세요 — 정직한 미검증 목록)
--------------------------------------------------------------------------------
  · 이 프로젝트는 Linux 개발 환경에서 제작·검증했습니다. 실제 Windows 웹캠·tkinter GUI·
    VSeeFace/Warudo/VNyan·VRChat·VTube Studio 실기기 연동은 아직 사람이 직접 확인하지 않았습니다.
  · MediaPipe 얼굴 추론의 실제 ms/frame은 웹캠 환경에서 측정하지 않았습니다.
    (자체 테스트 숫자는 모의(Mock) 엔진 기준의 루프 오버헤드입니다.)
  · GNM GLR Edge XXS는 729개 2D 랜드마크만 출력하는 모델입니다. 블렌드셰이프(68 OpenXR)는
    GNM 전체 파이프라인(GMR ViT-Large + JAX Fitter + OpenXR Mapper)이 필요해
    이 앱은 GNM을 "선택형 랜드마크 어댑터"로만 제공합니다(실제 가중치 추론 미검증).
    GNM 전체 ViT-Large + JAX Fitter는 CPU 실시간에 부적합합니다.
  · 고개 회전 방향(yaw/pitch/roll)은 카메라/좌표계에 따라 반대로 보일 수 있습니다.
    그럴 때는 config.json의 "head_sign_yaw" / "head_sign_pitch" / "head_sign_roll" 값을 1 ↔ -1 로 바꿔 저장하세요.
  · AI 이미지 생성은 사용자가 직접 누를 때만 호출됩니다. 결과 품질·비용은 사용하는 모델/서비스에 따라 다릅니다.
  · Live2D .moc3 직접 렌더링은 SDK 라이선스 제약 때문에 넣지 않았습니다(VTube Studio 연동으로 안내).

--------------------------------------------------------------------------------
11. 파일 구성 & 라이선스
--------------------------------------------------------------------------------
  run_tracker.bat          실행 (Python 확인 → .venv → 패키지 설치 → GUI)
  download_models.bat      MediaPipe 모델 다운로드 (+ download_models.bat gnm 선택)
  update_tracker.bat       안전 업데이터 (config/avatars/logs/models 보호)
  README_KO.txt            이 파일 (초보자 빠른 시작)
  bat_guide_ko.txt         .bat 3종 상세 설명·오류 대처·SmartScreen
  세부 설명.txt            모듈·옵션·프로토콜 상세
  README.md                GitHub 저장소 소개
  LICENSE                  MIT License (Copyright (c) 2026 khk229241-art)
  THIRD_PARTY_LICENSES.txt 제3자 라이선스 안내 (GNM·MediaPipe = Apache 2.0 등)
  requirements.txt         필수 패키지 3개 + 선택 패키지 주석
  app.py                   GUI + CLI
  tracker_core\            핵심 모듈들 (필터·보간·감정·매퍼·송출·엔진·스테이지·아바타 스튜디오·도구)
  docs\                    소개·다운로드 웹앱 + 3D VRM 웹 스테이지 (vrm-stage.html)
  docs\avatar-studio\      오프라인 아바타 제작 스튜디오 7개 파일 (index.html · styles.css · app.js ·
                           zip-builder.js · vrm-inspector.js · README_KO.txt · LICENSE)
  tests\                   단위 테스트
  models\                  download_models.bat 이 만드는 폴더 (배포 ZIP에는 없음)
================================================================================
