# ilikevideo

설명 자료(문서, 강의자료, PDF, HTML, md, 노트)를 **한국어 더빙 개념 설명 영상(mp4)** 으로 만드는 에이전트 스킬입니다. 같은 폴더를 Claude Code, Codex, Antigravity(`agy`)에서 그대로 씁니다.

- 1920×1080 HTML 슬라이드에 움직이는 그림을 넣습니다. 단계별 등장, 흐르는 데이터, 경로를 따라 움직이는 점, 선 그리기, 숫자 바뀌기, 직접 계산해 그리는 애니메이션 같은 것입니다.
- edge-tts 한국어 음성(기본 `ko-KR-SunHiNeural`)으로 더빙하고, 자막은 화면 아래 띠에 넣습니다.
- 자료에 없는 사실, 숫자, 곡선은 지어내지 않습니다. 자료 밖 보충 설명은 "참고로"와 별도 카드로 구분합니다.
- 렌더 전에 검사(문장 길이, 금지 패턴, 화면 넘침), 미리보기, 실제 TTS 길이 기준 캡처로 화면을 확인합니다.
- 같은 문장과 같은 화면은 캐시해 두어, 고친 장면만 다시 만듭니다.

## 설치

### 한 번에 설치 (권장)

[`skills` CLI](https://github.com/vercel-labs/skills)로 세 에이전트에 한꺼번에 설치합니다. Node.js 22.20 이상이 필요합니다.

```bash
npx skills add RainDrop3-skills/ilikevideo -g -a claude-code codex antigravity antigravity-cli -y
```

업데이트는 `npx skills update ilikevideo`로 합니다.

### 직접 clone

각 에이전트가 스킬을 읽는 폴더는 다음과 같습니다.

| 에이전트 | 스킬 폴더 |
|---|---|
| Claude Code | `~/.claude/skills/` |
| Codex | `~/.agents/skills/` |
| Antigravity CLI (`agy`) | `~/.agents/skills/` |
| Antigravity IDE | `~/.gemini/config/skills/` |

한 곳에 clone하고 나머지 폴더에는 링크를 겁니다.

```bash
# macOS / Linux / Git Bash
git clone https://github.com/RainDrop3-skills/ilikevideo.git ~/.agents/skills/ilikevideo
mkdir -p ~/.claude/skills ~/.gemini/config/skills
ln -s ~/.agents/skills/ilikevideo ~/.claude/skills/ilikevideo
ln -s ~/.agents/skills/ilikevideo ~/.gemini/config/skills/ilikevideo
```

```powershell
# Windows PowerShell (Junction은 관리자 권한이 필요 없습니다)
git clone https://github.com/RainDrop3-skills/ilikevideo.git "$env:USERPROFILE\.agents\skills\ilikevideo"
New-Item -ItemType Directory -Force "$env:USERPROFILE\.claude\skills", "$env:USERPROFILE\.gemini\config\skills" | Out-Null
New-Item -ItemType Junction -Path "$env:USERPROFILE\.claude\skills\ilikevideo" -Target "$env:USERPROFILE\.agents\skills\ilikevideo"
New-Item -ItemType Junction -Path "$env:USERPROFILE\.gemini\config\skills\ilikevideo" -Target "$env:USERPROFILE\.agents\skills\ilikevideo"
```

쓰는 에이전트가 하나뿐이면 그 폴더에 clone만 하면 됩니다.

### 필요한 것

- Python 3과 패키지: `python -m pip install edge-tts imageio-ffmpeg playwright pillow`
- 브라우저: 설치된 Edge를 headless로 씁니다. Edge가 없으면 `python -m playwright install chromium`으로 받은 Chromium을 씁니다.
- 인터넷: edge-tts가 온라인 음성 서비스를 씁니다.
- ffmpeg는 imageio-ffmpeg에 들어 있어 따로 설치하지 않습니다.

## 사용

자료가 있는 폴더에서 에이전트에게 이렇게 말하면 됩니다.

- "이 PDF로 개념 설명 영상 만들어줘"
- "3장 설명 html을 10분짜리 더빙 영상으로 만들어줘"
- "강의자료 폴더를 주제별 설명 영상으로 나눠서 만들어줘"
- "만들기 전에 편별 분량만 알려줘"
- "s05 장면 그림 고치고 다시 렌더해줘"

결과는 기본으로 `<자료 폴더>/영상/<주제> - 개념설명.mp4`에 저장됩니다. 작업 폴더 `_영상작업/<이름>/`에는 대본(`scenes.json`), 슬라이드, 캐시가 남아 나중에 고칠 때 씁니다.

## 구조

| 경로 | 내용 |
|---|---|
| `SKILL.md` | 작업 절차 (에이전트가 읽는 지침) |
| `tool/make_video.py` | `check` · `times` · `preview` · `shots` · `render`. TTS, 프레임 캡처, 합성 |
| `tool/slide.css` | 슬라이드 레이아웃, 카드, 색 변수, 움직임 클래스 |
| `tool/slide.js` | 단계 표시와 시간축 제어 (`data-along`, `data-count-to`, `data-typewriter`, `window.ANIM`) |
| `references/animation.md` | 움직임 도구 사용법, 레시피, 자주 하는 실수 |
| `references/narration.md` | 대본 규칙, 발음 표기, 음성 바꾸기, 분량 계산 |
| `examples/` | `scenes.json`과 슬라이드 4장 (형식 본보기) |

## 한계

- 학습 보조 자료입니다. 내용은 원자료를 기준으로 확인하세요.
- 전체 렌더는 10분 영상에 수십 분 걸리고, 브라우저를 여러 개 띄워 메모리를 꽤 씁니다.
- 대본 문장은 TTS를 위해 Microsoft 온라인 음성 서비스(edge-tts)로 전송됩니다.
