// MATH of the preview at the space bar: the everyday part of LaTeX's math, and \ce{...} of mhchem, as MathML, which the browser draws by itself. A command that is not
// here makes the whole formula null, and the preview shows its source: a formula is never shown half. Strings in, strings out; no page.
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.PreviewMath = factory();
})(typeof window === "undefined" ? globalThis : window, function () {
  "use strict";
  const esc = s => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  const words = s => Object.fromEntries(s.trim().split(/\s+/).map(p => { const at = p.indexOf(":"); return [p.slice(0, at), p.slice(at + 1)]; }));

  const LETTERS = words(`alpha:α beta:β gamma:γ delta:δ epsilon:ϵ varepsilon:ε zeta:ζ eta:η theta:θ vartheta:ϑ iota:ι kappa:κ lambda:λ mu:μ nu:ν xi:ξ pi:π varpi:ϖ rho:ρ varrho:ϱ sigma:σ
    varsigma:ς tau:τ upsilon:υ phi:ϕ varphi:φ chi:χ psi:ψ omega:ω hbar:ℏ ell:ℓ imath:ı jmath:ȷ`);
  const UPRIGHT = words(`Gamma:Γ Delta:Δ Theta:Θ Lambda:Λ Xi:Ξ Pi:Π Sigma:Σ Upsilon:Υ Phi:Φ Psi:Ψ Omega:Ω infty:∞ partial:∂ nabla:∇ emptyset:∅ varnothing:∅ Re:ℜ Im:ℑ aleph:ℵ angle:∠
    degree:° circ:∘ prime:′ top:⊤ bot:⊥ ldots:… dots:… cdots:⋯ vdots:⋮ ddots:⋱ dotsc:… dotsb:⋯ AA:Å`);
  const SIGNS = words(`pm:± mp:∓ times:× cdot:⋅ div:÷ ast:∗ star:⋆ bullet:∙ oplus:⊕ ominus:⊖ otimes:⊗ odot:⊙ cap:∩ cup:∪ setminus:∖ wedge:∧ vee:∨ land:∧ lor:∨ neg:¬ lnot:¬ le:≤ leq:≤ ge:≥ geq:≥ ll:≪ gg:≫
    leqslant:⩽ geqslant:⩾ ne:≠ neq:≠ equiv:≡ approx:≈ sim:∼ simeq:≃ cong:≅ propto:∝ in:∈ notin:∉ ni:∋ subset:⊂ subseteq:⊆ supset:⊃ supseteq:⊇ forall:∀ exists:∃ perp:⊥ parallel:∥ mid:∣ to:→ rightarrow:→ leftarrow:←
    gets:← leftrightarrow:↔ Rightarrow:⇒ Leftarrow:⇐ Leftrightarrow:⇔ implies:⟹ iff:⟺ longrightarrow:⟶ longleftarrow:⟵ mapsto:↦ uparrow:↑ downarrow:↓ rightleftharpoons:⇌ therefore:∴ because:∵ colon::
    lt:< gt:> doteq:≐ asymp:≍ prec:≺ succ:≻ vdash:⊢ models:⊨`);
  const BIG = words("sum:∑ prod:∏ coprod:∐ bigcup:⋃ bigcap:⋂ bigoplus:⨁ bigotimes:⨂");
  const INTEGRALS = words("int:∫ iint:∬ iiint:∭ oint:∮");
  const FUNCTIONS = new Set("sin cos tan cot sec csc arcsin arccos arctan sinh cosh tanh coth log ln lg exp det dim ker deg arg hom gcd".split(" "));
  const LIMITS = new Set("lim max min sup inf limsup liminf argmax argmin".split(" "));
  const FENCES = words("langle:⟨ rangle:⟩ lfloor:⌊ rfloor:⌋ lceil:⌈ rceil:⌉ lvert:| rvert:| lVert:‖ rVert:‖ vert:| Vert:‖ |:‖ {:{ }:} lbrace:{ rbrace:} lbrack:[ rbrack:]");
  const SPACES = { ",": ".167em", ":": ".222em", ">": ".222em", ";": ".278em", " ": ".333em", "!": "-.167em", quad: "1em", qquad: "2em", enspace: ".5em", thinspace: ".167em" };
  const ACCENTS = words("hat:^ widehat:^ bar:¯ overline:¯ vec:→ overrightarrow:→ dot:˙ ddot:¨ tilde:~ widetilde:~ check:ˇ breve:˘ overbrace:⏞");
  const UNDER = words("underline:_ underbrace:⏟");
  // the alphabets: where Unicode has A, a and 0 of each; the letters that stand elsewhere
  const FACES = { mathbf: [0x1D400, 0x1D41A, 0x1D7CE], bm: [0x1D468, 0x1D482, 0x1D7CE], boldsymbol: [0x1D468, 0x1D482, 0x1D7CE], mathbb: [0x1D538, 0x1D552, 0x1D7D8], mathcal: [0x1D49C, 0x1D4B6], mathscr: [0x1D49C, 0x1D4B6], mathfrak: [0x1D504, 0x1D51E], mathsf: [0x1D5A0, 0x1D5BA, 0x1D7E2], mathtt: [0x1D670, 0x1D68A, 0x1D7F6] };
  const ELSEWHERE = { mathbb: words("C:ℂ H:ℍ N:ℕ P:ℙ Q:ℚ R:ℝ Z:ℤ"), mathcal: words("B:ℬ E:ℰ F:ℱ H:ℋ I:ℐ L:ℒ M:ℳ R:ℛ e:ℯ g:ℊ o:ℴ"), mathfrak: words("C:ℭ H:ℌ I:ℑ R:ℜ Z:ℨ") };
  ELSEWHERE.mathscr = ELSEWHERE.mathcal;
  const face = (name, text) => [...text].map(c => {
    if ((ELSEWHERE[name] || {})[c]) return ELSEWHERE[name][c];
    const [A, a, zero] = FACES[name], code = c.charCodeAt(0);
    if (/[A-Z]/.test(c)) return String.fromCodePoint(A + code - 65);
    if (/[a-z]/.test(c)) return String.fromCodePoint(a + code - 97);
    return /[0-9]/.test(c) && zero ? String.fromCodePoint(zero + code - 48) : c;
  }).join("");
  const TABLES = { matrix: ["", ""], pmatrix: ["(", ")"], bmatrix: ["[", "]"], Bmatrix: ["{", "}"], vmatrix: ["|", "|"], Vmatrix: ["‖", "‖"], smallmatrix: ["", ""], cases: ["{", ""], array: ["", ""],
    aligned: ["", ""], align: ["", ""], alignat: ["", ""], split: ["", ""], gathered: ["", ""], gather: ["", ""], multline: ["", ""], equation: ["", ""], eqnarray: ["", ""] };

  class Unknown extends Error {}
  const row = items => items.length === 1 ? items[0] : `<mrow>${items.join("")}</mrow>`;
  const mo = (c, more = "") => `<mo${more}>${esc(c)}</mo>`;
  const mi = c => `<mi>${esc(c)}</mi>`;
  const plain = c => `<mi mathvariant="normal">${esc(c)}</mi>`;
  const mtext = t => `<mtext>${esc(t.replace(/^ | $/g, "\u00a0"))}</mtext>`;
  const space = w => `<mspace width="${w}"></mspace>`;

  /** The arguments and tokens of one formula, read from left to right. */
  class Reader {
    constructor(text, display) { this.s = text; this.at = 0; this.display = display; }
    skip() { while (/\s/.test(this.s[this.at] || "")) this.at++; }
    peek() { this.skip(); return this.s[this.at]; }
    command() {                                                     // the name after a backslash
      const m = /^\\([A-Za-z]+\*?|[^])/.exec(this.s.slice(this.at));
      if (!m) throw new Unknown("\\");
      this.at += m[0].length; return m[1];
    }
    raw() {                                                         // {...} as it stands
      this.skip();
      if (this.s[this.at] !== "{") { if (this.at >= this.s.length) throw new Unknown("{"); return this.s[this.at] === "\\" ? "\\" + this.command() : this.s[this.at++]; }
      let depth = 0;
      for (let i = this.at; i < this.s.length; i++) {
        if (this.s[i] === "\\") i++;
        else if (this.s[i] === "{") depth++;
        else if (this.s[i] === "}" && !--depth) { const inner = this.s.slice(this.at + 1, i); this.at = i + 1; return inner; }
      }
      throw new Unknown("}");
    }
    option() { if (this.peek() !== "[") return null; const end = this.s.indexOf("]", this.at); if (end < 0) throw new Unknown("["); const o = this.s.slice(this.at + 1, end); this.at = end + 1; return o; }
    arg() {                                                         // {...}, one character, or a command with what it takes: k_\text{B}
      if (this.peek() !== "\\") return inner(this.raw(), this.display);
      const out = [], base = this.atom(out); return row([...out, base ? base.html : ""]);
    }
    delimiter() {
      this.skip(); let c = this.s[this.at];
      if (c === "\\") { c = this.command(); if (!(c in FENCES)) throw new Unknown(c); return FENCES[c]; }
      this.at++; if (!c || !"()[]|/.<>".includes(c)) throw new Unknown("delimiter");
      return c === "." ? "" : c === "<" ? "⟨" : c === ">" ? "⟩" : c;
    }
    /** Items up to the end, or to \right, & or \\ of a table (left for the caller). */
    list(stop) {
      const out = [];
      for (;;) {
        const c = this.peek();
        if (c === undefined || (stop && stop(this))) return out;
        const base = this.atom(out);
        if (base === null) continue;
        out.push(this.scripts(base));
        if (base.gap && /^\s*(?:[A-Za-z0-9{]|\\(?![,:;!]|left|big|Big|[}\])]))/.test(this.s.slice(this.at))) out.push(space(".167em"));      // ln k, but ln(k)
      }
    }
    scripts(base) {
      let sub = null, sup = "", { html, limits } = base;
      for (;;) {
        const c = this.peek();
        if (c === "\\" && /^\\(no)?limits(?![A-Za-z])/.test(this.s.slice(this.at))) { limits = this.command() === "limits"; continue; }
        if (c === "_" && sub === null) { this.at++; sub = this.arg(); } else if (c === "^") { this.at++; sup += this.arg(); } else if (c === "'") { this.at++; sup += mo("′"); } else break;
      }
      sup = sup && `<mrow>${sup}</mrow>`;
      const under = limits && this.display, tag = under ? ["munder", "mover", "munderover"] : ["msub", "msup", "msubsup"];
      if (sub !== null && sup) return `<${tag[2]}>${html}${sub}${sup}</${tag[2]}>`;
      if (sub !== null) return `<${tag[0]}>${html}${sub}</${tag[0]}>`;
      return sup ? `<${tag[1]}>${html}${sup}</${tag[1]}>` : html;
    }
    atom(out) {
      const c = this.s[this.at];
      if (c === "\\") return this.named(this.command(), out);
      if (c === "{") return { html: this.arg() };
      if (c === "}" || c === "&" || c === "#" || c === "$" || c === "%") throw new Unknown(c);
      if (c === "^" || c === "_") return { html: "<mrow></mrow>" };
      const number = /^[0-9]+(?:(?:\.|\{,\})[0-9]+)*|^\.[0-9]+/.exec(this.s.slice(this.at));
      if (number) { this.at += number[0].length; return { html: `<mn>${number[0].replace(/\{,\}/g, ",")}</mn>` }; }
      const char = String.fromCodePoint(this.s.codePointAt(this.at)); this.at += char.length;
      if (char === "~") { out.push(space(".333em")); return null; }
      if (/\p{L}/u.test(char)) return { html: mi(char) };
      if ("()[]|".includes(char)) return { html: mo(char, ' stretchy="false"') };
      if (char === "/") return { html: mo(char, ' lspace="0" rspace="0"') };
      const last = out[out.length - 1], sign = "+-".includes(char) && (!last || (/^<mo/.test(last) && !/>[)\]|]<\/mo>$/.test(last)));      // a sign, not a sum: "= -x"
      return { html: mo(char === "-" ? "−" : char === "*" ? "∗" : char, sign ? ' form="prefix"' : "") };
    }
    named(name, out) {
      const one = html => ({ html });
      if (name in LETTERS) return one(mi(LETTERS[name]));
      if (name in UPRIGHT) return one(plain(UPRIGHT[name]));
      if (name in SIGNS) return one(mo(SIGNS[name]));
      if (name in BIG) return { html: mo(BIG[name]), limits: true };
      if (name in INTEGRALS) return one(mo(INTEGRALS[name]));
      if (FUNCTIONS.has(name)) return { html: `<mi>${name}</mi>`, gap: true };
      if (LIMITS.has(name)) return { html: mo(name.replace(/^(lim|arg)(sup|inf|max|min)$/, "$1 $2"), ' form="prefix"'), limits: true };
      if (name in SPACES) { out.push(space(SPACES[name])); return null; }
      if (name in FENCES) return one(mo(FENCES[name], ' stretchy="false"'));
      if ("%$#&_".includes(name)) return one(mo(name));
      if (name in ACCENTS) return { html: `<mover accent="true">${this.arg()}${mo(ACCENTS[name], /^(wide|over)/.test(name) ? "" : ' stretchy="false"')}</mover>`, limits: name === "overbrace" };
      if (name in UNDER) return { html: `<munder>${this.arg()}${mo(UNDER[name])}</munder>`, limits: name === "underbrace" };
      if (name in FACES) { const t = this.raw(); return /^[A-Za-z0-9 ]+$/.test(t) ? one(`<mi mathvariant="normal">${face(name, t.replace(/ /g, ""))}</mi>`) : one(inner(t, this.display)); }
      switch (name) {
        case "frac": case "dfrac": case "tfrac": case "cfrac": { const a = this.arg(), b = this.arg(); return one(`<mfrac${name === "dfrac" || name === "tfrac" ? ` displaystyle="${name === "dfrac"}"` : ""}>${a}${b}</mfrac>`); }
        case "binom": { const a = this.arg(), b = this.arg(); return one(`<mrow>${mo("(")}<mfrac linethickness="0">${a}${b}</mfrac>${mo(")")}</mrow>`); }
        case "sqrt": { const n = this.option(), a = this.arg(); return one(n === null ? `<msqrt>${a}</msqrt>` : `<mroot>${a}${inner(n, false)}</mroot>`); }
        case "text": case "textrm": case "textnormal": case "mbox": return one(mtext(this.words()));
        case "textbf": return one(`<mtext class="b">${esc(this.words())}</mtext>`);
        case "textit": return one(`<mtext class="i">${esc(this.words())}</mtext>`);
        case "mathrm": case "operatorname": case "operatorname*": case "mathit": { const t = this.raw(); return /^[A-Za-z0-9 ,.\-]+$/.test(t) ? { html: name === "mathit" ? mi(t) : plain(t), limits: name === "operatorname*" } : one(inner(t, this.display)); }
        case "overset": case "stackrel": { const over = this.arg(), a = this.arg(); return one(`<mover>${a}${over}</mover>`); }
        case "underset": { const under = this.arg(), a = this.arg(); return one(`<munder>${a}${under}</munder>`); }
        case "xrightarrow": case "xleftarrow": { const below = this.option(), above = this.arg(), a = mo(name === "xrightarrow" ? "→" : "←", ' stretchy="true"'); return one(below === null ? `<mover>${a}${above}</mover>` : `<munderover>${a}${inner(below, false)}${above}</munderover>`); }
        case "left": {
          const open = this.delimiter(), parts = [open ? mo(open, ' fence="true" stretchy="true"') : ""], end = r => /^\\(right|middle)(?![A-Za-z])/.test(r.s.slice(r.at));
          for (;;) {
            parts.push(...this.list(end)); if (this.at >= this.s.length) throw new Unknown("\\right");
            const which = this.command(), d = this.delimiter(); if (d) parts.push(mo(d, ' fence="true" stretchy="true"'));
            if (which === "right") return one(`<mrow>${parts.join("")}</mrow>`);
          }
        }
        case "big": case "Big": case "bigg": case "Bigg": case "bigl": case "bigr": case "Bigl": case "Bigr": case "biggl": case "biggr": case "Biggl": case "Biggr": { const size = { b: 1.2, B: 1.8 }[name[0]] * (/gg/.test(name) ? 2 : 1); return one(mo(this.delimiter(), ` stretchy="true" minsize="${size}em" maxsize="${size}em"`)); }
        case "displaystyle": case "textstyle": case "limits": case "nolimits": case "nonumber": case "notag": return null;
        case "label": this.raw(); return null;
        case "tag": case "tag*": { const t = this.raw(); out.push(space("2em"), mtext(name === "tag" ? `(${t})` : t)); return null; }
        case "not": { const next = this.s.slice(this.at).match(/^\s*(=|\\in(?![A-Za-z])|<|>)/); if (!next) throw new Unknown("not"); this.at += next[0].length; return one(mo({ "=": "≠", "\\in": "∉", "<": "≮", ">": "≯" }[next[1]])); }
        case "ce": return one(chemistry(this.raw()));
        case "begin": return one(this.table());
        default: throw new Unknown(name);
      }
    }
    words() { const t = this.raw(); if (/[\\$]/.test(t.replace(/\\[%&#_ ]/g, ""))) throw new Unknown("text"); return t.replace(/\\([%&#_ ])/g, "$1"); }
    table() {
      const name = this.raw().trim(), kind = name.replace(/\*$/, ""), [open, close] = TABLES[kind] || []; if (open === undefined) throw new Unknown(name);
      let sides = null;
      if (kind === "array") sides = this.raw().replace(/[^lcr]/g, ""); else if (kind === "alignat") this.raw();
      const rows = [[]], stop = r => { const t = r.s.slice(r.at); return t[0] === "&" || /^\\(\\|end(?![A-Za-z])|cr(?![A-Za-z])|hline(?![A-Za-z]))/.test(t); };
      for (;;) {
        const cell = this.list(stop), t = this.s[this.at]; if (t === undefined) throw new Unknown("\\end");
        const which = t === "&" ? (this.at++, "&") : this.command();
        if (which === "hline") { rows[rows.length - 1].push(...cell); continue; }
        rows[rows.length - 1].push(`<mrow>${cell.join("")}</mrow>`);
        if (which === "end") { if (this.raw().trim() !== name) throw new Unknown("\\end"); break; }
        if (which === "\\" || which === "cr") { this.option(); rows.push([]); }
      }
      if (rows.length > 1 && rows[rows.length - 1].join("") === "<mrow></mrow>") rows.pop();
      const aligned = /^(align|split|eqnarray|alignat)/.test(kind), side = i => ({ l: "left", r: "right", c: "center" })[sides ? sides[i] || "c" : aligned ? "rl"[i % 2] : kind === "cases" ? "l" : "c"];
      const body = `<mtable${aligned || kind === "gathered" || kind === "gather" ? ' displaystyle="true"' : ""} class="${aligned ? "aligned" : kind}">${rows.map(r => `<mtr>${r.map((c, i) => `<mtd class="${side(i)}">${c}</mtd>`).join("")}</mtr>`).join("")}</mtable>`;
      return open || close ? `<mrow>${open && mo(open, ' fence="true" stretchy="true"')}${body}${close && mo(close, ' fence="true" stretchy="true"')}</mrow>` : body;
    }
  }
  const inner = (text, display) => { const r = new Reader(text, display), items = r.list(); return row(items.length ? items : ["<mrow></mrow>"]); };

  /** mhchem's \ce: formulas, charges, amounts, states and the common arrows. */
  function chemistry(text) {
    const ARROWS = { "<=>>": "⇌", "<<=>": "⇌", "<=>": "⇌", "<->": "↔", "->": "→", "<-": "←" }, out = [];
    let rest = text.trim(), fresh = true;                                                    // `fresh`: a number here is an amount, not an index
    const take = m => { rest = rest.slice(m[0].length); return m; };
    const script = t => `<mrow>${t.replace(/^\{|\}$/g, "").match(/[0-9]+|./g).map(c => /[0-9]/.test(c) ? `<mn>${c}</mn>` : /[a-z]/i.test(c) ? mi(c) : mo(c === "-" ? "−" : c, ' lspace="0" rspace="0"')).join("")}</mrow>`;
    const SCRIPT = "(?:\\{[A-Za-z0-9+.-]+\\}|[0-9]*[+-]|[0-9]+|[A-Za-z.])";
    while (rest) {
      let m;
      if ((m = /^\s+/.exec(rest))) { take(m); fresh = true; }
      else if ((m = /^(<=>>|<<=>|<=>|<->|->|<-)(?:\[([^\]]*)\])?(?:\[([^\]]*)\])?/.exec(rest))) {
        take(m); const said = t => { if (!t) return ""; if (/^[a-z][a-z ,.]+$/.test(t)) return mtext(t); try { return chemistry(t); } catch (e) { return inner(t.replace(/^\$|\$$/g, ""), false); } }, over = said(m[2]), under = said(m[3]), a = mo(ARROWS[m[1]], ' stretchy="true"');
        out.push(space(".3em"), over && under ? `<munderover>${a}${under}${over}</munderover>` : over ? `<mover>${a}${over}</mover>` : under ? `<munder>${a}${under}</munder>` : a, space(".3em")); fresh = true;
      }
      else if ((m = /^[+=](?=\s|$)/.exec(rest))) { take(m); out.push(mo(m[0])); fresh = true; }
      else if (fresh && (m = /^([0-9]+)\/([0-9]+)/.exec(rest))) { take(m); out.push(`<mfrac><mn>${m[1]}</mn><mn>${m[2]}</mn></mfrac>`, space(".17em")); }
      else if (fresh && (m = /^[0-9]+(?:\.[0-9]+)?/.exec(rest))) { take(m); out.push(`<mn>${m[0]}</mn>`, space(".17em")); }
      else if ((m = /^\((aq|s|l|g|cr|am)\)/.exec(rest))) { take(m); out.push(`<mtext>(${m[1]})</mtext>`); fresh = false; }
      else if ((m = /^\^(\{[0-9]+\}|[0-9]+)_(\{[0-9]+\}|[0-9]+)([A-Z][a-z]?)/.exec(rest))) { take(m); out.push(`<mmultiscripts>${plain(m[3])}<mprescripts></mprescripts>${script(m[2])}${script(m[1])}</mmultiscripts>`); fresh = false; }
      else if ((m = /^\^(\{[0-9]+\}|[0-9]+)([A-Z][a-z]?)/.exec(rest)) && fresh) { take(m); out.push(`<msup><mrow></mrow>${script(m[1])}</msup>`, plain(m[2])); fresh = false; }
      else if ((m = /^([A-Z][a-z]?|e(?=[-^])|[)\]])/.exec(rest))) {
        take(m); const base = /[A-Za-z]/.test(m[0]) ? plain(m[0]) : mo(m[0], ' stretchy="false"'); let sub = "", sup = "";
        const n = /^_?([0-9]+|\{[^}]*\})|^_([a-z])/.exec(rest); if (n && (rest[0] === "_" || /[0-9]/.test(rest[0]))) { take(n); sub = script(n[1] || n[2]); }
        const q = new RegExp("^\\^(" + SCRIPT + ")").exec(rest) || /^([+-])(?=\s|$|[)\]])/.exec(rest); if (q) { take(q); sup = script(q[1]); }
        out.push(sub && sup ? `<msubsup>${base}${sub}${sup}</msubsup>` : sub ? `<msub>${base}${sub}</msub>` : sup ? `<msup>${base}${sup}</msup>` : base); fresh = false;
      }
      else if ((m = /^[([]/.exec(rest))) { take(m); out.push(mo(m[0], ' stretchy="false"')); fresh = false; }
      else if ((m = /^(?:\*|\\cdot\s*|\.(?=\s*[0-9A-Z]))\s*/.exec(rest))) { take(m); out.push(mo("⋅")); fresh = true; }
      else if ((m = /^[-=#](?=[A-Z(])/.exec(rest))) { take(m); out.push(mo({ "-": "−", "=": "=", "#": "≡" }[m[0]], ' lspace="0" rspace="0"')); fresh = false; }
      else if ((m = /^[nxm](?=[A-Z(\s])/.exec(rest))) { take(m); out.push(mi(m[0])); }
      else if ((m = /^(\^|v)(?=\s|$)/.exec(rest)) && fresh) { take(m); out.push(mo(m[1] === "v" ? "↓" : "↑")); }
      else throw new Unknown("ce");
    }
    return `<mrow>${out.join("")}</mrow>`;
  }

  /** The formula as MathML, or null when something in it is not known here. */
  function mathml(tex, display) {
    try { return `<math${display ? ' display="block"' : ""}>${inner(tex.trim(), !!display)}</math>`; }
    catch (e) { if (e instanceof Unknown || e instanceof RangeError) return null; throw e; }
  }
  return { mathml };
});
