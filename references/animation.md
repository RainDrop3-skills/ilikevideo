# 움직임 도구 사용법과 자주 하는 실수

슬라이드를 쓰기 전에 읽는다. 도구가 시간을 직접 정해 프레임을 한 장씩 찍는다. 그래서 움직임은 모두 "장면 시각 T의 화면"으로 계산돼야 한다. 근거 코드는 `tool/slide.js`(맨 위 설명)와 `tool/slide.css`("움직임" 절)이다.

## 1. 시간 규칙

- 모든 움직임의 0초는 **그 요소가 드러난 순간**이다. 이 시각은 가장 가까운 `data-step` 조상이 드러날 때다. `data-step` 조상이 없으면 장면이 시작될 때다.
- 그래서 움직임은 그것을 설명하는 나레이션과 **같은 step**에 넣는다.
- step 안에서 순서를 줄 때는 `--d` 또는 `data-delay`(초)로 늦춘다.
  - 문장 하나는 약 4~6초다. 정확한 시각은 `make_video.py <폴더> times`의 "단계 안 시각" 열에서 확인한다.
  - 예: 표에 `+6.7s`로 나온 문장에 맞추려면 `--d:6.9s` 정도로 둔다.
- **지연은 그 step의 길이보다 짧아야 한다.**
  - 길면 그 요소는 step이 끝날 때까지 나오지 않는다.
  - 마지막 step이면 영상에서 끝내 보이지 않는다.
  - `shots`로 만든 4컷 중 마지막 컷에서 모든 요소가 보여야 한다.

## 2. CSS 움직임 클래스 (`.slide` 안 요소에 붙인다)

| 클래스 | 동작 | 기본 길이 | 반복 |
|---|---|---|---|
| `a-draw` | SVG 선이 그려진다. 요소에 **`pathLength="1"` 필수** | 1.2s | 1회 |
| `a-fade` · `a-rise` | 나타나기 · 아래에서 떠오르기 | .6s | 1회 |
| `a-pop` | 튀어나오기(작게 → 원래 크기) | .6s | 1회 |
| `a-slide-l` · `a-slide-r` | 왼쪽 · 오른쪽에서 밀려 들어오기 | .7s | 1회 |
| `a-grow-x` · `a-grow-y` | 막대가 자란다(가로는 왼쪽, 세로는 아래가 기준) | 1s | 1회 |
| `a-shake` | 좌우로 흔들린다(오류·거부 표현) | .45s | 2회 |
| `a-flow` | 선 위로 점선이 흐른다(데이터·신호 흐름) | 1s | 무한 |
| `a-pulse` · `a-blink` | 흐려졌다 돌아오기 · 깜빡이기 | 1.6s · 1s | 무한 |
| `a-spin` | 회전 | 2s | 무한 |

- 지연은 `style="--d:.8s"`, 길이는 `style="--dur:1.5s"`로 바꾼다.
- `<style>`에 직접 `@keyframes`를 만들어 써도 된다. 도구가 `document.getAnimations()`로 시간을 제어하므로 CSS 애니메이션이면 무엇이든 된다.
  - 이때 `animation-delay`는 `var(--d,0s)`처럼 쓴다.
  - 예: 스위치 손잡이가 켜지는 `@keyframes knob{to{translate:34px 0}}`에 `animation:knob .5s ease-out var(--d) forwards`를 단다.
- **무한 반복이 하나라도 보이면 그 step은 처음부터 끝까지 초당 30장을 찍는다.** 렌더가 느려지고 파일이 커진다.
  - 해당하는 것: `a-flow`, `a-pulse`, `a-blink`, `a-spin`, 반복하는 `data-along`
  - 의미가 있는 곳에만 쓴다. 장식용으로 깜빡임을 여기저기 두지 않는다.

## 3. 데이터 속성 (slide.js)

### `data-along="#경로id"`: 경로를 따라 움직이는 점

```html
<path id="pReq" d="M250,370 L540,370" .../>
<circle r="13" data-along="#pReq" data-dur="1.2" data-delay="0.5" style="fill:var(--tip)"/>
<g data-along="#pReq" data-dur="1.2"><rect x="-16" y="-14" width="32" height="28" rx="6"/></g>
```

**움직이는 요소**
- `circle`이면 `cx`·`cy`를 바꾼다.
- 그 밖의 요소는 `transform="translate(x,y)"`로 옮긴다. 그래서 모양은 (0,0)을 중심으로 그린 `<g>` 안에 넣는다.

**속성**
- `data-dur`: 한 번 지나가는 시간(기본 2초)
- `data-delay`: 출발 전 지연(초)
- `data-reverse`: 경로를 거꾸로 간다.
- `data-loop="쉼(초)"`: 이동한 다음 그만큼 숨었다가 다시 출발한다. 값 없이 `data-loop`만 쓰면 쉼 없이 반복한다.

**반복이 아닐 때(`data-loop` 없음)**
- 출발 전에는 경로 시작점에 **보이는 채로** 서 있다.
- 도착한 뒤에는 끝점에 **계속 남는다**.
- 요청·응답처럼 "한 번 지나가고 사라지는" 점은 `data-loop="999"`로 쓴다. 한 번 지나간 뒤 999초 동안 숨으므로 사실상 한 번만 지나간다. 출발 전에도 숨는다.

**흐름 표현**
- 같은 경로에 점 2~3개를 `data-delay`로 0.6초씩 어긋나게 두면 연속 흐름이 된다(예: examples/slides/s03.html).

### `data-count-to="41.6"`: 숫자 바뀌기

- `data-from`(기본 0), `data-dur`(1.2), `data-delay`, `data-decimals`(소수 자리), `data-prefix`, `data-suffix`를 쓸 수 있다.

### `data-typewriter`: 글자가 한 자씩 써지기

- 요소의 글자를 `data-dur`(1.5) 동안 써 나간다. `data-delay`도 쓸 수 있다.
- 명령어 입력이나 로그 출력 장면에 쓴다.

## 4. `window.ANIM`: 직접 그리는 움직임

```html
<script>
(function () {
  window.ANIM = function (T, A) {
    // T: 장면 시각(초), A.t: 지금 step이 시작된 뒤의 초, A.step: 지금 step 번호
    var x = A.lerp(100, 600, A.seg(A.t, 0.5, 3.0));   // 0.5~3.0초 동안 100 → 600 (부드럽게)
    document.getElementById('dot').setAttribute('cx', x);
  };
  window.ANIM_UNTIL = {1: 0, 2: 3.2, 3: 0};   // step별 "이 초 뒤로는 그림이 안 바뀜". 0 = 정지
})();
</script>
```

**A에 들어 있는 것**
- 시각: `A.T`, `A.t`, `A.step`
- `A.stepStart(k)`: k단계가 시작하는 장면 시각
- `A.reveal(el)`: 요소가 드러나는 장면 시각
- `A.local(k 또는 el)`: 그 시점 뒤로 흐른 초
- 계산 도구:
  - `A.seg(t, t0, t1)`: t0~t1을 0→1로 부드럽게 바꾼다.
  - `A.lerp(a, b, x)`, `A.ease(x)`, `A.clamp(x, a, b)`

**규칙**
- **T만 보고 화면 전체를 그리는 순수 함수**로 짠다. 앞 프레임 상태를 누적하지 않는다. 프레임은 순서대로 찍히지 않을 수 있다.
- 지난 step의 결과는 끝 상태로 그린다. 예: `var tt = A.step === 2 ? A.t : 99;`
- `ANIM_UNTIL`을 빠뜨리면 그 step 내내 프레임을 찍어 렌더가 느려진다.
  - 숫자 하나를 주면 모든 step에 같은 값이 적용된다.
  - 반복하는 그림이면 그 step의 길이만큼 둔다.
- 투명도처럼 범위가 있는 값은 `A.clamp`로 0~1에 묶는다.
- 예: examples/slides/s04.html(2관절 팔과 손끝 궤적)

**잘 맞는 곳**
- 관절·각도·좌표가 바뀌는 그림, 곡선이 시간에 따라 그려지는 그래프
- 큐와 버퍼(새 값이 들어오면 오래된 값이 밀려남), 패킷 손실과 재전송
- 학습 곡선처럼 계산으로 그리는 그림

## 5. 금지 (check가 잡는다)

- `Math.random()`: 난수가 필요하면 고정 배열이나 간단한 시드 계산을 쓴다.
- 실제 시계: `Date.now()`, `new Date()`, `performance.now()`
- 타이머: `setTimeout`, `setInterval`, `requestAnimationFrame`
- CSS `transition`
- SVG SMIL: `<animate>`, `<animateMotion>`, `<set>`
- 외부 리소스: CDN, 웹 이미지, 웹폰트. 그림은 inline SVG로 그린다.
- slide.css·slide.js 직접 링크: 도구가 넣는다.

## 6. 자주 하는 실수

1. **같은 요소에 `data-step`과 `a-*` 클래스를 함께 달면 `a-*`가 등장 효과를 대신한다.** 둘 다 `animation` 속성을 쓰기 때문이다.
   - `a-rise`·`a-fade`·`a-pop`·`a-slide-*`·`a-draw`는 지연(`--d`) 동안 숨어 있다가 나타난다. 그래서 "step 안에서 늦게 등장"시킬 때는 `data-step` 요소에 바로 달아도 된다.
   - `a-shake`·`a-pulse`·`a-blink`는 숨기지 않는다. 등장 효과 없이 step 시작에 바로 보이고, `--d`가 지나야 효과가 나온다.
   - "늦게 나타나서 흔들리기"는 감싸서 만든다: `<div data-step="3" class="a-rise" style="--d:7s"><div class="card warn a-shake" style="--d:7.6s">…</div></div>`
2. **SVG 요소에 `a-pop`·`a-spin`·`a-grow-*`를 쓸 때는 그 요소에 `transform` 속성이 없어야 한다.** 있으면 안쪽 요소에 건다.
3. **화살표 마커**는 `<marker refX="8" refY="5" markerWidth="10" markerHeight="10" orient="auto"><path d="M0,0 L10,5 L0,10 z"/></marker>`로 만든다. refY가 중심에서 어긋나면 깃발처럼 보인다.
4. **SVG 안의 `data-focus`는 도형 테두리만 굵게 한다.** 글자에 외곽선을 넣지 않는다. 블록 안 글자에 강조 테두리가 겹치면 읽기 어려워진다. 글자를 강조하려면 `fill` 색만 바꾼다.
5. **반복 이동 점은 끝점에 쌓여 보이거나 화면을 어지럽힌다.**
   - 한 번 오가는 개념(요청·응답, 탐색 패킷)은 `data-loop="999"`로 한 번만 지나가게 한다.
   - 한 화면에서 동시에 움직이는 것은 2~3가지 이하로 둔다.
6. **움직이는 아이콘의 경로가 글자(라벨)를 지나가지 않게 한다.** 라벨을 경로에서 15px 이상 띄운다.
7. **SVG 글자 크기는 viewBox 배율을 생각한다.** 화면에서 실제로 22px 이상이 되게 한다. viewBox가 화면보다 크면 글자가 작아진다.
8. **본문이 넘치면 자막 띠 뒤로 숨는다.**
   - `preview`·`shots`가 `WARN … 본문 영역 밖`을 출력하면 글을 줄이거나 카드 여백과 글자 크기를 줄인다.
   - flex 안 요소는 줄어들며 넘침이 가려질 수 있으니 PNG도 눈으로 본다.
   - 고정 폭 SVG 상자 안 글자 넘침은 자동으로 잡히지 않는다. 4컷에서 직접 확인한다.

## 7. 레시피

| 보여 줄 것 | 쓰는 법 |
|---|---|
| 계속 흐르는 데이터(스트림, 구독, 센서 값) | 경로에 `a-flow` + `data-along` 점 3개, `data-loop`, 지연 0/0.6/1.2 |
| 요청 한 번, 응답 한 번 | 요청 점 `data-loop="999"`(delay a) → 응답 점 `data-loop="999"`(delay a+1.5) → 결과 라벨 `a-pop`(delay a+2.7) |
| 단계별 처리 흐름(파이프라인) | 상자 `a-pop`을 0.4초씩 늦게 + 연결선 `a-draw`(pathLength="1") + 문서 아이콘 `data-along` 한 번 |
| 값 비교 · 크기 | 막대 `a-grow-x`/`a-grow-y` + 숫자 `data-count-to`를 같은 지연으로 |
| 실패 · 거부 · 충돌 | 막힌 점(경로 중간에서 멈추는 짧은 경로) + 빨간 X `a-pop` + `a-shake` + `card warn` |
| 명령 입력과 결과 | 명령 줄 `data-typewriter` → 결과 상자 `a-fade`(타이핑이 끝난 뒤) |
| 큐 · 버퍼 · 재전송 · 관절 회전 · 곡선 | `window.ANIM` + `ANIM_UNTIL` |
| 체크리스트 진행 | 항목마다 체크 표시 `a-pop`을 나레이션 문장 시각에 맞춰 |
| 섹션 표지 | 카드 4개 `a-rise`, `--d`를 0.35초 간격으로 (examples/slides/s02.html) |
