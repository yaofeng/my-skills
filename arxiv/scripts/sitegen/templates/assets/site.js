/* 双语论文阅读站 · 交互（无框架经典脚本——file:// 下 ES module 被 CORS 阻断） */
(function (global) {
  "use strict";

  var FONT_SCHEMES = {
    a: { label: "A · 宋韵书香", zh: "Songti SC", en: "Georgia", num: "Georgia" },
    b: { label: "B · 现代简明", zh: "PingFang SC", en: "Helvetica Neue", num: "Helvetica Neue" },
    c: { label: "C · Palatino 人文", zh: "Songti SC", en: "Palatino", num: "Palatino" },
    d: { label: "D · 楷体雅致", zh: "Kaiti SC", en: "Optima", num: "Optima" },
  };
  var DEFAULT_FONT = "b";
  var STORAGE_KEY = "site-font";
  var FIGWIN_KEY = "figwin-geom";

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function sortPapers(papers) {
    return papers.slice().sort(function (a, b) {
      if (!a.arxiv && !b.arxiv) return 0;
      if (!a.arxiv) return 1;
      if (!b.arxiv) return -1;
      return a.arxiv < b.arxiv ? 1 : -1;
    });
  }

  function filterPapers(papers, q, lang) {
    q = (q || "").trim().toLowerCase();
    return papers.filter(function (p) {
      if (lang === "bi" && p.lang !== "bi") return false;
      if (lang === "cn" && p.lang !== "zh") return false;
      if (!q) return true;
      return (p.zh + "\n" + p.en + "\n" + p.arxiv + "\n" + (p.abs || "")).toLowerCase().indexOf(q) !== -1;
    });
  }

  function highlight(text, q) {
    if (!q) return null;
    var i = text.toLowerCase().indexOf(q.toLowerCase());
    if (i < 0 || !q.length) return null;
    return [text.slice(0, i), text.slice(i, i + q.length), text.slice(i + q.length)];
  }

  function defaultFontSettings() {
    return { scheme: DEFAULT_FONT, size: 15, adv: { zh: "", en: "", num: "" } };
  }

  function loadFontSettings() {
    try {
      var raw = global.localStorage && global.localStorage.getItem(STORAGE_KEY);
      if (raw) {
        var s = JSON.parse(raw);
        if (s && FONT_SCHEMES[s.scheme]) return s;
      }
    } catch (e) {}
    return defaultFontSettings();
  }

  function applyFont(settings) {
    try {
      if (global.localStorage) global.localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
    } catch (e) {}
    if (typeof document === "undefined") return;
    var scheme = FONT_SCHEMES[settings.scheme] || FONT_SCHEMES[DEFAULT_FONT];
    var adv = settings.adv || {};
    var zh = adv.zh || scheme.zh;
    var en = adv.en || scheme.en;
    var num = adv.num || scheme.num;
    var root = document.documentElement;
    document.body.setAttribute("data-font", settings.scheme || DEFAULT_FONT);
    root.style.setProperty("--f-zh", "'" + zh + "', sans-serif");
    root.style.setProperty("--f-en", "'" + en + "', serif");
    root.style.setProperty("--f-num", "'" + num + "', serif");
    root.style.setProperty("--base-size", (settings.size || 15) + "px");
  }

  /* ==================== 阅读页 ==================== */

  function setLang(mode) {
    if (typeof document === "undefined") return mode;
    var body = document.body;
    ["lang-bi", "lang-zh", "lang-en"].forEach(function (c) {
      body.classList.remove(c);
    });
    body.classList.add("lang-" + mode);
    var seg = document.getElementById("langseg");
    if (seg) {
      Array.prototype.forEach.call(seg.querySelectorAll("[data-m]"), function (s) {
        s.classList.toggle("on", s.getAttribute("data-m") === mode);
      });
    }
    var tt = document.querySelector(".toc .tt");
    if (tt) tt.textContent = mode === "bi" ? "目录 · Contents" : mode === "zh" ? "目录" : "Contents";
    return mode;
  }

  /* —— 悬浮图窗：单实例、驻留、拖动、缩放、记忆 —— */
  var fwState = { el: null, dragging: false, dx: 0, dy: 0 };

  function clamp(v, lo, hi) {
    return Math.min(Math.max(v, lo), hi);
  }

  function ensureFigWin() {
    if (fwState.el) return fwState.el;
    var el = document.createElement("div");
    el.className = "floatwin";
    el.innerHTML =
      '<div class="fw-head"><span class="fw-title"></span>' +
      '<span class="close" title="关闭 (Esc)">×</span></div>' +
      '<div class="fw-body"><img alt=""><div class="fw-text"></div></div>';
    document.body.appendChild(el);
    fwState.el = el;
    el.querySelector(".close").addEventListener("click", function (e) {
      e.stopPropagation();
      closeFigWin();
    });
    // 文本模式里的引用/图片链接一律不跳转
    el.addEventListener("click", function (e) {
      var a = e.target.closest && e.target.closest("a");
      if (a) e.preventDefault();
    });
    var head = el.querySelector(".fw-head");
    head.addEventListener("mousedown", function (e) {
      if (e.target.classList.contains("close")) return;
      var r = el.getBoundingClientRect();
      fwState.dragging = true;
      fwState.dx = e.clientX - r.left;
      fwState.dy = e.clientY - r.top;
      el.style.right = "auto";
      e.preventDefault();
    });
    document.addEventListener("mousemove", function (e) {
      if (!fwState.dragging) return;
      var w = el.getBoundingClientRect().width;
      el.style.left = clamp(e.clientX - fwState.dx, 4, window.innerWidth - 60) + "px";
      el.style.top = clamp(e.clientY - fwState.dy, 4, window.innerHeight - 40) + "px";
    });
    document.addEventListener("mouseup", function () {
      if (fwState.dragging) {
        fwState.dragging = false;
        saveFigGeom();
      }
    });
    // CSS resize 拖拽结束后记忆
    el.addEventListener("mouseup", saveFigGeom);
    return el;
  }

  function saveFigGeom() {
    var el = fwState.el;
    if (!el || !el.classList.contains("open")) return;
    var r = el.getBoundingClientRect();
    try {
      if (global.localStorage)
        global.localStorage.setItem(
          FIGWIN_KEY,
          JSON.stringify({ left: r.left, top: r.top, w: r.width, h: r.height })
        );
    } catch (e) {}
  }

  function openFigWin(src, title) {
    if (typeof document === "undefined") return;
    var el = ensureFigWin();
    // 标题允许带结构（图注 zen/zh 两行）；调用方内容来自本站生成 DOM
    el.querySelector(".fw-title").innerHTML = title || "";
    var img = el.querySelector(".fw-body img");
    img.style.display = "";
    el.querySelector(".fw-text").style.display = "none";
    if (!el.classList.contains("open")) {
      el.classList.add("open");
      el.style.right = "24px";
      el.style.top = "72px";
      el.style.left = "auto";
    }
    img.src = src;
    // 弹出尺寸按原图自然大小计算：等比缩放至视口可容纳范围，不恢复旧尺寸
    var fit = function () {
      var nw = img.naturalWidth, nh = img.naturalHeight;
      if (!nw || !nh) return;
      var chromeW = 26; // fw-body 左右 padding（约）
      var chromeH = (el.querySelector(".fw-head").offsetHeight || 36) + 26; // 标题栏 + 上下 padding
      var maxW = Math.max(220, Math.min(global.innerWidth - 60, 1280)) - chromeW;
      var maxH = Math.max(140, Math.round(global.innerHeight * 0.84)) - chromeH;
      var s = Math.min(1, maxW / nw, maxH / nh);
      el.style.width = Math.round(nw * s) + chromeW + "px";
      el.style.height = Math.round(nh * s) + chromeH + "px";
    };
    if (img.complete && img.naturalWidth) fit();
    else img.onload = fit;
  }

  /* 文本模式：原文/译文查看复用同一悬浮窗（可拖动/缩放/驻留屏幕） */
  function openTextWin(html, title) {
    if (typeof document === "undefined") return;
    var el = ensureFigWin();
    el.querySelector(".fw-title").textContent = title || "";
    el.querySelector(".fw-body img").style.display = "none";
    var tx = el.querySelector(".fw-text");
    tx.style.display = "block";
    tx.innerHTML = html;
    if (!el.classList.contains("open")) {
      el.classList.add("open");
    }
    // 弹出时重算尺寸：宽度 = 当前正文列宽，高度 = 完整显示内容（不滚动），不超过视口
    var probe = document.querySelector("#article .pair") || document.querySelector("#article");
    var aw = probe ? probe.clientWidth : 480;
    el.style.width = Math.round(aw) + "px";
    el.style.right = "auto";
    el.style.left = Math.round(probe.getBoundingClientRect().left) + "px";
    el.style.height = "auto";
    var need = el.offsetHeight + 2;
    var maxH = Math.round(global.innerHeight * 0.82);
    el.style.height = Math.round(Math.min(need, maxH)) + "px";
    // 位置兜底：不越出视口
    var r = el.getBoundingClientRect();
    el.style.top = clamp(r.top, 8, Math.max(8, global.innerHeight - 60)) + "px";
    if (r.left + r.width > global.innerWidth - 8) {
      el.style.left = Math.max(8, global.innerWidth - r.width - 8) + "px";
    }
  }

  function closeFigWin() {
    if (fwState.el) fwState.el.classList.remove("open");
  }

  /* ==================== DOM 装配 ==================== */

  function wireReader() {
    var seg = document.getElementById("langseg");
    if (seg && !seg.classList.contains("disabled")) {
      seg.addEventListener("click", function (e) {
        var m = e.target.getAttribute && e.target.getAttribute("data-m");
        if (m) setLang(m);
      });
    }
    var btn = document.getElementById("btnfont");
    var panel = document.getElementById("fontpanel");
    if (btn && panel) {
      btn.addEventListener("click", function () {
        panel.classList.toggle("open");
      });
      var settings = loadFontSettings();
      function syncPanel() {
        Array.prototype.forEach.call(panel.querySelectorAll("[data-f]"), function (b) {
          b.classList.toggle("on", b.getAttribute("data-f") === settings.scheme);
        });
        var slider = panel.querySelector("#fsize");
        slider.value = settings.size;
        panel.querySelector("#fsizeval").textContent = settings.size + "px";
        panel.querySelector("#fszh").value = (settings.adv && settings.adv.zh) || "";
        panel.querySelector("#fsen").value = (settings.adv && settings.adv.en) || "";
        panel.querySelector("#fsnum").value = (settings.adv && settings.adv.num) || "";
      }
      applyFont(settings);
      syncPanel();
      panel.addEventListener("click", function (e) {
        var b = e.target.closest && e.target.closest("[data-f]");
        if (b) {
          settings.scheme = b.getAttribute("data-f");
          applyFont(settings);
          syncPanel();
        }
      });
      panel.addEventListener("input", function (e) {
        if (e.target.id === "fsize") {
          settings.size = parseInt(e.target.value, 10);
          panel.querySelector("#fsizeval").textContent = settings.size + "px";
          applyFont(settings);
        }
      });
      panel.addEventListener("change", function (e) {
        if (/^fs(zh|en|num)$/.test(e.target.id)) {
          settings.adv = settings.adv || {};
          settings.adv[e.target.id.slice(2)] = e.target.value;
          applyFont(settings);
        }
      });
    }
    // 图片点击 → 悬浮图窗
    var article = document.getElementById("article");
    if (article) {
      article.addEventListener("click", function (e) {
        var img = e.target.closest && e.target.closest("figure.paperfig img, .imgzoom");
        if (img && img.tagName === "IMG") {
          var cap = img.closest("figure");
          var capText = cap ? cap.querySelector("figcaption") : null;
          // 图注以 HTML 传入，保留 zen/zh 结构（浮窗标题中英文各占一行）
          openFigWin(img.src, capText ? capText.innerHTML : "插图");
        }
      });
    }
    // Esc：关面板/图窗
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") {
        if (panel && panel.classList.contains("open")) panel.classList.remove("open");
        closeFigWin();
      }
    });
    // 目录滚动跟随
    var toc = document.getElementById("toc");
    // 目录浮层化：固定 180px 占位槽 + 目录本体悬浮展开（展宽只改 width，正文零重排）
    if (toc && toc.parentNode) {
      var tocSlot = document.createElement("div");
      tocSlot.className = "toc-slot";
      toc.parentNode.insertBefore(tocSlot, toc);
      tocSlot.appendChild(toc);
    }
    if (toc && "IntersectionObserver" in window) {
      var links = {};
      Array.prototype.forEach.call(toc.querySelectorAll('a[href^="#sec-"]'), function (a) {
        links[a.getAttribute("href").slice(1)] = a;
      });
      var io = new IntersectionObserver(
        function (entries) {
          entries.forEach(function (en) {
            if (en.isIntersecting) {
              Array.prototype.forEach.call(toc.querySelectorAll("a"), function (a) {
                a.classList.remove("cur");
              });
              var a = links[en.target.id];
              if (a) a.classList.add("cur");
            }
          });
        },
        { rootMargin: "0px 0px -70% 0px" }
      );
      Array.prototype.forEach.call(document.querySelectorAll('#article [id^="sec-"]'), function (h) {
        io.observe(h);
      });
    }
    // 目录悬浮展宽：平时单行省略号，悬浮时整块展开到能完整显示最长标题
    if (toc) {
      var TOC_BASE = 180;
      function tocNeededWidth() {
        var need = 0;
        Array.prototype.forEach.call(toc.querySelectorAll("a"), function (a) {
          // 整行测量（英文模式下序号+标题合并为一行，逐行子元素量不出合并宽）
          var w = Math.max(a.scrollWidth, a.clientWidth);
          Array.prototype.forEach.call(a.querySelectorAll(".tzrow, .ten"), function (row) {
            var rw = row.scrollWidth || 0;
            if (row.classList.contains("ten")) rw += 24; // .ten 的 margin-left
            if (rw > w) w = rw;
          });
          var cs = global.getComputedStyle(a);
          need = Math.max(need, w + parseFloat(cs.paddingLeft) + parseFloat(cs.paddingRight));
        });
        var ocs = global.getComputedStyle(toc);
        var sbw = toc.offsetWidth - toc.clientWidth; // 竖向滚动条占位补偿
        return Math.ceil(need + parseFloat(ocs.paddingLeft) + parseFloat(ocs.paddingRight) + sbw);
      }
      toc.addEventListener("mouseenter", function () {
        var cap = Math.round(Math.min(global.innerWidth * 0.55, 520));
        var w = Math.min(tocNeededWidth(), cap);
        if (w > TOC_BASE) {
          // 浮层展宽：仅改 width（占位槽固定 180px），悬浮在正文之上
          toc.style.width = w + "px";
          toc.style.zIndex = "50";
        }
      });
      toc.addEventListener("mouseleave", function () {
        toc.style.width = "";
        toc.style.zIndex = "";
      });
      // 目录点击平滑滚动到对应章节（scroll-margin-top 预留 sticky 顶栏高度）
      toc.addEventListener("click", function (e) {
        var a = e.target.closest && e.target.closest('a[href^="#sec-"]');
        if (!a) return;
        var target = document.getElementById(a.getAttribute("href").slice(1));
        if (!target) return;
        e.preventDefault();
        target.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    }
    // 段落原文/译查看：单语模式下段尾内联小标签，点击复用图片悬浮窗显示另一种语言
    if (article) {
      function appendPeek(container) {
        var host = container;
        var isBlock =
          container.classList.contains("enz") ||
          (container.classList.contains("zhblock") &&
            container.firstElementChild &&
            /^(DIV|UL|OL)$/.test(container.firstElementChild.tagName));
        if (isBlock) {
          // 块级容器：标签放进最后一项的行内末尾，避免独占一行
          var items = container.querySelectorAll("li, p");
          if (items.length) host = items[items.length - 1];
        }
        if (host.querySelector(".peekbtn")) return;
        var b = document.createElement("button");
        b.className = "peekbtn";
        b.setAttribute("aria-label", "显示另一种语言");
        host.appendChild(b);
      }
      Array.prototype.forEach.call(article.querySelectorAll(".pair"), function (pair) {
        Array.prototype.forEach.call(
          pair.querySelectorAll(":scope > .enp, :scope > .zhblock, :scope > .enz"),
          appendPeek
        );
      });
      article.addEventListener("click", function (e) {
        var b = e.target.closest && e.target.closest(".peekbtn");
        if (!b) return;
        e.preventDefault();
        var pair = b.closest(".pair");
        var zhMode = document.body.classList.contains("lang-zh");
        var src = pair.querySelector(zhMode ? ".enp, .enz" : ".zhblock");
        if (!src) return;
        var clone = src.cloneNode(true); // 复制时剔除段内 peek 标签自身
        var junk = clone.querySelector(".peekbtn");
        if (junk) junk.parentNode.removeChild(junk);
        openTextWin(clone.innerHTML, zhMode ? "原文" : "译文");
      });
    }
  }

  /* ==================== 书架页 ==================== */

  function wireShelf() {
    var shelf = document.getElementById("shelf");
    var dataEl = document.getElementById("paper-data");
    if (!shelf || !dataEl) return;
    var papers = [];
    try {
      papers = JSON.parse(dataEl.textContent.replace(/<\\\//g, "</")).papers || [];
    } catch (e) {
      papers = [];
    }
    var q = document.getElementById("q");
    var count = document.getElementById("count");
    var empty = document.getElementById("empty");
    var lang = "all";

    function cardTitle(el, text, query) {
      var parts = highlight(text, query);
      el.textContent = text;
      if (parts) {
        el.innerHTML = esc(parts[0]) + "<mark>" + esc(parts[1]) + "</mark>" + esc(parts[2]);
      }
    }

    function render() {
      var query = q.value.trim();
      var visible = filterPapers(papers, query, lang);
      Array.prototype.forEach.call(shelf.querySelectorAll(".book"), function (el) {
        var id = el.getAttribute("data-id");
        var p = null;
        for (var i = 0; i < papers.length; i++)
          if (papers[i].id === id) {
            p = papers[i];
            break;
          }
        var show = visible.indexOf(p) !== -1 || p === null;
        el.style.display = show ? "" : "none";
        if (show && p) {
          var zh = el.querySelector(".t .zh");
          if (zh) cardTitle(zh, p.zh, query);
          var idEl = el.querySelector(".f .id");
          if (idEl) cardTitle(idEl, p.arxiv || "预印本", query);
        }
      });
      var n = shelf.querySelectorAll('.book:not([style*="none"])').length;
      if (count)
        count.textContent =
          n + " 本" + (query ? " · 关键词「" + query + "」" : "") + (lang !== "all" ? " · " + (lang === "bi" ? "双语" : "仅中文") : "");
      if (empty) empty.style.display = n ? "none" : "block";
    }

    if (q) {
      q.addEventListener("input", render);
      document.addEventListener("keydown", function (e) {
        if (e.key === "/" && document.activeElement !== q) {
          e.preventDefault();
          q.focus();
        } else if (e.key === "Escape" && document.activeElement === q) {
          q.value = "";
          render();
        }
      });
    }
    var chips = document.getElementById("langchips");
    if (chips) {
      chips.addEventListener("click", function (e) {
        var c = e.target.closest && e.target.closest(".chip");
        if (!c) return;
        lang = c.getAttribute("data-lang");
        Array.prototype.forEach.call(chips.querySelectorAll(".chip"), function (x) {
          x.classList.toggle("on", x === c);
        });
        render();
      });
    }
    // 悬浮放大的 transform-origin 边缘自适应
    shelf.addEventListener(
      "mouseenter",
      function (e) {
        var el = e.target.closest && e.target.closest(".book");
        if (!el) return;
        var SCALE = 1.4,
          MARGIN = 12;
        var r = el.getBoundingClientRect(),
          vw = window.innerWidth,
          vh = window.innerHeight;
        var sw = r.width * SCALE,
          sh = r.height * SCALE;
        var cx = r.left + r.width / 2,
          cy = r.top + r.height / 2;
        var ox = "50%",
          oy = "50%";
        if (cx - sw / 2 < MARGIN) ox = "0%";
        else if (cx + sw / 2 > vw - MARGIN) ox = "100%";
        if (cy - sh / 2 < MARGIN) oy = "0%";
        else if (cy + sh / 2 > vh - MARGIN) oy = "100%";
        el.style.transformOrigin = ox + " " + oy;
      },
      true
    );
    render();
  }

  function wire() {
    if (typeof document === "undefined") return;
    var boot = function () {
      applyFont(loadFontSettings());
      wireShelf();
      wireReader();
    };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
    else boot();
  }
  wire();

  global.SiteUtil = {
    FONT_SCHEMES: FONT_SCHEMES,
    DEFAULT_FONT: DEFAULT_FONT,
    STORAGE_KEY: STORAGE_KEY,
    FIGWIN_KEY: FIGWIN_KEY,
    sortPapers: sortPapers,
    filterPapers: filterPapers,
    highlight: highlight,
    applyFont: applyFont,
    loadFontSettings: loadFontSettings,
    setLang: setLang,
    openFigWin: openFigWin,
    closeFigWin: closeFigWin,
    esc: esc,
  };
})(typeof window !== "undefined" ? window : globalThis);
