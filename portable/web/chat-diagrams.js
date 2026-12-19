/* Offline Chat diagram helpers: strict SVG sanitizer and Mermaid rendering.
   Loaded only by /chat.html. No network calls. */
(function (root) {
  const ALLOWED_TAGS = new Set([
    'svg', 'g', 'path', 'rect', 'circle', 'ellipse', 'line', 'polyline', 'polygon',
    'text', 'tspan', 'textpath', 'defs', 'marker', 'clippath', 'mask', 'pattern',
    'lineargradient', 'radialgradient', 'stop', 'symbol', 'use', 'title', 'desc',
    'style', 'a', 'filter', 'fegaussianblur', 'feoffset', 'feblend', 'fecolormatrix',
    'femerge', 'femergenode', 'feflood', 'fecomposite', 'femorphology', 'fetile',
    'image', 'switch', 'metadata'
  ]);
  const DROP_WITH_CONTENT = new Set([
    'script', 'iframe', 'object', 'embed', 'foreignobject', 'link', 'meta',
    'audio', 'video', 'canvas', 'math', 'form', 'input', 'button', 'textarea',
    'select', 'frame', 'frameset', 'applet', 'base', 'noscript'
  ]);
  const ALLOWED_ATTR = new Set([
    'id', 'class', 'style', 'transform', 'x', 'y', 'x1', 'y1', 'x2', 'y2', 'cx', 'cy',
    'r', 'rx', 'ry', 'dx', 'dy', 'width', 'height', 'viewbox', 'preserveaspectratio',
    'd', 'points', 'pathlength', 'fill', 'fill-opacity', 'fill-rule', 'stroke',
    'stroke-width', 'stroke-opacity', 'stroke-linecap', 'stroke-linejoin',
    'stroke-miterlimit', 'stroke-dasharray', 'stroke-dashoffset', 'opacity',
    'clip-path', 'clip-rule', 'mask', 'filter', 'marker-start', 'marker-mid',
    'marker-end', 'font-family', 'font-size', 'font-weight', 'font-style',
    'text-anchor', 'dominant-baseline', 'alignment-baseline', 'letter-spacing',
    'word-spacing', 'text-decoration', 'visibility', 'display', 'overflow',
    'color', 'stop-color', 'stop-opacity', 'offset', 'gradientunits',
    'gradienttransform', 'spreadmethod', 'fx', 'fy', 'patternunits',
    'patterncontentunits', 'patterntransform', 'markerunits', 'markerwidth',
    'markerheight', 'refx', 'refy', 'orient', 'clippathunits', 'maskunits',
    'maskcontentunits', 'filterunits', 'primitiveunits', 'stddeviation', 'in',
    'in2', 'result', 'values', 'type', 'mode', 'flood-color', 'flood-opacity',
    'operator', 'k1', 'k2', 'k3', 'k4', 'href', 'xlink:href', 'xmlns',
    'xmlns:xlink', 'xml:space', 'role', 'aria-label', 'aria-hidden',
    'focusable', 'tabindex', 'version', 'baseprofile', 'lang', 'direction',
    'unicode-bidi', 'writing-mode', 'paint-order', 'vector-effect',
    'shape-rendering', 'text-rendering', 'image-rendering', 'color-interpolation',
    'color-interpolation-filters', 'pointer-events', 'cursor'
  ]);
  const URL_ATTR = new Set(['href', 'xlink:href', 'src']);
  const MAX_SVG = 200000;

  function decodeEntities(s) {
    return String(s).replace(/&(#x?[0-9a-fA-F]+|[a-zA-Z][a-zA-Z0-9]+);?/g, (m, body) => {
      if (body[0] === '#') {
        const hex = body[1] === 'x' || body[1] === 'X';
        const n = parseInt(body.slice(hex ? 2 : 1), hex ? 16 : 10);
        if (!Number.isFinite(n) || n < 0 || n > 0x10ffff) return '';
        try { return String.fromCodePoint(n); } catch (e) { return ''; }
      }
      const named = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ' };
      return named[body.toLowerCase()] != null ? named[body.toLowerCase()] : m;
    });
  }

  function compactUrl(v) {
    return decodeEntities(v).replace(/[\u0000-\u001F\u007F\s]+/g, '').toLowerCase();
  }

  function safeFragment(v) {
    const s = compactUrl(v);
    return s === '' || s.charAt(0) === '#';
  }

  function sanitizeCss(css) {
    let s = String(css || '');
    s = s.replace(/\/\*[\s\S]*?\*\//g, '');
    s = s.replace(/@import\b[^;]*;?/gi, '');
    s = s.replace(/expression\s*\(/gi, 'invalid(');
    s = s.replace(/javascript\s*:/gi, '');
    s = s.replace(/vbscript\s*:/gi, '');
    s = s.replace(/-moz-binding\s*:/gi, '');
    s = s.replace(/behavior\s*:/gi, '');
    s = s.replace(/url\s*\(\s*(['"]?)([^'")]+)\1\s*\)/gi, (m, q, raw) => {
      const u = compactUrl(raw);
      if (u.charAt(0) === '#' && !/javascript:|vbscript:|data:|https?:/.test(u)) return 'url(' + q + raw.trim() + q + ')';
      return 'none';
    });
    if (/javascript:|vbscript:|data:|https?:|@import|expression\s*\(/i.test(compactUrl(s))) {
      s = s.replace(/url\s*\([^)]*\)/gi, 'none');
    }
    return s;
  }

  function parseAttrs(raw) {
    const attrs = [];
    const re = /([^\s=/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?/g;
    let m;
    while ((m = re.exec(raw))) {
      const name = m[1];
      const value = m[2] != null ? m[2] : m[3] != null ? m[3] : m[4] != null ? m[4] : '';
      attrs.push([name, value]);
    }
    return attrs;
  }

  function allowedAttr(name, value, tag) {
    const n = name.toLowerCase();
    if (!n || n.startsWith('on') || n.includes(':on') || n === 'src' || n === 'srcset' || n === 'formaction') return null;
    if (n.startsWith('xmlns')) {
      const v = compactUrl(value);
      if (v === 'http://www.w3.org/2000/svg' || v === 'http://www.w3.org/1999/xlink' || v === '') return [n === 'xmlns:xlink' ? 'xmlns:xlink' : name, value];
      return null;
    }
    if (!ALLOWED_ATTR.has(n) && !n.startsWith('aria-') && !n.startsWith('data-keep-')) return null;
    if (n.startsWith('data-')) return null;
    if (URL_ATTR.has(n)) {
      if (!safeFragment(value)) return null;
      return [name, value];
    }
    if (n === 'style') return [name, sanitizeCss(value)];
    if (n === 'clip-path' || n === 'mask' || n === 'filter' || n === 'marker-start' || n === 'marker-mid' || n === 'marker-end' || n === 'fill' || n === 'stroke') {
      const css = sanitizeCss(value);
      if (/url\s*\(/i.test(value) && /url\s*\(\s*['"]?\s*#/.test(css) === false && /url\s*\(/i.test(css)) return null;
      return [name, css];
    }
    if (tag === 'image' && (n === 'href' || n === 'xlink:href')) return null;
    return [name, value];
  }

  function findTagEnd(src, start) {
    let i = start, quote = null;
    while (i < src.length) {
      const c = src[i];
      if (quote) { if (c === quote) quote = null; }
      else if (c === '"' || c === "'") quote = c;
      else if (c === '>') return i;
      i++;
    }
    return -1;
  }

  function sanitizeSvg(markup) {
    let src = String(markup || '');
    if (!src || src.length > MAX_SVG) return null;
    src = src.replace(/^\uFEFF/, '').trim();
    src = src.replace(/^<\?xml[\s\S]*?\?>/i, '').trim();
    src = src.replace(/<!DOCTYPE[\s\S]*?>/i, '').trim();
    const open = src.search(/<svg[\s>]/i);
    const close = src.toLowerCase().lastIndexOf('</svg>');
    if (open < 0 || close < open) return null;
    src = src.slice(open, close + 6);

    let out = '', i = 0, depth = 0, skip = 0, skipTag = '';
    const stack = [];
    while (i < src.length) {
      if (src.startsWith('<!--', i)) {
        const end = src.indexOf('-->', i + 4);
        i = end < 0 ? src.length : end + 3;
        continue;
      }
      if (src.startsWith('<![CDATA[', i)) {
        const end = src.indexOf(']]>', i + 9);
        const text = src.slice(i + 9, end < 0 ? src.length : end);
        if (!skip && stack[stack.length - 1] === 'style') out += sanitizeCss(text);
        else if (!skip) out += text.replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
        i = end < 0 ? src.length : end + 3;
        continue;
      }
      if (src[i] !== '<') {
        const next = src.indexOf('<', i);
        const text = src.slice(i, next < 0 ? src.length : next);
        if (!skip) {
          if (stack[stack.length - 1] === 'style') out += sanitizeCss(text);
          else out += text.replace(/&/g, '&amp;').replace(/</g, '&lt;');
        }
        i = next < 0 ? src.length : next;
        continue;
      }
      const end = findTagEnd(src, i + 1);
      if (end < 0) break;
      let body = src.slice(i + 1, end).trim();
      i = end + 1;
      if (!body || body[0] === '!' || body[0] === '?') continue;
      const closing = body[0] === '/';
      if (closing) body = body.slice(1).trim();
      const self = !closing && /\/\s*$/.test(body);
      if (self) body = body.replace(/\/\s*$/, '').trim();
      const sp = body.search(/\s/);
      const rawName = (sp < 0 ? body : body.slice(0, sp)).replace(/[^a-zA-Z0-9:-]/g, '');
      const tag = rawName.toLowerCase().replace(/^.*:/, '');
      if (!tag) continue;

      if (skip) {
        if (!closing && !self && tag === skipTag) skip++;
        else if (closing && tag === skipTag) { skip--; if (!skip) skipTag = ''; }
        continue;
      }

      if (DROP_WITH_CONTENT.has(tag) || !ALLOWED_TAGS.has(tag)) {
        if (!closing && !self) { skip = 1; skipTag = tag; }
        continue;
      }

      if (closing) {
        if (stack.length && stack[stack.length - 1] === tag) {
          stack.pop();
          out += '</' + tag + '>';
          depth = Math.max(0, depth - 1);
        }
        continue;
      }

      if (tag === 'svg') depth++;
      if (depth > 8) { if (!self) { skip = 1; skipTag = tag; } continue; }

      const attrRaw = sp < 0 ? '' : body.slice(sp + 1);
      const kept = [];
      for (const [an, av] of parseAttrs(attrRaw)) {
        const ok = allowedAttr(an, av, tag);
        if (ok) kept.push(ok[0] + '="' + String(ok[1]).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;') + '"');
      }
      if (tag === 'svg' && !kept.some(a => /^viewBox=/i.test(a) || /^viewbox=/i.test(a))) {
        const w = (attrRaw.match(/\bwidth\s*=\s*["']?([\d.]+)/i) || [])[1];
        const h = (attrRaw.match(/\bheight\s*=\s*["']?([\d.]+)/i) || [])[1];
        if (w && h) kept.push('viewBox="0 0 ' + w + ' ' + h + '"');
      }
      out += '<' + tag + (kept.length ? ' ' + kept.join(' ') : '') + (self ? '/>' : '>');
      if (!self) stack.push(tag);
      else if (tag === 'svg') depth = Math.max(0, depth - 1);
    }
    while (stack.length) out += '</' + stack.pop() + '>';
    if (!/^<svg[\s>]/i.test(out) || !/<\/svg>$/i.test(out)) return null;
    if (/<script|foreignobject|javascript:|vbscript:|on[a-z]+\s*=/i.test(out)) return null;
    return out;
  }

  function looksLikeSvg(code) {
    const s = String(code || '');
    return /<svg[\s>]/i.test(s) && /<\/svg>/i.test(s);
  }

  function themeVariables() {
    const dark = typeof matchMedia === 'function' && matchMedia('(prefers-color-scheme: dark)').matches;
    if (dark) {
      return {
        darkMode: true,
        background: '#1e2421',
        primaryColor: '#28302c',
        primaryTextColor: '#e9ece8',
        primaryBorderColor: '#5fb487',
        secondaryColor: '#141816',
        tertiaryColor: '#1e2421',
        lineColor: '#5fb487',
        textColor: '#e9ece8',
        mainBkg: '#28302c',
        nodeBorder: '#5fb487',
        clusterBkg: '#141816',
        titleColor: '#e9ece8',
        edgeLabelBackground: '#1e2421',
        actorBkg: '#28302c',
        actorBorder: '#5fb487',
        actorTextColor: '#e9ece8',
        signalColor: '#e9ece8',
        labelBoxBkgColor: '#28302c',
        labelTextColor: '#e9ece8',
        noteBkgColor: '#3a2f14',
        noteTextColor: '#f3d68b'
      };
    }
    return {
      darkMode: false,
      background: '#ffffff',
      primaryColor: '#ece8de',
      primaryTextColor: '#1d2320',
      primaryBorderColor: '#2f6b4f',
      secondaryColor: '#f6f4ef',
      tertiaryColor: '#ffffff',
      lineColor: '#2f6b4f',
      textColor: '#1d2320',
      mainBkg: '#ece8de',
      nodeBorder: '#2f6b4f',
      clusterBkg: '#f6f4ef',
      titleColor: '#1d2320',
      edgeLabelBackground: '#ffffff',
      actorBkg: '#ece8de',
      actorBorder: '#2f6b4f',
      actorTextColor: '#1d2320',
      signalColor: '#1d2320',
      labelBoxBkgColor: '#ece8de',
      labelTextColor: '#1d2320',
      noteBkgColor: '#fff3d6',
      noteTextColor: '#6b4a00'
    };
  }

  let mermaidReady = null;
  function loadMermaid() {
    if (root.mermaid) return Promise.resolve(root.mermaid);
    if (mermaidReady) return mermaidReady;
    mermaidReady = new Promise((resolve, reject) => {
      const s = document.createElement('script');
      s.src = '/vendor/mermaid.min.js';
      s.onload = () => root.mermaid ? resolve(root.mermaid) : reject(new Error('Mermaid failed to load'));
      s.onerror = () => reject(new Error('Mermaid failed to load'));
      document.head.appendChild(s);
    });
    return mermaidReady;
  }

  let renderSeq = 0;
  async function renderMermaid(code) {
    const mermaid = await loadMermaid();
    mermaid.initialize({
      startOnLoad: false,
      securityLevel: 'strict',
      theme: 'base',
      htmlLabels: false,
      flowchart: { htmlLabels: false, curve: 'basis' },
      themeVariables: themeVariables()
    });
    const id = 'lanternMmd' + (++renderSeq);
    const result = await mermaid.render(id, String(code || ''));
    const svg = result && result.svg ? result.svg : String(result || '');
    const clean = sanitizeSvg(svg);
    if (!clean) throw new Error('Diagram SVG was empty');
    return clean;
  }

  root.LanternDiagrams = {
    sanitizeSvg,
    looksLikeSvg,
    sanitizeCss,
    renderMermaid,
    loadMermaid,
    themeVariables
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
