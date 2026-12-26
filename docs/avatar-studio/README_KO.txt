================================================================================
 Avatar Studio  v3.0.0  —  직접 업로드·크로마키·12감정 패키징·AI 원화·3D VRM 점검
================================================================================

직접 그린 PNG나 AI 원화 12장을 슬롯에 올리면 크로마키·1px 디스필로 다듬어
12장 표정 세트(PNG 512×512 또는 고화질 1024×1024)와 vtube-face-tracker-pc 와
100% 호환되는 ZIP(PNG + manifest.json)으로 묶어 주는 무료 오프라인 앱입니다.

v3에서는 내장 코드 도형 제작기(파츠·색상·자동 생성 렌더러)를 완전히 걷어내고
‘직접 업로드 · 감정 12종 · AI 생성 · 3D VRM 점검’ 4개 탭에 집중했어요.
· 라이선스: MIT (무료, 소스 공개)
· 외부 라이브러리 / CDN 없음 — 인터넷 없이도 전부 동작합니다.
  (예외: ‘AI 생성’ 버튼을 직접 누를 때, ‘3D로 미리보기’ 버튼을 직접 누를 때만 외부에 연결)

--------------------------------------------------------------------------------
1. 실행 방법 (설치 없음 · 딱 1단계)
--------------------------------------------------------------------------------
  · ZIP을 압축 해제한 폴더에서 index.html 을 더블클릭하면 끝!
    (크롬 Chrome / 엣지 Edge / 웨일 같은 최신 브라우저를 권장합니다.)

  폴더 구성 (7개 파일)
  · index.html          화면 (이 파일을 여세요)
  · styles.css          디자인 (Apple HIG 감성)
  · app.js              메인 동작 (업로드·크로마키·미리보기·내보내기·AI·VRM UI)
  · zip-builder.js      순수 JS ZIP 빌더 (store 방식 + CRC32, 외부 CDN 0)
  · vrm-inspector.js    3D .vrm(GLB+JSON) 순수 JS 점검기
  · README_KO.txt       이 설명서
  · LICENSE             MIT

--------------------------------------------------------------------------------
2. 첫 화면 사용법 (딱 3가지만 보여요)
--------------------------------------------------------------------------------
  1) 미리보기 : 이미지를 올리기 전에는 깔끔한 빈 상태 안내와 “이미지 올리기”
                보조 버튼이 보여요. 이미지를 올리면 “호흡”을 켜 두었을 때
                상하·스케일 스웨이와 미세 고개 기울기로 살아 움직이고,
                “말하기 바운스”를 켜면 말할 때처럼 통통 튀어요.
                강도는 0~100%로 조절해요. 운영체제의 ‘동작 줄이기
                (prefers-reduced-motion)’를 켜면 움직임이 자동으로 멈춰요.
                “자동 깜빡임”은 무표정(idle_open)과 깜빡임(blink_closed)을
                둘 다 올렸을 때만 번갈아 보여줘요.
  2) “ZIP으로 내보내기” : 맨 위 큰 파란 버튼 하나뿐인 주 버튼.
                업로드한 슬롯 PNG와 manifest.json을 묶어
                avatar-studio-pack.zip 으로 저장해요.
                · 12장을 모두 채우면 12종 전체 + manifest.json
                · 일부만 올렸어도 안내 문구와 함께 올린 슬롯만 ZIP으로 묶어요
                  (manifest에도 실제로 들어 있는 슬롯만 표시돼요).
                · 0장이면 “먼저 이미지를 올려 주세요” 안내만 보여줘요.
                “출력 해상도”에서 512×512(기본·호환) 또는 1024×1024(고화질)를
                고를 수 있어요.
  3) “이미지 올리기” : 빈 상태의 보조 버튼. 아직 비어 있는 첫 슬롯(보통
                idle_open)에 내 PNG를 바로 올려요.

  ★ 만들어진 ZIP은 그대로 vtube-face-tracker-pc 폴더의 output\pngtuber 에 압축을 풀어 넣으면
    tracker의 내장 2D PNGTuber 스테이지가 바로 읽습니다.
    (폴더에 idle_open.png … wink_right.png + manifest.json 이 들어가요.)

--------------------------------------------------------------------------------
3. 아래 탭 4개 설명
--------------------------------------------------------------------------------
  ■ 직접 업로드 (기본 첫 탭)
      · 12종 슬롯(idle_open … wink_right)마다 “PNG 업로드” 버튼 또는
        카드에 파일을 끌어다 놓으면 그 슬롯에 들어가요.
      · 업로드한 이미지는 비율을 유지한 채 출력 해상도(512/1024) 투명 캔버스
        가운데에 맞춰 저장돼요. (1024×1024 이상 고해상도 원화를 올리면
        고화질 출력에서도 선이 살아 있어요.)
      · “업로드할 때 배경색을 투명으로 제거”를 켜 두면 지정한 색(기본 #00FF00
        초록)과의 색상 거리 허용 오차(0~150) 안에 드는 픽셀을 투명으로 지워요.
      · “가장자리 1px 디스필(색 번짐 완화)”을 켜 두면 배경 경계 1px에 남은
        초록/파랑 번짐 색을 중화해 합성할 때 초록 테두리가 덜 보여요.
        AI로 만든 크로마키 초록 배경 이미지에 딱 맞아요.
      · “비우기”를 누르면 그 슬롯을 다시 빈 상태로 되돌려요.
      · “아바타 이름”은 manifest.json의 name으로 기록돼요.

  ■ 감정 12종
      · tracker의 SPRITE_KEYS_12 와 같은 키·순서예요.
        idle_open     무표정 (눈 뜸) — neutral / idle
        blink_closed  깜빡임 (눈 감음) — neutral / blink
        talk_open     말하기 (입 열림) — neutral / talk
        blink_talk    깜빡이며 말하기 — neutral / blink_talk
        happy         기쁨 — happy / emotion
        sad           슬픔 — sad / emotion
        angry         화남 — angry / emotion
        surprised     놀람 — surprised / emotion
        shy           수줍음 — shy / emotion
        sleepy        졸림 — sleepy / emotion
        wink_left     왼눈 윙크 — wink_left / emotion
        wink_right    오른눈 윙크 — wink_right / emotion
      · 업로드한 이미지가 카드에 바로 보이고, 아직 비어 있는 슬롯은
        “누락 · 비어 있음” 배지로 표시돼요.
      · 카드를 누르면 위 미리보기가 그 표정으로 바뀌고,
        “PNG 저장”으로 한 장씩 받을 수 있어요.

  ■ AI 생성 (선택 · 기본 꺼짐)
      · 프롬프트 v2: high quality anime illustration, cel shaded, glossy eyes, clean lineart,
        live2d-ready bust portrait, flat plain solid #00FF00 green-screen background …
        (셀 채색·광택 눈·깨끗한 선화·Live2D용 상반신 원화 품질 키워드 반영)
      · 1) 프롬프트만 (무료·오프라인·기본)
          캐릭터 한 줄 설명을 넣고 “12개 프롬프트 복사”를 누르면, tracker의 avatar_studio.py 와
          똑같은 12종 완성 프롬프트(STYLE_SUFFIX · NEGATIVE_PROMPT 포함)를 만들어요.
          “prompts.txt 저장”으로 파일로도 받을 수 있어요.
      · 2) 이미지까지 바로 만들기 (버튼을 누를 때만 호출)
          - 로컬 SD WebUI: http://127.0.0.1:7860/sdapi/v1/txt2img 에 512×512로 요청
            (SD WebUI를 --cors-allow-origins=* 로 실행해야 브라우저 호출이 돼요)
          - OpenAI 호환 API: /images/generations 에 요청 (b64_json 또는 url 응답 지원)
          - API 키는 저장하지 않고 이 화면 메모리에만 둬요. 새로고침하면 사라지고 로그·파일 어디에도 남지 않아요.
          - 생성된 이미지는 12종 슬롯에 자동으로 들어가요(크로마키 설정 적용).
          - 연결에 실패하면 완성 프롬프트 12개를 아래 상자에 자동으로 열어 줘요(폴백).
      · “PNGTube Remix · veadotube mini 레이어/사용 가이드” 카드(기본 접힘)에서
        외부 툴의 강점·레이어 분리 팁(몸통/앞머리/눈/입)·내보내기 방법을 확인하세요.
      · 솔직 안내: 진짜 유튜브급 2D는 고해상도 일러스트/AI 원화를 직접 업로드하는 게
        가장 좋아요. 이 앱은 그 원화를 12종 슬롯으로 정리·패키징해 줍니다.

  ■ 3D VRM 점검
      · 탭 상단의 “VRoid Studio 3분 빠른 제작 가이드” 카드(기본 접힘)를 펼치면
        무료 설치 → 프리셋 조합 → VRM 내보내기 → 이 화면 점검 4단계를 볼 수 있어요.
      · “3D VRM 웹 스테이지 열기” 보조 버튼은 tracker ZIP의 docs\avatar-studio\ 폴더에서 열면
        ../vrm-stage.html 3D 스테이지로 바로 이동해요. 오프라인 단독 폴더로 열면 ../vrm-stage.html이
        없어 안내 문구가 뜨고, 웹(https://khk229241-art.github.io/vtube-face-tracker-pc/vrm-stage.html)에서 열 수 있어요.
      · 프로급 3D 의상·헤어 조형은 무료 VRoid Studio를 권장하며,
        완성한 .vrm을 여기에 올려 표정·호환성을 바로 점검할 수 있습니다.
      · .vrm 파일을 끌어다 놓거나 눌러서 선택 — 파일은 브라우저 밖으로 나가지 않아요.
      · 순수 JS 파서가 오프라인에서 바로 알려 주는 것:
          - VRM 0.x / VRM 1.0 구분과 버전, 이름/작가, 표정 개수, 모프타깃 개수
          - ARKit 52(PerfectSync) 커버리지 % 와 누락 목록
          - 핵심 12(LOW_12: eyeBlinkLeft … browDownRight) 있음/누락
          - 세부 감정 프리셋(joy/happy · sorrow/sad · angry · fun/relaxed · surprised) 있음/누락
          - 9감정 대응(tracker의 EMOTION_TO_VMC 기준: 무표정·기쁨·슬픔·화남·놀람·수줍음·졸림·왼눈/오른눈 윙크) 있음/누락
          - 파일 안에 들어 있는 썸네일 이미지 미리보기
      · “3D로 미리보기 (인터넷 필요)” 버튼을 누르면 Three.js(CDN)로 3D 화면을 띄워
        표정 버튼을 눌러 모프타깃이 움직이는지 확인할 수 있어요.
        인터넷이 없거나 실패해도 위 점검 리포트는 100% 그대로 동작해요.
      · 손상된 파일 · glTF일 뿐 VRM 확장이 없는 파일은 앱이 멈추지 않고 이유를 알려 줘요.

--------------------------------------------------------------------------------
4. manifest.json 구조 (vtube-face-tracker-pc 와 동일)
--------------------------------------------------------------------------------
  {
    "version": 1,
    "name": "My PNGTuber",
    "description": "",
    "generated_by": "vtube-face-tracker-pc avatar_studio",
    "sprite_count": 12,
    "sprites": [ { "key": "idle_open", "file": "idle_open.png", "emotion": "neutral", "role": "idle" }, … 12개 ],
    "emotion_sprites": {
      "neutral": { "open": "idle_open", "blink": "blink_closed", "talk": "talk_open", "blink_talk": "blink_talk" },
      "happy": { "open": "happy", "blink": "happy" }, … 9감정
    },
    "emotion_order": ["neutral","happy","sad","angry","surprised","shy","sleepy","wink_left","wink_right"],
    "veadotube_mini_hint": {
      "idle": "idle_open.png",
      "talking": "talk_open.png",
      "blink": "blink_closed.png (또는 blink_talk.png)",
      "extra_emotions": "happy / sad / angry / surprised / shy / sleepy / wink_left / wink_right (선택)"
    }
  }

  · tracker_core/avatar_studio.py 의 build_pngtuber_manifest(present_ids=…) 결과와 키·값이 같습니다.
    (일부 슬롯만 올렸을 때는 그 슬롯만 sprites 에 들어가고 sprite_count 도 실제 장수가 돼요.)
  · tracker의 package_pngtuber_pack()은 기본 4종(idle_open · blink_closed · talk_open ·
    blink_talk)이 있어야 성공해요. 12장을 모두 채우면 그대로 재패키징돼요.

--------------------------------------------------------------------------------
5. 솔직한 한계 (미리 알려 드려요)
--------------------------------------------------------------------------------
  · 이 앱은 내장 캐릭터 제작기(코드 도형 렌더링)를 제공하지 않아요.
    이미지(직접 그린 PNG · AI 원화 · 외부 툴 결과물)를 준비해 올려 주셔야 해요.
  · 이 앱은 2D PNGTuber(스프라이트 12장) 패키징 앱입니다. 2D 일러스트를 Live2D .moc3로
    자동 리깅하지는 않아요. 3D 모델을 직접 조형하지도 않아요(VRM 점검·미리보기만 담당).
  · AI 이미지 생성은 선택 기능이며, 실제 호출은 사용자가 버튼을 눌렀을 때만 일어나요.
    연결 실패·CORS 차단 시에도 프롬프트 복사로 계속 쓸 수 있어요.
  · 3D 미리보기(Three.js)는 인터넷이 필요하고, VRM의 재질(MToon)을 완전히 재현하지는 않아
    실제 앱(VSeeFace 등)과 색감이 조금 다를 수 있어요. 점검 리포트는 인터넷 없이 100% 동작합니다.
  · 호흡·말하기 바운스는 미리보기용 시뮬레이션이며, 출력 PNG에는 올린 이미지 그대로 담겨요
    (실제 움직임은 tracker·PNGTube Remix·veadotube mini가 담당).

--------------------------------------------------------------------------------
6. 문제 해결
--------------------------------------------------------------------------------
  · ZIP이 안 열려요 → Windows 탐색기·macOS·Python zipfile 모두에서 열리는 표준 ZIP입니다.
                       압축 해제 도구가 오래됐다면 최신 도구로 열어 보세요.
  · “복사”가 안 돼요 → 브라우저가 클립보드를 막은 경우 아래 상자에 프롬프트를 열어 줘요.
                       상자를 누르고 전체 선택(Ctrl+A) → 복사(Ctrl+C) 하세요.
  · 로컬 SD 연결 실패 → SD WebUI 실행 시 --cors-allow-origins=* 옵션을 붙였는지 확인하세요.
  · VRM 점검 실패  → “점검할 수 없어요: …” 뒤에 이유가 나와요(glTF 헤더 아님 / 파일 잘림 /
                     JSON 청크 손상 / VRM 확장 없음).
  · 모바일에서도 열려요 → 화면 폭 320px까지 가로 넘침 없이 동작합니다.

================================================================================
 무료 MIT · 문의/수정은 이 파일과 같은 폴더의 소스를 그대로 고치면 됩니다.
================================================================================
