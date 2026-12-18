/* 공용 슬라이드 스크립트: 단계 표시 + 시간축 제어(동적 시각화).
 *
 * 도구가 넣어 주는 값
 *   __STEP         지금 단계 번호
 *   __STEP_STARTS  {"1":0, "2":12.3, ...}  장면 안에서 각 단계가 시작되는 시각(초)
 *   __CAPTION, __TAG, __PROGRESS
 *
 * 시간 규칙: 모든 움직임은 "그 요소가 화면에 드러난 순간"부터 시간이 흐른다.
 *   - data-step="k" 요소(와 그 안의 요소)의 0초 = k단계가 시작된 순간
 *   - data-step이 없는 요소의 0초 = 장면이 시작된 순간
 * 도구는 window.__seek(T)로 장면 시각 T(초)의 화면을 만들고, window.__animEnd()로
 * "이 시각 뒤로는 화면이 더 변하지 않는다"는 장면 시각을 받는다(무한 반복이면 Infinity).
 */
(function () {
  var S = window.__STEP || 1;
  var STARTS = window.__STEP_STARTS || {};
  var stepKeys = Object.keys(STARTS).map(Number).sort(function (a, b) { return a - b; });

  /* ── 단계 표시 ── */
  document.querySelectorAll('[data-step]').forEach(function (el) {
    if (parseFloat(el.getAttribute('data-step')) > S) el.classList.add('step-hidden');
  });
  document.querySelectorAll('[data-focus]').forEach(function (el) {
    var ks = el.getAttribute('data-focus').split(',').map(Number);
    if (ks.indexOf(S) >= 0) el.classList.add('step-focus');
  });
  if (window.__CAPTION) {
    var c = document.createElement('div'); c.className = 'caption'; c.textContent = window.__CAPTION;
    document.body.appendChild(c);
  }
  if (window.__TAG) {
    var t = document.createElement('div'); t.className = 'topic-tag'; t.textContent = window.__TAG;
    document.body.appendChild(t);
  }
  if (window.__PROGRESS != null) {
    var p = document.createElement('div'); p.className = 'progress'; p.style.width = (window.__PROGRESS * 100) + '%';
    document.body.appendChild(p);
  }

  /* ── 시간 계산 ── */
  function stepStart(k) {            // k단계 요소가 드러나는 장면 시각
    for (var i = 0; i < stepKeys.length; i++) if (stepKeys[i] >= k - 1e-9) return STARTS[String(stepKeys[i])] != null ? STARTS[String(stepKeys[i])] : STARTS[stepKeys[i]];
    return Infinity;
  }
  function reveal(el) {              // 요소가 드러나는 장면 시각
    var s = el && el.closest ? el.closest('[data-step]') : null;
    return s ? stepStart(parseFloat(s.getAttribute('data-step'))) : 0;
  }
  function hidden(el) { return !!(el && el.closest && el.closest('.step-hidden')); }
  function num(el, name, d) { var v = el.getAttribute(name); return v == null || v === '' ? d : parseFloat(v); }
  function clamp(x, a, b) { return Math.max(a, Math.min(b, x)); }
  function ease(x) { x = clamp(x, 0, 1); return x * x * (3 - 2 * x); }
  function seg(t, t0, t1) { return ease((t - t0) / (t1 - t0)); }
  function lerp(a, b, x) { return a + (b - a) * x; }

  /* data-along="#pathId": 경로를 따라 움직이는 점(circle이면 cx·cy, 그 밖은 transform=translate) */
  var movers = [].slice.call(document.querySelectorAll('[data-along]')).map(function (el) {
    var path = document.querySelector(el.getAttribute('data-along'));
    return { el: el, path: path, len: path ? path.getTotalLength() : 0,
      dur: num(el, 'data-dur', 2), delay: num(el, 'data-delay', 0),
      loop: el.hasAttribute('data-loop'), pause: num(el, 'data-loop', 0) || 0,
      rev: el.hasAttribute('data-reverse'), R: reveal(el) };
  });
  /* data-count-to="98.7": 숫자가 올라가는 글자 */
  var counters = [].slice.call(document.querySelectorAll('[data-count-to]')).map(function (el) {
    return { el: el, from: num(el, 'data-from', 0), to: num(el, 'data-count-to', 0), dur: num(el, 'data-dur', 1.2),
      delay: num(el, 'data-delay', 0), dec: num(el, 'data-decimals', 0),
      pre: el.getAttribute('data-prefix') || '', suf: el.getAttribute('data-suffix') || '', R: reveal(el) };
  });
  /* data-typewriter: 글자가 한 자씩 써지는 효과 */
  var typers = [].slice.call(document.querySelectorAll('[data-typewriter]')).map(function (el) {
    return { el: el, text: el.textContent, dur: num(el, 'data-dur', 1.5), delay: num(el, 'data-delay', 0), R: reveal(el) };
  });

  var api = { step: S, stepStart: stepStart, reveal: reveal, clamp: clamp, ease: ease, seg: seg, lerp: lerp,
    local: function (x) { return api.T - (typeof x === 'number' ? stepStart(x) : reveal(x)); } };

  window.__seek = function (T) {
    api.T = T;
    api.t = T - stepStart(S);   // 지금 단계가 시작된 뒤 흐른 시간
    document.getAnimations().forEach(function (a) {
      var el = a.effect && a.effect.target;
      a.pause();
      a.currentTime = Math.max(0, T - reveal(el)) * 1000;
    });
    movers.forEach(function (m) {
      if (!m.path) return;
      var lt = T - m.R - m.delay, x, off = false;
      if (m.loop) {                  // 반복: 이동(dur) → 쉼(data-loop 값, 그동안 숨김) → 다시 처음부터
        var per = m.dur + m.pause, ph = lt % per;
        off = lt < 0 || ph > m.dur;
        x = off ? 0 : ph / m.dur;
      } else x = ease(clamp(lt / m.dur, 0, 1));
      if (m.rev) x = 1 - x;
      var pt = m.path.getPointAtLength(x * m.len);
      if (m.el.tagName.toLowerCase() === 'circle') { m.el.setAttribute('cx', pt.x); m.el.setAttribute('cy', pt.y); }
      else m.el.setAttribute('transform', 'translate(' + pt.x + ',' + pt.y + ')');
      m.el.style.opacity = off ? 0 : '';
    });
    counters.forEach(function (c) {
      var x = ease((T - c.R - c.delay) / c.dur);
      c.el.textContent = c.pre + lerp(c.from, c.to, x).toFixed(c.dec) + c.suf;
    });
    typers.forEach(function (w) {
      var x = clamp((T - w.R - w.delay) / w.dur, 0, 1);
      w.el.textContent = w.text.slice(0, Math.round(x * w.text.length));
    });
    if (typeof window.ANIM === 'function') window.ANIM(T, api);
  };

  window.__animEnd = function () {
    var end = 0;
    document.getAnimations().forEach(function (a) {
      var el = a.effect && a.effect.target;
      if (!el || hidden(el)) return;
      var e = a.effect.getComputedTiming().endTime;
      end = Math.max(end, reveal(el) + (e === Infinity ? Infinity : e / 1000));
    });
    movers.forEach(function (m) { if (!hidden(m.el)) end = Math.max(end, m.loop ? Infinity : m.R + m.delay + m.dur); });
    counters.forEach(function (c) { if (!hidden(c.el)) end = Math.max(end, c.R + c.delay + c.dur); });
    typers.forEach(function (w) { if (!hidden(w.el)) end = Math.max(end, w.R + w.delay + w.dur); });
    if (typeof window.ANIM === 'function') {
      var u = window.ANIM_UNTIL, v = Infinity;
      if (typeof u === 'number') v = u;
      else if (u && u[S] != null) v = u[S];
      end = Math.max(end, stepStart(S) + v);
    }
    return end;
  };

  window.__seek(window.__T || 0);
})();
