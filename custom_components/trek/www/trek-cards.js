/*!
BSD 3-Clause License

Copyright (c) 2017 Google LLC. All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
this list of conditions and the following disclaimer in the documentation
and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
contributors may be used to endorse or promote products derived from
this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
*/
// node_modules/@lit/reactive-element/css-tag.js
var f = globalThis, re = f.ShadowRoot && (f.ShadyCSS === void 0 || f.ShadyCSS.nativeShadow) && "adoptedStyleSheets" in Document.prototype && "replace" in CSSStyleSheet.prototype, p = Symbol(), se = /* @__PURE__ */ new WeakMap(), i = class {
	constructor(e, t, n) {
		if (this._$cssResult$ = !0, n !== p) throw Error("CSSResult is not constructable. Use `unsafeCSS` or `css` instead.");
		this.cssText = e, this.t = t;
	}
	get styleSheet() {
		let e = this.o, t = this.t;
		if (re && e === void 0) {
			let n = t !== void 0 && t.length === 1;
			n && (e = se.get(t)), e === void 0 && ((this.o = e = new CSSStyleSheet()).replaceSync(this.cssText), n && se.set(t, e));
		}
		return e;
	}
	toString() {
		return this.cssText;
	}
}, a = (e) => new i(typeof e == "string" ? e : e + "", void 0, p), o = (e, ...t) => new i(e.length === 1 ? e[0] : t.reduce((t, n, r) => t + ((e) => {
	if (!0 === e._$cssResult$) return e.cssText;
	if (typeof e == "number") return e;
	throw Error("Value passed to 'css' function must be a 'css' function result: " + e + ". Use 'unsafeCSS' to pass non-literal values, but take care to ensure page security.");
})(n) + e[r + 1], e[0]), e, p), s = (e, t) => {
	if (re) e.adoptedStyleSheets = t.map((e) => e instanceof CSSStyleSheet ? e : e.styleSheet);
	else for (let n of t) {
		let t = document.createElement("style"), r = f.litNonce;
		r !== void 0 && t.setAttribute("nonce", r), t.textContent = n.cssText, e.appendChild(t);
	}
}, c = re ? (e) => e : (e) => e instanceof CSSStyleSheet ? ((e) => {
	let t = "";
	for (let n of e.cssRules) t += n.cssText;
	return a(t);
})(e) : e, 
// node_modules/@lit/reactive-element/reactive-element.js
{ is: l, defineProperty: u, getOwnPropertyDescriptor: d, getOwnPropertyNames: ee, getOwnPropertySymbols: te, getPrototypeOf: ne } = Object, e = globalThis, t = e.trustedTypes, ie = t ? t.emptyScript : "", n = e.reactiveElementPolyfillSupport, m = (e, t) => e, h = {
	toAttribute(e, t) {
		switch (t) {
			case Boolean:
				e = e ? ie : null;
				break;
			case Object:
			case Array: e = e == null ? e : JSON.stringify(e);
		}
		return e;
	},
	fromAttribute(e, t) {
		let n = e;
		switch (t) {
			case Boolean:
				n = e !== null;
				break;
			case Number:
				n = e === null ? null : Number(e);
				break;
			case Object:
			case Array: try {
				n = JSON.parse(e);
			} catch {
				n = null;
			}
		}
		return n;
	}
}, ae = (e, t) => !l(e, t), oe = {
	attribute: !0,
	type: String,
	converter: h,
	reflect: !1,
	useDefault: !1,
	hasChanged: ae
};
Symbol.metadata ??= Symbol("metadata"), e.litPropertyMetadata ??= /* @__PURE__ */ new WeakMap();
var g = class extends HTMLElement {
	static addInitializer(e) {
		this._$Ei(), (this.l ??= []).push(e);
	}
	static get observedAttributes() {
		return this.finalize(), this._$Eh && [...this._$Eh.keys()];
	}
	static createProperty(e, t = oe) {
		if (t.state && (t.attribute = !1), this._$Ei(), this.prototype.hasOwnProperty(e) && ((t = Object.create(t)).wrapped = !0), this.elementProperties.set(e, t), !t.noAccessor) {
			let n = Symbol(), r = this.getPropertyDescriptor(e, n, t);
			r !== void 0 && u(this.prototype, e, r);
		}
	}
	static getPropertyDescriptor(e, t, n) {
		let { get: r, set: i } = d(this.prototype, e) ?? {
			get() {
				return this[t];
			},
			set(e) {
				this[t] = e;
			}
		};
		return {
			get: r,
			set(t) {
				let a = r?.call(this);
				i?.call(this, t), this.requestUpdate(e, a, n);
			},
			configurable: !0,
			enumerable: !0
		};
	}
	static getPropertyOptions(e) {
		return this.elementProperties.get(e) ?? oe;
	}
	static _$Ei() {
		if (this.hasOwnProperty(m("elementProperties"))) return;
		let e = ne(this);
		e.finalize(), e.l !== void 0 && (this.l = [...e.l]), this.elementProperties = new Map(e.elementProperties);
	}
	static finalize() {
		if (this.hasOwnProperty(m("finalized"))) return;
		if (this.finalized = !0, this._$Ei(), this.hasOwnProperty(m("properties"))) {
			let e = this.properties, t = [...ee(e), ...te(e)];
			for (let n of t) this.createProperty(n, e[n]);
		}
		let e = this[Symbol.metadata];
		if (e !== null) {
			let t = litPropertyMetadata.get(e);
			if (t !== void 0) for (let [e, n] of t) this.elementProperties.set(e, n);
		}
		this._$Eh = /* @__PURE__ */ new Map();
		for (let [e, t] of this.elementProperties) {
			let n = this._$Eu(e, t);
			n !== void 0 && this._$Eh.set(n, e);
		}
		this.elementStyles = this.finalizeStyles(this.styles);
	}
	static finalizeStyles(e) {
		let t = [];
		if (Array.isArray(e)) {
			let n = new Set(e.flat(1 / 0).reverse());
			for (let e of n) t.unshift(c(e));
		} else e !== void 0 && t.push(c(e));
		return t;
	}
	static _$Eu(e, t) {
		let n = t.attribute;
		return !1 === n ? void 0 : typeof n == "string" ? n : typeof e == "string" ? e.toLowerCase() : void 0;
	}
	constructor() {
		super(), this._$Ep = void 0, this.isUpdatePending = !1, this.hasUpdated = !1, this._$Em = null, this._$Ev();
	}
	_$Ev() {
		this._$ES = new Promise((e) => this.enableUpdating = e), this._$AL = /* @__PURE__ */ new Map(), this._$E_(), this.requestUpdate(), this.constructor.l?.forEach((e) => e(this));
	}
	addController(e) {
		(this._$EO ??= /* @__PURE__ */ new Set()).add(e), this.renderRoot !== void 0 && this.isConnected && e.hostConnected?.();
	}
	removeController(e) {
		this._$EO?.delete(e);
	}
	_$E_() {
		let e = /* @__PURE__ */ new Map(), t = this.constructor.elementProperties;
		for (let n of t.keys()) this.hasOwnProperty(n) && (e.set(n, this[n]), delete this[n]);
		e.size > 0 && (this._$Ep = e);
	}
	createRenderRoot() {
		let e = this.shadowRoot ?? this.attachShadow(this.constructor.shadowRootOptions);
		return s(e, this.constructor.elementStyles), e;
	}
	connectedCallback() {
		this.renderRoot ??= this.createRenderRoot(), this.enableUpdating(!0), this._$EO?.forEach((e) => e.hostConnected?.());
	}
	enableUpdating(e) {}
	disconnectedCallback() {
		this._$EO?.forEach((e) => e.hostDisconnected?.());
	}
	attributeChangedCallback(e, t, n) {
		this._$AK(e, n);
	}
	_$ET(e, t) {
		let n = this.constructor.elementProperties.get(e), r = this.constructor._$Eu(e, n);
		if (r !== void 0 && !0 === n.reflect) {
			let i = (n.converter?.toAttribute === void 0 ? h : n.converter).toAttribute(t, n.type);
			this._$Em = e, i == null ? this.removeAttribute(r) : this.setAttribute(r, i), this._$Em = null;
		}
	}
	_$AK(e, t) {
		let n = this.constructor, r = n._$Eh.get(e);
		if (r !== void 0 && this._$Em !== r) {
			let e = n.getPropertyOptions(r), i = typeof e.converter == "function" ? { fromAttribute: e.converter } : e.converter?.fromAttribute === void 0 ? h : e.converter;
			this._$Em = r;
			let a = i.fromAttribute(t, e.type);
			this[r] = a ?? this._$Ej?.get(r) ?? a, this._$Em = null;
		}
	}
	requestUpdate(e, t, n, r = !1, i) {
		if (e !== void 0) {
			let a = this.constructor;
			if (!1 === r && (i = this[e]), n ??= a.getPropertyOptions(e), !((n.hasChanged ?? ae)(i, t) || n.useDefault && n.reflect && i === this._$Ej?.get(e) && !this.hasAttribute(a._$Eu(e, n)))) return;
			this.C(e, t, n);
		}
		!1 === this.isUpdatePending && (this._$ES = this._$EP());
	}
	C(e, t, { useDefault: n, reflect: r, wrapped: i }, a) {
		n && !(this._$Ej ??= /* @__PURE__ */ new Map()).has(e) && (this._$Ej.set(e, a ?? t ?? this[e]), !0 !== i || a !== void 0) || (this._$AL.has(e) || (this.hasUpdated || n || (t = void 0), this._$AL.set(e, t)), !0 === r && this._$Em !== e && (this._$Eq ??= /* @__PURE__ */ new Set()).add(e));
	}
	async _$EP() {
		this.isUpdatePending = !0;
		try {
			await this._$ES;
		} catch (e) {
			Promise.reject(e);
		}
		let e = this.scheduleUpdate();
		return e != null && await e, !this.isUpdatePending;
	}
	scheduleUpdate() {
		return this.performUpdate();
	}
	performUpdate() {
		if (!this.isUpdatePending) return;
		if (!this.hasUpdated) {
			if (this.renderRoot ??= this.createRenderRoot(), this._$Ep) {
				for (let [e, t] of this._$Ep) this[e] = t;
				this._$Ep = void 0;
			}
			let e = this.constructor.elementProperties;
			if (e.size > 0) for (let [t, n] of e) {
				let { wrapped: e } = n, r = this[t];
				!0 !== e || this._$AL.has(t) || r === void 0 || this.C(t, void 0, n, r);
			}
		}
		let e = !1, t = this._$AL;
		try {
			(e = this.shouldUpdate(t)) ? (this.willUpdate(t), this._$EO?.forEach((e) => e.hostUpdate?.()), this.update(t)) : this._$EM();
		} catch (t) {
			throw e = !1, this._$EM(), t;
		}
		e && this._$AE(t);
	}
	willUpdate(e) {}
	_$AE(e) {
		this._$EO?.forEach((e) => e.hostUpdated?.()), this.hasUpdated || (this.hasUpdated = !0, this.firstUpdated(e)), this.updated(e);
	}
	_$EM() {
		this._$AL = /* @__PURE__ */ new Map(), this.isUpdatePending = !1;
	}
	get updateComplete() {
		return this.getUpdateComplete();
	}
	getUpdateComplete() {
		return this._$ES;
	}
	shouldUpdate(e) {
		return !0;
	}
	update(e) {
		this._$Eq &&= this._$Eq.forEach((e) => this._$ET(e, this[e])), this._$EM();
	}
	updated(e) {}
	firstUpdated(e) {}
};
g.elementStyles = [], g.shadowRootOptions = { mode: "open" }, g[m("elementProperties")] = /* @__PURE__ */ new Map(), g[m("finalized")] = /* @__PURE__ */ new Map(), n?.({ ReactiveElement: g }), (e.reactiveElementVersions ??= []).push("2.1.2");
// node_modules/lit-html/lit-html.js
var r = globalThis, ce = (e) => e, _ = r.trustedTypes, le = _ ? _.createPolicy("lit-html", { createHTML: (e) => e }) : void 0, ue = "$lit$", v = `lit$${Math.random().toFixed(9).slice(2)}$`, de = "?" + v, et = `<${de}>`, y = document, b = () => y.createComment(""), x = (e) => e === null || typeof e != "object" && typeof e != "function", S = Array.isArray, tt = "[ 	\n\f\r]", C = /<(?:(!--|\/[^a-zA-Z])|(\/?[a-zA-Z][^>\s]*)|(\/?$))/g, nt = /-->/g, rt = />/g, w = RegExp(`>|${tt}(?:([^\\s"'>=/]+)(${tt}*=${tt}*(?:[^ 	
\f\r"'\`<>=]|("|')|))|$)`, "g"), it = /'/g, at = /"/g, ot = /^(?:script|style|textarea|title)$/i, T = ((e) => (t, ...n) => ({
	_$litType$: e,
	strings: t,
	values: n
}))(1), E = Symbol.for("lit-noChange"), D = Symbol.for("lit-nothing"), st = /* @__PURE__ */ new WeakMap(), O = y.createTreeWalker(y, 129);
function ct(e, t) {
	if (!S(e) || !e.hasOwnProperty("raw")) throw Error("invalid template strings array");
	return le === void 0 ? t : le.createHTML(t);
}
var lt = (e, t) => {
	let n = e.length - 1, r = [], i, a = t === 2 ? "<svg>" : t === 3 ? "<math>" : "", o = C;
	for (let t = 0; t < n; t++) {
		let n = e[t], s, c, l = -1, u = 0;
		for (; u < n.length && (o.lastIndex = u, (c = o.exec(n)) !== null);) u = o.lastIndex, o === C ? c[1] === "!--" ? o = nt : c[1] === void 0 ? c[2] === void 0 ? c[3] !== void 0 && (o = w) : (ot.test(c[2]) && (i = RegExp("</" + c[2], "g")), o = w) : o = rt : o === w ? c[0] === ">" ? (o = i ?? C, l = -1) : c[1] === void 0 ? l = -2 : (l = o.lastIndex - c[2].length, s = c[1], o = c[3] === void 0 ? w : c[3] === "\"" ? at : it) : o === at || o === it ? o = w : o === nt || o === rt ? o = C : (o = w, i = void 0);
		let d = o === w && e[t + 1].startsWith("/>") ? " " : "";
		a += o === C ? n + et : l >= 0 ? (r.push(s), n.slice(0, l) + ue + n.slice(l) + v + d) : n + v + (l === -2 ? t : d);
	}
	return [ct(e, a + (e[n] || "<?>") + (t === 2 ? "</svg>" : t === 3 ? "</math>" : "")), r];
}, k = class e {
	constructor({ strings: t, _$litType$: n }, r) {
		let i;
		this.parts = [];
		let a = 0, o = 0, s = t.length - 1, c = this.parts, [l, u] = lt(t, n);
		if (this.el = e.createElement(l, r), O.currentNode = this.el.content, n === 2 || n === 3) {
			let e = this.el.content.firstChild;
			e.replaceWith(...e.childNodes);
		}
		for (; (i = O.nextNode()) !== null && c.length < s;) {
			if (i.nodeType === 1) {
				if (i.hasAttributes()) for (let e of i.getAttributeNames()) if (e.endsWith(ue)) {
					let t = u[o++], n = i.getAttribute(e).split(v), r = /([.?@])?(.*)/.exec(t);
					c.push({
						type: 1,
						index: a,
						name: r[2],
						strings: n,
						ctor: r[1] === "." ? dt : r[1] === "?" ? en : r[1] === "@" ? tn : M
					}), i.removeAttribute(e);
				} else e.startsWith(v) && (c.push({
					type: 6,
					index: a
				}), i.removeAttribute(e));
				if (ot.test(i.tagName)) {
					let e = i.textContent.split(v), t = e.length - 1;
					if (t > 0) {
						i.textContent = _ ? _.emptyScript : "";
						for (let n = 0; n < t; n++) i.append(e[n], b()), O.nextNode(), c.push({
							type: 2,
							index: ++a
						});
						i.append(e[t], b());
					}
				}
			} else if (i.nodeType === 8) {
				if (i.data === de) c.push({
					type: 2,
					index: a
				});
				else {
					let e = -1;
					for (; (e = i.data.indexOf(v, e + 1)) !== -1;) c.push({
						type: 7,
						index: a
					}), e += v.length - 1;
				}
			}
			a++;
		}
	}
	static createElement(e, t) {
		let n = y.createElement("template");
		return n.innerHTML = e, n;
	}
};
function A(e, t, n = e, r) {
	if (t === E) return t;
	let i = r === void 0 ? n._$Cl : n._$Co?.[r], a = x(t) ? void 0 : t._$litDirective$;
	return i?.constructor !== a && (i?._$AO?.(!1), a === void 0 ? i = void 0 : (i = new a(e))._$AT(e, n, r), r === void 0 ? n._$Cl = i : (n._$Co ??= [])[r] = i), i !== void 0 && (t = A(e, i._$AS(e, t.values), i, r)), t;
}
var ut = class {
	constructor(e, t) {
		this._$AV = [], this._$AN = void 0, this._$AD = e, this._$AM = t;
	}
	get parentNode() {
		return this._$AM.parentNode;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	u(e) {
		let { el: { content: t }, parts: n } = this._$AD, r = (e?.creationScope ?? y).importNode(t, !0);
		O.currentNode = r;
		let i = O.nextNode(), a = 0, o = 0, s = n[0];
		for (; s !== void 0;) {
			if (a === s.index) {
				let t;
				s.type === 2 ? t = new j(i, i.nextSibling, this, e) : s.type === 1 ? t = new s.ctor(i, s.name, s.strings, this, e) : s.type === 6 && (t = new nn(i, this, e)), this._$AV.push(t), s = n[++o];
			}
			a !== s?.index && (i = O.nextNode(), a++);
		}
		return O.currentNode = y, r;
	}
	p(e) {
		let t = 0;
		for (let n of this._$AV) n !== void 0 && (n.strings === void 0 ? n._$AI(e[t]) : (n._$AI(e, n, t), t += n.strings.length - 2)), t++;
	}
}, j = class e {
	get _$AU() {
		return this._$AM?._$AU ?? this._$Cv;
	}
	constructor(e, t, n, r) {
		this.type = 2, this._$AH = D, this._$AN = void 0, this._$AA = e, this._$AB = t, this._$AM = n, this.options = r, this._$Cv = r?.isConnected ?? !0;
	}
	get parentNode() {
		let e = this._$AA.parentNode, t = this._$AM;
		return t !== void 0 && e?.nodeType === 11 && (e = t.parentNode), e;
	}
	get startNode() {
		return this._$AA;
	}
	get endNode() {
		return this._$AB;
	}
	_$AI(e, t = this) {
		e = A(this, e, t), x(e) ? e === D || e == null || e === "" ? (this._$AH !== D && this._$AR(), this._$AH = D) : e !== this._$AH && e !== E && this._(e) : e._$litType$ === void 0 ? e.nodeType === void 0 ? ((e) => S(e) || typeof e?.[Symbol.iterator] == "function")(e) ? this.k(e) : this._(e) : this.T(e) : this.$(e);
	}
	O(e) {
		return this._$AA.parentNode.insertBefore(e, this._$AB);
	}
	T(e) {
		this._$AH !== e && (this._$AR(), this._$AH = this.O(e));
	}
	_(e) {
		this._$AH !== D && x(this._$AH) ? this._$AA.nextSibling.data = e : this.T(y.createTextNode(e)), this._$AH = e;
	}
	$(e) {
		let { values: t, _$litType$: n } = e, r = typeof n == "number" ? this._$AC(e) : (n.el === void 0 && (n.el = k.createElement(ct(n.h, n.h[0]), this.options)), n);
		if (this._$AH?._$AD === r) this._$AH.p(t);
		else {
			let e = new ut(r, this), n = e.u(this.options);
			e.p(t), this.T(n), this._$AH = e;
		}
	}
	_$AC(e) {
		let t = st.get(e.strings);
		return t === void 0 && st.set(e.strings, t = new k(e)), t;
	}
	k(t) {
		S(this._$AH) || (this._$AH = [], this._$AR());
		let n = this._$AH, r, i = 0;
		for (let a of t) i === n.length ? n.push(r = new e(this.O(b()), this.O(b()), this, this.options)) : r = n[i], r._$AI(a), i++;
		i < n.length && (this._$AR(r && r._$AB.nextSibling, i), n.length = i);
	}
	_$AR(e = this._$AA.nextSibling, t) {
		for (this._$AP?.(!1, !0, t); e !== this._$AB;) {
			let t = ce(e).nextSibling;
			ce(e).remove(), e = t;
		}
	}
	setConnected(e) {
		this._$AM === void 0 && (this._$Cv = e, this._$AP?.(e));
	}
}, M = class {
	get tagName() {
		return this.element.tagName;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	constructor(e, t, n, r, i) {
		this.type = 1, this._$AH = D, this._$AN = void 0, this.element = e, this.name = t, this._$AM = r, this.options = i, n.length > 2 || n[0] !== "" || n[1] !== "" ? (this._$AH = Array(n.length - 1).fill(/* @__PURE__ */ new String()), this.strings = n) : this._$AH = D;
	}
	_$AI(e, t = this, n, r) {
		let i = this.strings, a = !1;
		if (i === void 0) e = A(this, e, t, 0), (a = !x(e) || e !== this._$AH && e !== E) && (this._$AH = e);
		else {
			let r = e, o, s;
			for (e = i[0], o = 0; o < i.length - 1; o++) (s = A(this, r[n + o], t, o)) === E && (s = this._$AH[o]), a ||= !x(s) || s !== this._$AH[o], s === D ? e = D : e !== D && (e += (s ?? "") + i[o + 1]), this._$AH[o] = s;
		}
		a && !r && this.j(e);
	}
	j(e) {
		e === D ? this.element.removeAttribute(this.name) : this.element.setAttribute(this.name, e ?? "");
	}
}, dt = class extends M {
	constructor() {
		super(...arguments), this.type = 3;
	}
	j(e) {
		this.element[this.name] = e === D ? void 0 : e;
	}
}, en = class extends M {
	constructor() {
		super(...arguments), this.type = 4;
	}
	j(e) {
		this.element.toggleAttribute(this.name, !!e && e !== D);
	}
}, tn = class extends M {
	constructor(e, t, n, r, i) {
		super(e, t, n, r, i), this.type = 5;
	}
	_$AI(e, t = this) {
		if ((e = A(this, e, t, 0) ?? D) === E) return;
		let n = this._$AH, r = e === D && n !== D || e.capture !== n.capture || e.once !== n.once || e.passive !== n.passive, i = e !== D && (n === D || r);
		r && this.element.removeEventListener(this.name, this, n), i && this.element.addEventListener(this.name, this, e), this._$AH = e;
	}
	handleEvent(e) {
		typeof this._$AH == "function" ? this._$AH.call(this.options?.host ?? this.element, e) : this._$AH.handleEvent(e);
	}
}, nn = class {
	constructor(e, t, n) {
		this.element = e, this.type = 6, this._$AN = void 0, this._$AM = t, this.options = n;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	_$AI(e) {
		A(this, e);
	}
};
(0, r.litHtmlPolyfillSupport)?.(k, j), (r.litHtmlVersions ??= []).push("3.3.3");
var rn = (e, t, n) => {
	let r = n?.renderBefore ?? t, i = r._$litPart$;
	if (i === void 0) {
		let e = n?.renderBefore ?? null;
		r._$litPart$ = i = new j(t.insertBefore(b(), e), e, void 0, n ?? {});
	}
	return i._$AI(e), i;
}, 
// node_modules/lit-element/lit-element.js
N = globalThis, P = class extends g {
	constructor() {
		super(...arguments), this.renderOptions = { host: this }, this._$Do = void 0;
	}
	createRenderRoot() {
		let e = super.createRenderRoot();
		return this.renderOptions.renderBefore ??= e.firstChild, e;
	}
	update(e) {
		let t = this.render();
		this.hasUpdated || (this.renderOptions.isConnected = this.isConnected), super.update(e), this._$Do = rn(t, this.renderRoot, this.renderOptions);
	}
	connectedCallback() {
		super.connectedCallback(), this._$Do?.setConnected(!0);
	}
	disconnectedCallback() {
		super.disconnectedCallback(), this._$Do?.setConnected(!1);
	}
	render() {
		return E;
	}
};
P._$litElement$ = !0, P.finalized = !0, N.litElementHydrateSupport?.({ LitElement: P }), (0, N.litElementPolyfillSupport)?.({ LitElement: P }), (N.litElementVersions ??= []).push("4.2.2");
// src/localize.ts
var an = {
	loading: "Loading TREK…",
	noAccount: "No TREK account found. Add the TREK integration first.",
	chooseAccount: "Several TREK accounts are set up. Choose one in the card editor.",
	accountNotFound: "The selected TREK account no longer exists. Choose another one in the card editor.",
	unavailable: "TREK is unavailable. Showing nothing until it is back.",
	tripTitle: "Trip",
	currentTrip: "Current trip",
	nextTrip: "Next trip",
	noTrip: "No trips planned",
	noTripHint: "Plan your next adventure in TREK.",
	sinceLastTrip: (e, t) => e === 1 ? `1 day since ${t}` : `${e} days since ${t}`,
	today: "Today",
	tomorrow: "Tomorrow",
	inDays: (e) => `In ${e} days`,
	dayOf: (e, t) => `Day ${e} of ${t}`,
	tripProgress: "Trip progress",
	departure: "Departure",
	return: "Return",
	budget: "Budget",
	nextBooking: "Next booking",
	bookingsTitle: "Upcoming bookings",
	noBookings: (e) => `No bookings in the next ${e} days.`,
	bookingsError: "Could not load bookings from the TREK calendar.",
	bookingsStale: "Could not refresh bookings from the TREK calendar. Showing the last loaded bookings.",
	allDay: "All day",
	noCalendar: "This TREK account has no trips calendar.",
	statsTitle: "Travel statistics",
	noStats: "No travel statistics for this TREK account.",
	stats: {
		total_trips: "Trips",
		countries_visited: "Countries",
		cities_visited: "Cities",
		places_visited: "Places",
		days_travelled: "Days",
		distance_travelled: "Distance",
		bucket_list: "Bucket list"
	},
	packingTitle: "Packing and to-dos",
	packing: "Packing",
	todos: "To-dos",
	packedOf: (e, t) => `${e} of ${t} packed`,
	doneOf: (e, t) => `${e} of ${t} done`,
	openCount: (e) => e === 1 ? "1 open" : `${e} open`,
	toPack: "Still to pack",
	openTodos: "Open to-dos",
	allPacked: "Everything is packed.",
	allDone: "All to-dos are done.",
	due: "Due",
	more: (e) => `and ${e} more`,
	needsOAuth: "Packing list and to-dos need TREK sign-in with OAuth. Entries that use an API key cannot read them.",
	itemsError: "Could not load the list items.",
	types: {
		flight: "Flight",
		train: "Train",
		bus: "Bus",
		car: "Car",
		ferry: "Ferry",
		cruise: "Cruise",
		hotel: "Hotel",
		restaurant: "Restaurant",
		event: "Event",
		tour: "Tour",
		activity: "Activity",
		check_in: "Check-in",
		check_out: "Check-out",
		other: "Booking"
	},
	account: "TREK account",
	automatic: "Automatic (only account)",
	title: "Title",
	days: "Days ahead",
	maxItems: "Maximum items",
	editorHelp: "The card finds its entities through the TREK device. Deleting the title text hides the header. The cards are read-only.",
	dashboardTitle: "Travel",
	statistics: "Statistics",
	calendar: "Calendar",
	map: "Map",
	strategyName: "TREK",
	strategyDescription: "Trips, bookings, packing and travel statistics for each TREK account."
}, on = {
	loading: "TREK laden…",
	noAccount: "Geen TREK-account gevonden. Voeg eerst de TREK-integratie toe.",
	chooseAccount: "Er zijn meerdere TREK-accounts ingesteld. Kies er een in de kaarteditor.",
	accountNotFound: "Het gekozen TREK-account bestaat niet meer. Kies een ander account in de kaarteditor.",
	unavailable: "TREK is niet beschikbaar. Er wordt niets getoond tot het terug is.",
	tripTitle: "Reis",
	currentTrip: "Huidige reis",
	nextTrip: "Volgende reis",
	noTrip: "Geen reizen gepland",
	noTripHint: "Plan je volgende avontuur in TREK.",
	sinceLastTrip: (e, t) => e === 1 ? `1 dag sinds ${t}` : `${e} dagen sinds ${t}`,
	today: "Vandaag",
	tomorrow: "Morgen",
	inDays: (e) => `Over ${e} dagen`,
	dayOf: (e, t) => `Dag ${e} van ${t}`,
	tripProgress: "Voortgang van de reis",
	departure: "Vertrek",
	return: "Terugkeer",
	budget: "Budget",
	nextBooking: "Volgende boeking",
	bookingsTitle: "Komende boekingen",
	noBookings: (e) => `Geen boekingen in de komende ${e} dagen.`,
	bookingsError: "Boekingen uit de TREK-agenda konden niet worden geladen.",
	bookingsStale: "Boekingen uit de TREK-agenda konden niet worden vernieuwd. De laatst geladen boekingen worden getoond.",
	allDay: "Hele dag",
	noCalendar: "Dit TREK-account heeft geen reisagenda.",
	statsTitle: "Reisstatistieken",
	noStats: "Geen reisstatistieken voor dit TREK-account.",
	stats: {
		total_trips: "Reizen",
		countries_visited: "Landen",
		cities_visited: "Steden",
		places_visited: "Plaatsen",
		days_travelled: "Dagen",
		distance_travelled: "Afstand",
		bucket_list: "Bucketlist"
	},
	packingTitle: "Inpakken en taken",
	packing: "Inpakken",
	todos: "Taken",
	packedOf: (e, t) => `${e} van ${t} ingepakt`,
	doneOf: (e, t) => `${e} van ${t} klaar`,
	openCount: (e) => `${e} open`,
	toPack: "Nog inpakken",
	openTodos: "Open taken",
	allPacked: "Alles is ingepakt.",
	allDone: "Alle taken zijn klaar.",
	due: "Uiterlijk",
	more: (e) => `en nog ${e}`,
	needsOAuth: "De paklijst en taken vereisen aanmelden bij TREK met OAuth. Items met een API-sleutel kunnen ze niet lezen.",
	itemsError: "De items van de lijst konden niet worden geladen.",
	types: {
		flight: "Vlucht",
		train: "Trein",
		bus: "Bus",
		car: "Auto",
		ferry: "Veerboot",
		cruise: "Cruise",
		hotel: "Hotel",
		restaurant: "Restaurant",
		event: "Evenement",
		tour: "Rondleiding",
		activity: "Activiteit",
		check_in: "Inchecken",
		check_out: "Uitchecken",
		other: "Boeking"
	},
	account: "TREK-account",
	automatic: "Automatisch (enige account)",
	title: "Titel",
	days: "Dagen vooruit",
	maxItems: "Maximum aantal items",
	editorHelp: "De kaart vindt haar entiteiten via het TREK-apparaat. Als je de titeltekst wist, wordt de kop verborgen. De kaarten zijn alleen-lezen.",
	dashboardTitle: "Reizen",
	statistics: "Statistieken",
	calendar: "Agenda",
	map: "Kaart",
	strategyName: "TREK",
	strategyDescription: "Reizen, boekingen, inpakken en reisstatistieken voor elk TREK-account."
};
function F(e) {
	return ((e?.locale?.language ?? e?.language ?? (globalThis.navigator?.language || "en")).toLowerCase().startsWith("nl") ? "nl" : "en") == "nl" ? on : an;
}
// src/format.ts
var sn = /^\d{4}-\d{2}-\d{2}$/;
function I(e) {
	return e.locale?.language || e.language || "en";
}
function L(e) {
	return e.locale?.time_zone === "local" ? Intl.DateTimeFormat().resolvedOptions().timeZone : e.config.time_zone || "UTC";
}
function R(e) {
	if (typeof e != "string" || !e) return null;
	let t = sn.test(e), n = new Date(t ? `${e}T00:00:00Z` : e);
	return Number.isNaN(n.getTime()) ? null : {
		date: n,
		allDay: t
	};
}
function z(e, t) {
	return t ? "UTC" : L(e);
}
function B(e, t, n = !0) {
	let r = R(t);
	return r ? new Intl.DateTimeFormat(I(e), {
		day: "numeric",
		month: "short",
		year: n ? "numeric" : void 0,
		timeZone: z(e, r.allDay)
	}).format(r.date) : "";
}
function V(e, t) {
	let n = R(t);
	if (!n || n.allDay) return "";
	let r = function(e) {
		let t = e.locale?.time_format;
		if (t === "12") return !0;
		if (t === "24") return !1;
		let n = new Intl.DateTimeFormat(I(e), { hour: "numeric" }).resolvedOptions().hourCycle;
		return n === "h11" || n === "h12";
	}(e);
	return new Intl.DateTimeFormat(I(e), {
		hour: r ? "numeric" : "2-digit",
		minute: "2-digit",
		hour12: r,
		timeZone: L(e)
	}).format(n.date);
}
function H(e, t) {
	let n = R(t);
	return n ? n.allDay ? t.slice(0, 10) : new Intl.DateTimeFormat("en-CA", {
		year: "numeric",
		month: "2-digit",
		day: "2-digit",
		timeZone: L(e)
	}).format(n.date) : "";
}
function U(e, t, n = {}) {
	let r = e.locale?.number_format === "none" ? { useGrouping: !1 } : {};
	return new Intl.NumberFormat(function(e) {
		switch (e.locale?.number_format) {
			case "comma_decimal": return ["en-US", "en"];
			case "decimal_comma": return [
				"de",
				"es",
				"it"
			];
			case "space_comma": return [
				"fr",
				"sv",
				"cs"
			];
			case "quote_decimal": return ["de-CH"];
			case "none": return "en-US";
			case "system": return;
			default: return I(e);
		}
	}(e), {
		...n,
		...r
	}).format(t);
}
// src/model.ts
var cn = /* @__PURE__ */ new Set([
	"unknown",
	"unavailable",
	""
]);
function W(e, t, n) {
	let r = t.entities[n];
	return r ? e.states[r] : void 0;
}
function G(e) {
	return e && !cn.has(e.state) ? e.state : void 0;
}
function K(e) {
	let t = G(e);
	if (t === void 0) return;
	let n = Number(t);
	return Number.isFinite(n) ? n : void 0;
}
var ln = {
	w: 7,
	d: 1,
	h: 1 / 24,
	min: 1 / 1440,
	s: 1 / 86400,
	ms: 1 / 864e5,
	μs: 1 / 864e8
};
function un(e) {
	let t = K(e);
	if (t === void 0) return;
	let n = ln[q(e.attributes.unit_of_measurement) ?? "d"];
	return n === void 0 ? void 0 : Math.round(t * n);
}
function q(e) {
	return typeof e == "string" && e ? e : void 0;
}
function J(e) {
	return typeof e == "number" && Number.isFinite(e) ? e : void 0;
}
var Y = {
	flight: "mdi:airplane",
	train: "mdi:train",
	bus: "mdi:bus",
	car: "mdi:car",
	ferry: "mdi:ferry",
	cruise: "mdi:ferry",
	hotel: "mdi:bed",
	restaurant: "mdi:silverware-fork-knife",
	event: "mdi:ticket",
	tour: "mdi:map-marker-path",
	activity: "mdi:hiking",
	check_in: "mdi:door-open",
	check_out: "mdi:door-closed",
	other: "mdi:bookmark"
};
function dn(e) {
	return Y[e ?? "other"] ?? Y.other;
}
function er(e) {
	let t = typeof e == "string" ? e.trim().toLowerCase() : "";
	return t in Y ? t : "other";
}
var tr = [
	"countries_visited",
	"cities_visited",
	"places_visited",
	"days_travelled",
	"distance_travelled",
	"total_trips",
	"bucket_list"
], nr = {
	countries_visited: "mdi:flag",
	cities_visited: "mdi:city",
	places_visited: "mdi:map-marker",
	days_travelled: "mdi:calendar-check",
	distance_travelled: "mdi:map-marker-distance",
	total_trips: "mdi:bag-suitcase",
	bucket_list: "mdi:format-list-checks"
};
function rr(e, t) {
	if (!t) return e;
	let n = t.filter((e) => e.status === "completed").length;
	return {
		...e,
		done: n,
		total: t.length,
		open: t.length - n
	};
}
function ir(e) {
	return typeof e == "string" ? e : e?.dateTime ?? e?.date;
}
function ar(e, t) {
	let n = [];
	for (let t of e) {
		let e = t.uid ?? "";
		if (e.startsWith("trip-")) continue;
		let r = ir(t.start);
		if (!r) continue;
		let i, a, o = t.summary;
		if (e.startsWith("stay-")) i = e.endsWith("-out") ? "check_out" : "check_in", o = o.replace(/^Check-(?:in|out):\s*/, "");
		else {
			let e = t.description ?? "";
			i = er(/^Type:\s*(.+)$/m.exec(e)?.[1]), a = /^Status:\s*(.+)$/m.exec(e)?.[1]?.trim();
		}
		n.push({
			title: o,
			type: i,
			start: r,
			end: ir(t.end),
			location: t.location ?? void 0,
			status: a
		});
	}
	let r = new Map(n.map((e) => [e, [function(e, t) {
		let n = R(t);
		if (!n) return "";
		if (n.allDay) return t.slice(0, 10);
		let r = {};
		for (let t of new Intl.DateTimeFormat("en-CA", {
			year: "numeric",
			month: "2-digit",
			day: "2-digit",
			hour: "2-digit",
			minute: "2-digit",
			second: "2-digit",
			hourCycle: "h23",
			timeZone: L(e)
		}).formatToParts(n.date)) r[t.type] = t.value;
		return `${r.year}-${r.month}-${r.day}T${r.hour}:${r.minute}:${r.second}`;
	}(t, e.start), R(e.start)?.date.getTime() ?? 0]]));
	return n.sort((e, t) => {
		let [n, i] = r.get(e), [a, o] = r.get(t);
		return n.localeCompare(a) || i - o;
	});
}
var or = new Set(/* @__PURE__ */ "trip_status.travelling.current_trip.current_trip_day.next_trip.days_until_next_trip.last_trip.days_since_last_trip.trip_departure.trip_return.next_reservation.next_reservation_start.total_trips.countries_visited.cities_visited.places_visited.days_travelled.distance_travelled.bucket_list.trip_budget.packing_progress.open_todos.unread_notifications.trips.packing.todos".split("."));
function sr(e, t, n) {
	let r = t ? e.devices?.[t] : void 0;
	return r?.name_by_user || r?.name || n;
}
function cr(e) {
	return [...e.values()].sort((e, t) => e.name.localeCompare(t.name) || e.entryId.localeCompare(t.entryId));
}
var lr = /* @__PURE__ */ new WeakMap(), ur = /* @__PURE__ */ new WeakMap();
function dr(e) {
	let t = e.entities ?? e, n = e.devices ?? e, r = ur.get(t);
	r || (r = /* @__PURE__ */ new WeakMap(), ur.set(t, r));
	let i = r.get(n);
	if (!i) {
		let a = lr.get(t);
		a || (a = e.callWS({ type: "config/entity_registry/list" }).catch(() => null), lr.set(t, a)), i = a.then((t) => t ? function(e, t) {
			let n = /* @__PURE__ */ new Map();
			for (let t of e) {
				let e = t.config_entry_id;
				if (t.platform !== "trek" || !e || t.disabled_by) continue;
				let r = `${e}_`;
				if (!t.unique_id.startsWith(r)) continue;
				let i = t.unique_id.slice(r.length);
				if (!or.has(i)) continue;
				let a = n.get(e);
				a || (a = {
					entryId: e,
					deviceId: null,
					name: e,
					entities: {}
				}, n.set(e, a)), a.deviceId ??= t.device_id ?? null, a.entities[i] = t.entity_id;
			}
			for (let e of n.values()) e.name = sr(t, e.deviceId, e.name);
			return cr(n);
		}(t, e) : function(e) {
			let t = /* @__PURE__ */ new Map();
			for (let n of Object.values(e.entities ?? {})) {
				let r = n?.translation_key, i = n?.device_id;
				if (n?.platform !== "trek" || !r || !or.has(r) || !i) continue;
				let a = e.devices?.[i]?.config_entries?.[0] ?? i, o = t.get(a);
				o || (o = {
					entryId: a,
					deviceId: i,
					name: sr(e, i, a),
					entities: {}
				}, t.set(a, o)), o.entities[r] = n.entity_id;
			}
			return cr(t);
		}(e)), r.set(n, i);
	}
	return i;
}
function ei(e, t) {
	return !e || e.entities !== t.entities || e.devices !== t.devices;
}
// src/styles.ts
var X = o`
  :host {
    display: block;
    --trek-accent: var(--primary-color, #03a9f4);
    --trek-accent-rgb: var(--rgb-primary-color, 3, 169, 244);
    --trek-muted: var(--secondary-text-color, #727272);
    --trek-divider: var(--divider-color, rgba(0, 0, 0, 0.12));
    --trek-gap: 12px;
  }
  ha-card {
    height: 100%;
    box-sizing: border-box;
    padding: 16px;
    display: flex;
    flex-direction: column;
    gap: var(--trek-gap);
    color: var(--primary-text-color, #212121);
  }
  .header {
    display: flex;
    align-items: center;
    gap: 8px;
    margin: 0;
    font-size: var(--ha-font-size-l, 1.25rem);
    font-weight: var(--ha-font-weight-medium, 500);
    line-height: 1.3;
  }
  .header ha-icon {
    color: var(--trek-accent);
    --mdc-icon-size: 22px;
  }
  .muted {
    color: var(--trek-muted);
  }
  .small {
    font-size: var(--ha-font-size-s, 0.875rem);
  }
  .message {
    display: flex;
    gap: 8px;
    align-items: flex-start;
    color: var(--trek-muted);
    margin: 0;
  }
  .message ha-icon {
    flex: none;
    --mdc-icon-size: 20px;
  }
  .message.warning ha-icon {
    color: var(--warning-color, #ffa600);
  }
  .bar {
    position: relative;
    height: 8px;
    border-radius: 4px;
    overflow: hidden;
    background: rgba(var(--trek-accent-rgb), 0.18);
  }
  .bar > span {
    position: absolute;
    inset: 0 auto 0 0;
    border-radius: inherit;
    background: var(--trek-accent);
  }
  .chip {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex: none;
    width: 36px;
    height: 36px;
    border-radius: 50%;
    color: var(--trek-accent);
    background: rgba(var(--trek-accent-rgb), 0.14);
    --mdc-icon-size: 20px;
  }
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .sr-only {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip: rect(0 0 0 0);
    white-space: nowrap;
  }
  .ellipsis {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    min-width: 0;
  }
  button.plain {
    font: inherit;
    color: inherit;
    background: none;
    border: 0;
    padding: 0;
    cursor: pointer;
    text-align: inherit;
  }
  button.plain:focus-visible {
    outline: 2px solid var(--trek-accent);
    outline-offset: 2px;
    border-radius: 8px;
  }
`;
// src/base.ts
function ti(e, t) {
	let n = e[t];
	if (n !== void 0 && typeof n != "string") throw Error(`"${t}" must be a string`);
}
function Z(e, t, n, r) {
	let i = e[t];
	if (i !== void 0 && (typeof i != "number" || !Number.isInteger(i) || i < n || i > r)) throw Error(`"${t}" must be a whole number from ${n} to ${r}`);
}
function ni(e, t, n) {
	e.dispatchEvent(new CustomEvent(t, {
		detail: n,
		bubbles: !0,
		composed: !0
	}));
}
var Q = class extends P {
	static styles = X;
	config;
	accounts;
	_hass;
	pendingAccounts;
	static getConfigElement() {
		return document.createElement("trek-card-editor");
	}
	static stubConfig(e, t) {
		let n = function(e) {
			let t = /* @__PURE__ */ new Set();
			for (let n of Object.values(e?.entities ?? {})) n?.platform === "trek" && n.device_id && t.add(n.device_id);
			return t.size > 1 ? [...t].sort()[0] : void 0;
		}(t);
		return n ? {
			type: e,
			device: n
		} : { type: e };
	}
	setConfig(e) {
		if (!e || typeof e != "object") throw Error("Invalid configuration");
		ti(e, "device"), ti(e, "entry"), ti(e, "title"), this.validate(e), this.config = { ...e }, this.configChanged(), this.requestUpdate();
	}
	validate(e) {}
	set hass(e) {
		let t = this._hass;
		if (this._hass = e, ei(t, e)) {
			let t = dr(e);
			this.pendingAccounts = t, t.then((e) => {
				this.pendingAccounts === t && (this.accounts = e, this.configChanged(), this.requestUpdate());
			});
		}
		(!t || this.changed(t, e)) && (this.stateChanged(t), this.requestUpdate());
	}
	get hass() {
		return this._hass;
	}
	get strings() {
		return F(this._hass);
	}
	get selection() {
		if (this.accounts && this.config) return function(e, t) {
			if (t.device || t.entry) {
				let n = e.find((e) => (!t.device || e.deviceId === t.device) && (!t.entry || e.entryId === t.entry));
				return n ? { account: n } : { error: "not_found" };
			}
			return e.length === 1 ? { account: e[0] } : { error: e.length ? "choose" : "none" };
		}(this.accounts, this.config);
	}
	get account() {
		return this.selection?.account;
	}
	changed(e, t) {
		if (e.locale !== t.locale || e.language !== t.language) return !0;
		let n = this.account;
		return n ? Object.values(n.entities).some((n) => e.states[n] !== t.states[n]) : !1;
	}
	configChanged() {}
	stateChanged(e) {}
	getCardSize() {
		return 3;
	}
	getGridOptions() {
		return {
			columns: 12,
			min_columns: 6,
			rows: "auto"
		};
	}
	message(e, t = "mdi:information-outline", n = !1) {
		return T`<p class="message ${n ? "warning" : ""}" role="status">
      <ha-icon .icon=${t} aria-hidden="true"></ha-icon><span>${e}</span>
    </p>`;
	}
	render() {
		let e = this._hass;
		if (!e || !this.config) return D;
		let t = this.strings, n = this.config.title ?? this.defaultTitle(), r = this.selection, i;
		if (!r) i = this.message(t.loading, "mdi:timer-sand");
		else if (r.error) {
			let e = {
				none: t.noAccount,
				choose: t.chooseAccount,
				not_found: t.accountNotFound
			}[r.error];
			i = this.message(e, "mdi:alert-circle-outline", !0);
		} else i = function(e, t) {
			let n = Object.values(t.entities).map((t) => e.states[t]).filter((e) => e !== void 0);
			return n.length > 0 && n.every((e) => e.state === "unavailable");
		}(e, r.account) ? this.message(t.unavailable, "mdi:cloud-off-outline", !0) : this.renderBody(e, r.account);
		return T`<ha-card>
      ${n ? T`<h2 class="header">
              <ha-icon .icon=${this.icon()} aria-hidden="true"></ha-icon
              >${n}
            </h2>` : D}
      ${i}
    </ha-card>`;
	}
}, ri = 9e5, ii = class extends Q {
	static styles = [X, o`
      .day {
        display: flex;
        flex-direction: column;
        gap: 8px;
      }
      .day + .day {
        padding-top: var(--trek-gap);
        border-top: 1px solid var(--trek-divider);
      }
      .day h3 {
        margin: 0;
        font-size: var(--ha-font-size-s, 0.875rem);
        font-weight: var(--ha-font-weight-medium, 500);
        color: var(--trek-muted);
      }
      li {
        display: flex;
        gap: 12px;
        align-items: center;
      }
      li + li {
        margin-top: 8px;
      }
      .text {
        display: flex;
        flex-direction: column;
        min-width: 0;
        flex: 1;
      }
      .time {
        flex: none;
        font-variant-numeric: tabular-nums;
        text-align: end;
      }
    `];
	bookings;
	failed = !1;
	loadedFor;
	timer;
	request = 0;
	static getStubConfig(e) {
		return Q.stubConfig("custom:trek-bookings-card", e);
	}
	validate(e) {
		Z(e, "days", 1, 365), Z(e, "max_items", 1, 50);
	}
	connectedCallback() {
		super.connectedCallback(), this.timer = setInterval(() => void this.load(), ri), this.loadedFor && this.load();
	}
	disconnectedCallback() {
		super.disconnectedCallback(), clearInterval(this.timer);
	}
	getCardSize() {
		return 2 + Math.min(this.bookings?.length ?? 2, this.maxItems);
	}
	get days() {
		return this.config?.days ?? 14;
	}
	get maxItems() {
		return this.config?.max_items ?? 8;
	}
	configChanged() {
		let e = this.account?.entities.trips, t = `${e}|${this.days}`;
		e && t !== this.loadedFor && (this.loadedFor = t, this.bookings = void 0, this.load());
	}
	stateChanged(e) {
		let t = this.account?.entities.trips;
		e && t && e.states[t] !== this.hass?.states[t] && this.load();
	}
	async load() {
		let e = this.hass, t = this.account?.entities.trips;
		if (!e || !t) return;
		let n = ++this.request, r = /* @__PURE__ */ new Date(), i = new Date(r.getTime() + this.days * 864e5), a = new URLSearchParams({
			start: r.toISOString(),
			end: i.toISOString()
		});
		try {
			let r = await e.callApi("GET", `calendars/${t}?${a}`);
			if (n !== this.request) return;
			this.bookings = ar(r, e), this.failed = !1;
		} catch {
			if (n !== this.request) return;
			this.failed = !0;
		}
		this.requestUpdate();
	}
	defaultTitle() {
		return this.strings.bookingsTitle;
	}
	icon() {
		return "mdi:calendar-clock";
	}
	renderBody(e, t) {
		let n = this.strings;
		if (!t.entities.trips) return this.message(n.noCalendar);
		if (this.failed && !this.bookings) return this.message(n.bookingsError, "mdi:alert-circle-outline", !0);
		if (!this.bookings) return this.message(n.loading, "mdi:timer-sand");
		let r = this.failed ? this.message(n.bookingsStale, "mdi:alert-circle-outline", !0) : D;
		return this.bookings.length ? T`${r}${this.renderBookings(e, this.bookings)}` : T`${r}${this.message(n.noBookings(this.days), "mdi:calendar-blank-outline")}`;
	}
	renderBookings(e, t) {
		let n = this.strings, r = t.slice(0, this.maxItems), i = t.length - r.length;
		return T`
      ${function(e, t) {
			let n = /* @__PURE__ */ new Map();
			for (let r of e) {
				let e = t(r.start);
				n.set(e, [...n.get(e) ?? [], r]);
			}
			return [...n].sort(([e], [t]) => e.localeCompare(t)).map(([e, t]) => ({
				day: e,
				bookings: t
			}));
		}(r, (t) => H(e, t)).map((t) => T`<section class="day">
            <h3>${function(e, t) {
			let n = R(t);
			return n ? new Intl.DateTimeFormat(I(e), {
				weekday: "short",
				day: "numeric",
				month: "short",
				timeZone: z(e, n.allDay)
			}).format(n.date) : "";
		}(e, t.day)}</h3>
            <ul>
              ${t.bookings.map((t) => this.renderBooking(e, t))}
            </ul>
          </section>`)}
      ${i > 0 ? T`<span class="muted small">${n.more(i)}</span>` : D}
    `;
	}
	renderBooking(e, t) {
		let n = this.strings, r = V(e, t.start) || n.allDay, i = [n.types[t.type], t.location].filter(Boolean).join(" · ");
		return T`<li>
      <span class="chip"
        ><ha-icon .icon=${dn(t.type)} aria-hidden="true"></ha-icon
      ></span>
      <span class="text">
        <span class="ellipsis">${t.title}</span>
        <span class="muted small ellipsis">${i}</span>
      </span>
      <span class="time small">${r}</span>
    </li>`;
	}
}, ai = 9e5, oi = class extends Q {
	static styles = [X, o`
      section {
        display: flex;
        flex-direction: column;
        gap: 8px;
      }
      section + section {
        padding-top: var(--trek-gap);
        border-top: 1px solid var(--trek-divider);
      }
      .row {
        display: flex;
        align-items: center;
        gap: 12px;
      }
      .row .text {
        display: flex;
        flex-direction: column;
        flex: 1;
        min-width: 0;
      }
      h3 {
        margin: 0;
        font-size: var(--ha-font-size-m, 1rem);
        font-weight: var(--ha-font-weight-medium, 500);
      }
      .percent {
        font-size: var(--ha-font-size-l, 1.25rem);
        font-weight: var(--ha-font-weight-bold, 600);
        font-variant-numeric: tabular-nums;
      }
      li {
        display: flex;
        align-items: baseline;
        gap: 8px;
        padding: 2px 0;
      }
      li ha-icon {
        --mdc-icon-size: 16px;
        color: var(--trek-muted);
        align-self: center;
      }
      li .due {
        margin-inline-start: auto;
        flex: none;
      }
    `];
	items = {};
	failed = !1;
	timer;
	request = 0;
	static getStubConfig(e) {
		return Q.stubConfig("custom:trek-packing-card", e);
	}
	validate(e) {
		Z(e, "max_items", 1, 50);
	}
	connectedCallback() {
		super.connectedCallback(), this.timer = setInterval(() => void this.load(), ai);
	}
	disconnectedCallback() {
		super.disconnectedCallback(), clearInterval(this.timer);
	}
	get maxItems() {
		return this.config?.max_items ?? 5;
	}
	configChanged() {
		this.items = {}, this.load();
	}
	stateChanged(e) {
		let t = this.account;
		e && t && [
			"packing",
			"todos",
			"packing_progress",
			"open_todos"
		].some((n) => {
			let r = t.entities[n];
			return r && e.states[r] !== this.hass?.states[r];
		}) && this.load();
	}
	async load() {
		let e = this.hass, t = this.account;
		if (!e || !t) return;
		let n = ++this.request, r = ["packing", "todos"].filter((e) => t.entities[e]), i = await Promise.allSettled(r.map((n) => e.callWS({
			type: "todo/item/list",
			entity_id: t.entities[n]
		})));
		if (n !== this.request) return;
		let a = {};
		this.failed = !1, i.forEach((e, t) => {
			e.status === "fulfilled" ? a[r[t]] = e.value.items : this.failed = !0;
		}), this.items = a, this.requestUpdate();
	}
	defaultTitle() {
		return this.strings.packingTitle;
	}
	icon() {
		return "mdi:bag-checked";
	}
	getCardSize() {
		return 5;
	}
	renderBody(e, t) {
		let n = this.strings, r = function(e, t) {
			let n = [
				"packing_progress",
				"open_todos",
				"packing",
				"todos"
			].every((e) => !t.entities[e]), r = W(e, t, "packing_progress"), i = W(e, t, "packing"), a = W(e, t, "todos"), o = J(r?.attributes.packed), s = J(r?.attributes.total), c = { entityId: t.entities.packing };
			return o !== void 0 && s !== void 0 ? (c.done = o, c.total = s, c.open = s - o) : c.open = K(i), {
				unsupported: n,
				packing: c,
				todos: {
					entityId: t.entities.todos,
					open: K(W(e, t, "open_todos")) ?? K(a)
				}
			};
		}(e, t);
		if (r.unsupported) return this.message(n.needsOAuth, "mdi:lock-outline");
		let i = rr(r.packing, this.items.packing), a = rr(r.todos, this.items.todos);
		return T`
      ${this.renderList(e, "packing", i)}
      ${this.renderList(e, "todos", a)}
      ${this.failed ? this.message(n.itemsError, "mdi:alert-circle-outline", !0) : D}
    `;
	}
	renderList(e, t, n) {
		let r = this.strings;
		if (!n.entityId && n.total === void 0 && n.open === void 0) return D;
		let i = t === "packing", a = i ? r.packing : r.todos, o = n.total !== void 0 && n.done !== void 0, s = o && n.total ? Math.round(n.done / n.total * 100) : 0, c = o ? (i ? r.packedOf : r.doneOf)(n.done, n.total) : n.open === void 0 ? "" : r.openCount(n.open), l = (this.items[t] ?? []).filter((e) => e.status === "needs_action"), u = l.slice(0, this.maxItems), d = this.items[t] !== void 0 && !l.length;
		return T`<section aria-label=${a}>
      <div class="row">
        <span class="chip"
          ><ha-icon
            .icon=${i ? "mdi:bag-suitcase" : "mdi:checkbox-marked-circle-outline"}
            aria-hidden="true"
          ></ha-icon
        ></span>
        <span class="text">
          <h3>${a}</h3>
          <span class="muted small">${c}</span>
        </span>
        ${o ? T`<span class="percent">${s}%</span>` : D}
      </div>
      ${o ? T`<div
              class="bar"
              role="progressbar"
              aria-label=${a}
              aria-valuemin="0"
              aria-valuemax="100"
              aria-valuenow=${s}
              aria-valuetext=${c}
            >
              <span style="width: ${s}%"></span>
            </div>` : D}
      ${d ? T`<span class="muted small"
              >${i ? r.allPacked : r.allDone}</span
            >` : D}
      ${u.length ? T`<ul aria-label=${i ? r.toPack : r.openTodos}>
              ${u.map((t) => T`<li>
                    <ha-icon
                      icon="mdi:checkbox-blank-outline"
                      aria-hidden="true"
                    ></ha-icon>
                    <span class="ellipsis">${t.summary}</span>
                    ${t.due ? T`<span class="due muted small"
                            >${r.due} ${B(e, t.due, !1)}</span
                          >` : D}
                  </li>`)}
            </ul>` : D}
      ${l.length > u.length ? T`<span class="muted small"
              >${r.more(l.length - u.length)}</span
            >` : D}
    </section>`;
	}
}, 
// src/cards/stats.ts
si = class extends Q {
	static styles = [X, o`
      /* Rows fill the width, so a lone tile on a narrow card spans the row. */
      .tiles {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
      }
      button.tile {
        box-sizing: border-box;
        flex: 1 1
          calc((100% - (var(--trek-cols, 4) - 1) * 8px) / var(--trek-cols, 4));
        min-width: 88px;
        display: flex;
        flex-direction: column;
        align-items: flex-start;
        gap: 2px;
        padding: 12px;
        border-radius: var(--ha-card-border-radius, 12px);
        background: rgba(var(--trek-accent-rgb), 0.08);
      }
      .tile ha-icon {
        color: var(--trek-accent);
        --mdc-icon-size: 20px;
        margin-bottom: 4px;
      }
      .value {
        font-size: var(--ha-font-size-xl, 1.375rem);
        font-weight: var(--ha-font-weight-bold, 600);
        font-variant-numeric: tabular-nums;
        line-height: 1.2;
      }
    `];
	static getStubConfig(e) {
		return Q.stubConfig("custom:trek-stats-card", e);
	}
	defaultTitle() {
		return this.strings.statsTitle;
	}
	icon() {
		return "mdi:earth";
	}
	renderBody(e, t) {
		let n = function(e, t) {
			let n = [];
			for (let r of tr) {
				let i = W(e, t, r);
				if (!i) continue;
				let a = q(i.attributes.unit_of_measurement);
				n.push({
					key: r,
					entityId: i.entity_id,
					value: K(i),
					unit: r === "distance_travelled" ? a : void 0,
					icon: nr[r]
				});
			}
			return n;
		}(e, t);
		return n.length ? T`<div class="tiles" style="--trek-cols: ${Math.ceil(n.length / Math.ceil(n.length / 4))}">
      ${n.map((t) => this.renderTile(e, t))}
    </div>` : this.message(this.strings.noStats);
	}
	renderTile(e, t) {
		let n = this.strings.stats[t.key], r = t.value === void 0 ? "–" : U(e, t.value, { maximumFractionDigits: 0 }), i = t.unit ? ` ${t.unit}` : "";
		return T`<button
      class="plain tile"
      type="button"
      @click=${() => ni(this, "hass-more-info", { entityId: t.entityId })}
    >
      <ha-icon .icon=${t.icon} aria-hidden="true"></ha-icon>
      <span class="value">${r}${i}</span>
      <span class="muted small">${n}</span>
    </button>`;
	}
}, 
// src/cards/trip.ts
ci = 6e4, li = class extends Q {
	static styles = [X, o`
      .hero {
        display: flex;
        flex-direction: column;
        gap: 4px;
      }
      .eyebrow {
        text-transform: uppercase;
        letter-spacing: 0.06em;
        font-size: var(--ha-font-size-xs, 0.75rem);
        font-weight: var(--ha-font-weight-bold, 600);
        color: var(--trek-muted);
      }
      .name {
        margin: 0;
        font-size: var(--ha-font-size-2xl, 1.5rem);
        font-weight: var(--ha-font-weight-bold, 600);
        line-height: 1.25;
        overflow-wrap: anywhere;
      }
      .countdown {
        display: flex;
        align-items: baseline;
        gap: 8px;
        flex-wrap: wrap;
      }
      .big {
        font-size: var(--ha-font-size-3xl, 2rem);
        font-weight: var(--ha-font-weight-bold, 600);
        line-height: 1.1;
      }
      .progress {
        display: flex;
        flex-direction: column;
        gap: 6px;
      }
      .progress .labels {
        display: flex;
        justify-content: space-between;
        gap: 8px;
      }
      .facts {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
        gap: 8px 16px;
        margin: 0;
      }
      .facts dt {
        font-size: var(--ha-font-size-xs, 0.75rem);
        color: var(--trek-muted);
      }
      .facts dd {
        margin: 0;
        display: flex;
        flex-direction: column;
        font-weight: var(--ha-font-weight-medium, 500);
      }
      .facts dd span {
        white-space: nowrap;
      }
      .booking {
        display: flex;
        gap: 12px;
        align-items: center;
        padding-top: var(--trek-gap);
        border-top: 1px solid var(--trek-divider);
      }
      .booking .text {
        display: flex;
        flex-direction: column;
        min-width: 0;
      }
    `];
	timer;
	static getStubConfig(e) {
		return Q.stubConfig("custom:trek-trip-card", e);
	}
	connectedCallback() {
		super.connectedCallback(), this.timer = setInterval(() => this.requestUpdate(), ci);
	}
	disconnectedCallback() {
		super.disconnectedCallback(), clearInterval(this.timer);
	}
	getCardSize() {
		return 4;
	}
	defaultTitle() {
		return "";
	}
	icon() {
		return "mdi:bag-suitcase";
	}
	renderBody(e, t) {
		let n = this.strings, r = function(e, t) {
			let n = G(W(e, t, "trip_status")), r = W(e, t, "current_trip"), i = W(e, t, "next_trip"), a = { mode: "none" };
			if (G(r) !== void 0 && n !== "upcoming") {
				a.mode = "current", a.name = G(r), a.start = q(r.attributes.start_date), a.end = q(r.attributes.end_date), a.entityId = r.entity_id;
				let n = W(e, t, "current_trip_day");
				a.day = K(n), a.daysTotal = J(n?.attributes.days_total), a.day !== void 0 && a.daysTotal && (a.progress = Math.min(1, Math.max(0, a.day / a.daysTotal)));
			} else G(i) !== void 0 && (a.mode = "upcoming", a.name = G(i), a.start = q(i.attributes.start_date), a.end = q(i.attributes.end_date), a.entityId = i.entity_id, a.daysUntil = un(W(e, t, "days_until_next_trip")));
			if (a.mode === "none") {
				let n = G(W(e, t, "last_trip")), r = un(W(e, t, "days_since_last_trip"));
				return n !== void 0 && r !== void 0 && (a.lastTrip = n, a.daysSince = r), a;
			}
			a.departure = G(W(e, t, "trip_departure")), a.return = G(W(e, t, "trip_return"));
			let o = W(e, t, "trip_budget"), s = K(o);
			s !== void 0 && (a.budget = {
				amount: s,
				currency: q(o.attributes.unit_of_measurement)
			});
			let c = W(e, t, "next_reservation"), l = G(c), u = q(c?.attributes.start) ?? G(W(e, t, "next_reservation_start"));
			return l !== void 0 && u && (a.nextBooking = {
				title: l,
				type: er(c.attributes.type),
				start: u,
				end: q(c.attributes.end),
				location: q(c.attributes.location),
				status: q(c.attributes.status),
				trip: q(c.attributes.trip)
			}), a;
		}(e, t);
		if (r.mode === "none") return T`<div class="hero">
        <span class="eyebrow">${n.tripTitle}</span>
        <p class="name">${n.noTrip}</p>
        ${r.lastTrip !== void 0 && r.daysSince !== void 0 ? T`<span class="muted"
                >${n.sinceLastTrip(r.daysSince, r.lastTrip)}</span
              >` : D}
        <span class="muted">${n.noTripHint}</span>
      </div>`;
		let i = function(e, t, n) {
			let r = R(t), i = R(n);
			return !r || !i ? B(e, t) || B(e, n) : new Intl.DateTimeFormat(I(e), {
				day: "numeric",
				month: "short",
				year: "numeric",
				timeZone: z(e, r.allDay && i.allDay)
			}).formatRange(r.date, i.date);
		}(e, r.start, r.end), a;
		if (r.mode === "current") {
			let e = Math.round((r.progress ?? 0) * 100);
			a = r.day !== void 0 && r.daysTotal ? T`<div class="progress">
              <div class="labels">
                <span class="big">${n.dayOf(r.day, r.daysTotal)}</span>
              </div>
              <div
                class="bar"
                role="progressbar"
                aria-label=${n.tripProgress}
                aria-valuemin="0"
                aria-valuemax=${r.daysTotal}
                aria-valuenow=${r.day}
                aria-valuetext=${n.dayOf(r.day, r.daysTotal)}
              >
                <span style="width: ${e}%"></span>
              </div>
            </div>` : D;
		} else {
			let e = r.daysUntil, t = e === void 0 ? "" : e <= 0 ? n.today : e === 1 ? n.tomorrow : n.inDays(e);
			a = t ? T`<div class="countdown"><span class="big">${t}</span></div>` : D;
		}
		let o = /* @__PURE__ */ new Date(), s = (t) => [B(e, t, !function(e, t, n) {
			let r = H(e, t);
			return r !== "" && r.slice(0, 4) === H(e, n.toISOString()).slice(0, 4);
		}(e, t, o)), V(e, t)], c = [
			r.departure ? [n.departure, ...s(r.departure)] : void 0,
			r.return ? [n.return, ...s(r.return)] : void 0,
			r.budget ? [
				n.budget,
				function(e, t, n) {
					if (typeof n == "string" && /^[A-Z]{3}$/.test(n)) return U(e, t, {
						style: "currency",
						currency: n,
						maximumFractionDigits: 0
					});
					let r = U(e, t, { maximumFractionDigits: 0 });
					return typeof n == "string" && n ? `${r} ${n}` : r;
				}(e, r.budget.amount, r.budget.currency),
				""
			] : void 0
		].filter((e) => e !== void 0);
		return T`
      <div class="hero">
        <span class="eyebrow"
          >${r.mode === "current" ? n.currentTrip : n.nextTrip}</span
        >
        <p class="name">${r.name}</p>
        ${i ? T`<span class="muted">${i}</span>` : D}
      </div>
      ${a}
      ${c.length ? T`<dl class="facts">
              ${c.map(([e, t, n]) => T`<div>
                    <dt>${e}</dt>
                    <dd>
                      <span>${t}</span>${n ? T`<span class="muted small">${n}</span>` : D}
                    </dd>
                  </div>`)}
            </dl>` : D}
      ${r.nextBooking ? this.renderBooking(e, r.nextBooking) : D}
    `;
	}
	renderBooking(e, t) {
		let n = this.strings, r = [B(e, t.start, !1), V(e, t.start)].filter(Boolean).join(" "), i = function(e, t, n) {
			let r = R(t);
			if (!r) return "";
			let i = (r.date.getTime() - n.getTime()) / 1e3, a = new Intl.RelativeTimeFormat(I(e), { numeric: "auto" });
			for (let [e, t] of [
				["day", 86400],
				["hour", 3600],
				["minute", 60]
			]) if (Math.abs(i) >= t) return a.format(Math.round(i / t), e);
			return a.format(0, "minute");
		}(e, t.start, /* @__PURE__ */ new Date());
		return T`<div class="booking">
      <span class="chip"
        ><ha-icon .icon=${dn(t.type)} aria-hidden="true"></ha-icon
      ></span>
      <div class="text">
        <span class="muted small"
          >${n.nextBooking} · ${n.types[t.type]}</span
        >
        <span class="ellipsis">${t.title}</span>
        <span class="muted small"
          >${r}
          (${i})${t.location ? T` · ${t.location}` : D}</span
        >
      </div>
    </div>`;
	}
}, 
// src/editor.ts
ui = {
	"custom:trek-bookings-card": [[
		"days",
		14,
		1,
		365
	], [
		"max_items",
		8,
		1,
		50
	]],
	"custom:trek-packing-card": [[
		"max_items",
		5,
		1,
		50
	]]
}, di = {
	"custom:trek-bookings-card": "bookingsTitle",
	"custom:trek-packing-card": "packingTitle",
	"custom:trek-stats-card": "statsTitle"
}, ea = class extends P {
	static styles = o`
    :host {
      display: block;
    }
    form {
      display: grid;
      gap: 16px;
    }
    label {
      display: grid;
      gap: 4px;
      font-size: var(--ha-font-size-s, 0.875rem);
      color: var(--secondary-text-color);
    }
    select,
    input {
      font: inherit;
      font-size: var(--ha-font-size-m, 1rem);
      color: var(--primary-text-color);
      background: var(
        --input-fill-color,
        var(--secondary-background-color, transparent)
      );
      border: 1px solid
        var(--input-outlined-idle-border-color, var(--divider-color));
      border-radius: var(--ha-border-radius-sm, 4px);
      padding: 10px 12px;
      min-height: 44px;
      box-sizing: border-box;
      width: 100%;
    }
    select:focus-visible,
    input:focus-visible {
      outline: 2px solid var(--primary-color);
      outline-offset: 1px;
    }
    .row {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
      gap: 16px;
    }
    p {
      margin: 0;
      color: var(--secondary-text-color);
      font-size: var(--ha-font-size-s, 0.875rem);
    }
  `;
	config;
	accounts = [];
	_hass;
	pendingAccounts;
	set hass(e) {
		let t = this._hass, n = t?.locale !== e.locale;
		if (this._hass = e, ei(t, e)) {
			let t = dr(e);
			this.pendingAccounts = t, t.then((e) => {
				this.pendingAccounts === t && (this.accounts = e, this.requestUpdate());
			});
		}
		n && this.requestUpdate();
	}
	get hass() {
		return this._hass;
	}
	setConfig(e) {
		this.config = { ...e }, this.requestUpdate();
	}
	update_(e) {
		let t = {
			...this.config,
			...e
		};
		for (let [n, r] of Object.entries(e)) (r === void 0 || r === "" && n !== "title") && delete t[n];
		this.config = t, ni(this, "config-changed", { config: t }), this.requestUpdate();
	}
	selectAccount(e) {
		let t = e.target.value, n = this.accounts.find((e) => (e.deviceId ?? `entry:${e.entryId}`) === t);
		this.update_({
			device: n?.deviceId ?? void 0,
			entry: n && !n.deviceId ? n.entryId : void 0
		});
	}
	setNumber(e, t, n, r) {
		let i = r.target;
		if (i.value === "") {
			this.update_({ [e]: void 0 });
			return;
		}
		let a = Number(i.value);
		Number.isInteger(a) && a >= t && a <= n && this.update_({ [e]: a });
	}
	render() {
		if (!this.config) return D;
		let e = F(this._hass), t = this.config.device ?? (this.config.entry ? `entry:${this.config.entry}` : ""), n = ui[this.config.type] ?? [], r = di[this.config.type];
		return T`<form @submit=${(e) => e.preventDefault()}>
      <label
        >${e.account}
        <select @change=${this.selectAccount}>
          <option value="" ?selected=${!t}>${e.automatic}</option>
          ${this.accounts.map((e) => {
			let n = e.deviceId ?? `entry:${e.entryId}`;
			return T`<option .value=${n} ?selected=${n === t}>
              ${e.name}
            </option>`;
		})}
        </select>
      </label>
      <label
        >${e.title}
        <input
          type="text"
          .value=${this.config.title ?? ""}
          placeholder=${r && this.config.title === void 0 ? e[r] : ""}
          @change=${(e) => this.update_({ title: e.target.value })}
        />
      </label>
      ${n.length ? T`<div class="row">
              ${n.map(([t, n, r, i]) => T`<label
                    >${t === "days" ? e.days : e.maxItems}
                    <input
                      type="number"
                      inputmode="numeric"
                      min=${r}
                      max=${i}
                      step="1"
                      placeholder=${n}
                      .value=${this.config[t] === void 0 ? "" : String(this.config[t])}
                      @change=${(e) => this.setNumber(t, r, i, e)}
                    />
                  </label>`)}
            </div>` : D}
      <p>${e.editorHelp}</p>
    </form>`;
	}
};
function $(e, t) {
	return {
		type: "heading",
		heading: e,
		icon: t
	};
}
async function ta(e, t) {
	let n = F(t), r = (await dr(t)).filter((t) => (!e.device || t.deviceId === e.device) && (!e.entry || t.entryId === e.entry));
	return r.length ? {
		title: n.dashboardTitle,
		views: r.map((e, n) => function(e, t, n, r) {
			let i = F(e), a = (e, n = {}) => {
				var r;
				return {
					type: `custom:${e}`,
					...(r = t).deviceId ? { device: r.deviceId } : { entry: r.entryId },
					...n
				};
			}, o = [{
				type: "grid",
				cards: [
					$(i.tripTitle, "mdi:bag-suitcase"),
					a("trek-trip-card"),
					...t.entities.trips ? [a("trek-bookings-card")] : []
				]
			}, {
				type: "grid",
				cards: [$(i.map, "mdi:map"), {
					type: "map",
					geo_location_sources: [{
						source: "trek",
						label_mode: "icon"
					}, {
						source: "trek_transport",
						label_mode: "icon",
						focus: !1
					}],
					auto_fit: !0,
					grid_options: { columns: "full" }
				}]
			}];
			return [
				"packing_progress",
				"open_todos",
				"packing",
				"todos"
			].some((e) => t.entities[e]) && o.push({
				type: "grid",
				cards: [$(i.packingTitle, "mdi:bag-checked"), a("trek-packing-card", { title: "" })]
			}), o.push({
				type: "grid",
				cards: [$(i.statistics, "mdi:earth"), a("trek-stats-card", { title: "" })]
			}), t.entities.trips && o.push({
				type: "grid",
				cards: [$(i.calendar, "mdi:calendar"), {
					type: "calendar",
					entities: [t.entities.trips],
					initial_view: "listWeek",
					grid_options: { columns: "full" }
				}]
			}), {
				title: r ? i.dashboardTitle : t.name,
				path: r ? "trek" : function(e, t) {
					let n = e.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
					return n ? `${n}-${t + 1}` : `trek-${t + 1}`;
				}(t.name, n),
				...r ? { icon: "mdi:bag-suitcase" } : {},
				type: "sections",
				max_columns: 3,
				sections: o
			};
		}(t, e, n, r.length === 1))
	} : {
		title: n.dashboardTitle,
		views: [{
			title: n.dashboardTitle,
			path: "trek",
			cards: [{
				type: "markdown",
				content: n.noAccount
			}]
		}]
	};
}
var na = class extends HTMLElement {
	static async generate(e, t) {
		return ta(e, t);
	}
};
// src/index.ts
function ra(e) {
	let t = new URL(e).searchParams.get("v");
	return t ? /^(.+)-[0-9a-f]{12}$/.exec(t)?.[1] ?? t : "unknown";
}
var ia = ra(import.meta.url), aa = "https://github.com/DevSecNinja/home-assistant-trek/blob/main/docs/dashboard.md", oa = [
	["trek-trip-card", li],
	["trek-bookings-card", ii],
	["trek-stats-card", si],
	["trek-packing-card", oi],
	["trek-card-editor", ea],
	["ll-strategy-dashboard-trek", na]
], sa = [
	{
		type: "trek-trip-card",
		name: "TREK trip",
		description: "The current trip, or else the next one, with a countdown and the next booking."
	},
	{
		type: "trek-bookings-card",
		name: "TREK bookings",
		description: "Timeline of upcoming flights, trains, hotels and other bookings."
	},
	{
		type: "trek-stats-card",
		name: "TREK statistics",
		description: "Countries, cities, places, days and distance travelled."
	},
	{
		type: "trek-packing-card",
		name: "TREK packing",
		description: "Packing and to-do progress of the trip, with the open items."
	}
];
function ca(e = window) {
	for (let [e, t] of oa) customElements.get(e) || customElements.define(e, t);
	let t = e.customCards ??= [];
	for (let e of sa) t.some((t) => t.type === e.type) || t.push({
		...e,
		preview: !0,
		documentationURL: aa
	});
	let n = F(), r = e.customStrategies ??= [];
	r.some((e) => e.type === "trek") || r.push({
		type: "trek",
		strategyType: "dashboard",
		name: n.strategyName,
		description: n.strategyDescription,
		documentationURL: aa
	});
}
ca(), console.info(`%c TREK-CARDS %c ${ia} `, "color: white; background: #0f766e; font-weight: 700", "");
export { oa as ELEMENTS, ia as VERSION, ca as register, ra as versionFromUrl };
