"""SysAgent – Oberfläche für die Demo.

Start lokal:            streamlit run app.py
Mit Demo-API (nur erfundene Test-Tickets):   ALLOW_REMOTE=1 streamlit run app.py
"""
from __future__ import annotations

import html
import json
import os
import socket
from urllib.parse import urlparse

import streamlit as st

from agent import audit, config, guard, providers
from agent.llm import LLMError, make_llm
from agent.pipeline import Agent
from compare import je_1000
from eval import _pct, datenort, kosten_text

st.set_page_config(page_title="SysAgent – Prototyp für SysTec", page_icon="🛠️", layout="wide",
                   initial_sidebar_state="expanded")

esc = html.escape  # alles, was aus Tickets oder Modellausgaben stammt, wird vor dem Einbau in HTML maskiert

# Gestaltung: Farben kommen aus .streamlit/config.toml, hier nur Abstände, Karten und Kennzeichnungen.
# Ausgelegt auf kleine Bildschirme (ab ca. 1024 px Breite): nichts steht nebeneinander, was nicht umbrechen kann.
st.markdown("""
<style>
.block-container, [data-testid="stMainBlockContainer"] {padding: 1.6rem 2.2rem 2rem; max-width: 1180px;}
@media (max-width: 1100px) {.block-container, [data-testid="stMainBlockContainer"] {padding: 1.2rem 1rem 2rem;}}
section[data-testid="stSidebar"][aria-expanded="true"] {width: 272px !important; min-width: 272px !important;}
[data-testid="stSidebarUserContent"] {padding-top: 0;}

/* Seitenleiste */
.sb-title {font-size: 18px; font-weight: 700; margin: 0 0 6px;}
.sb-card {display: flex; align-items: center; justify-content: space-between; gap: 8px;
          background: #1b2b52; border-radius: 10px; padding: 10px 12px; margin: 0 0 8px;}
.sb-card.gruen {background: #22744a;}
.sb-card.rot {background: #6b1f1f;}
.sb-k {font-size: 12px; color: #b9c3d9;}
.sb-card.gruen .sb-k {color: #d6f0df;}
.sb-v {font-size: 15px; font-weight: 700; color: #ffffff; line-height: 1.3;}
.sb-icon {color: #ffffff; flex: none; opacity: .9;}
.dot-ok {color: #6fdc9b;} .dot-nein {color: #ff8a80;}
.pill {display: inline-block; padding: 2px 8px; border-radius: 6px; font-size: 11.5px; font-weight: 600;
       margin-top: 6px; line-height: 1.5;}
.p-lokal {background: #d7f0e0; color: #11592f;} .p-demo {background: #ffe6a8; color: #6e4500;}
.p-mock {background: #e3e6ec; color: #3d4757;}
.p-aus {background: transparent; color: #9aa6c0; border: 1px dashed #4a5b85; font-weight: 500;}
.sb-foot {font-size: 12px; color: #8d99b5; margin-top: 18px;}
section[data-testid="stSidebar"] [data-testid="stMetricValue"] {font-size: 2rem; font-weight: 700;}
section[data-testid="stSidebar"] [data-testid="stMetricLabel"] p {font-size: 12.5px; color: #c3cce0;}

/* Kopf */
.app-title {font-size: 1.75rem; font-weight: 700; line-height: 1.15; margin: 0;}
.app-sub {color: #5b6573; font-size: 13.5px; margin: 2px 0 6px;}

/* Ticket */
.ticket {background: #ffffff; border: 1px solid #dfe5ee; border-radius: 12px; padding: 12px 16px; margin: 2px 0 6px;}
.t-meta {color: #5b6573; font-size: 12.5px;}
.t-subj {font-weight: 700; font-size: 16px; margin: 2px 0;}
.t-text {font-size: 14px; color: #27324a;}

/* Kennzahlen als kleine Kacheln, die auf schmalen Bildschirmen umbrechen */
.st-key-kpis [data-testid="stMetric"] > div, .st-key-kennzahlen [data-testid="stMetric"] > div {background: #ffffff; padding: 7px 14px !important;}
.st-key-kpis [data-testid="stMetricValue"], .st-key-kennzahlen [data-testid="stMetricValue"] {padding-bottom: 0;}
.st-key-kpis [data-testid="stMetricValue"], .st-key-kennzahlen [data-testid="stMetricValue"] {font-size: 1.05rem; font-weight: 700;}
.st-key-kpis [data-testid="stMetricLabel"] p, .st-key-kennzahlen [data-testid="stMetricLabel"] p {font-size: 12px; color: #5b6573;}

/* Ablauf: eine Zeile je Schritt */
.steps {display: flex; flex-direction: column; gap: 5px; margin: 8px 0 6px;}
.step {display: grid; grid-template-columns: 70px 1fr auto; gap: 10px; align-items: baseline; font-size: 14px;}
.badge {display: inline-block; text-align: center; padding: 2px 0; border-radius: 999px; font-size: 11.5px; font-weight: 700;}
.b-ok {background: #e3f4e8; color: #11703a;} .b-info {background: #e7eefb; color: #1f4fa8;}
.b-warn {background: #fff1d1; color: #8a5a00;} .b-block {background: #fde3e1; color: #b3261e;}
.b-skip {background: #eef0f3; color: #5b6573;}
.st-x {color: #5b6573;}
.ms {color: #8a93a1; font-size: 12px; white-space: nowrap;}

/* Vorgeschlagene Aktion */
.st-key-aktion-wartet, .st-key-aktion-ok, .st-key-aktion-block, .st-key-aktion-ab {border-radius: 12px; padding: 12px 16px 16px;}
.st-key-aktion-wartet {background: #fdeeec; border: 1px solid #f2bcb5;}
.st-key-aktion-ok {background: #e6f4ea; border: 1px solid #b5dcc2;}
.st-key-aktion-block {background: #fde3e1; border: 1px solid #f0a9a2;}
.st-key-aktion-ab {background: #eef0f3; border: 1px solid #d5dae2;}
.st-key-aktion-wartet button[data-testid="stBaseButton-primary"] {background: #d33b2c; border-color: #d33b2c; color: #ffffff;}
.st-key-aktion-wartet button[data-testid="stBaseButton-primary"]:hover {background: #b52f22; border-color: #b52f22;}
.ak-k {color: #5b6573; font-size: 12.5px;}
.ak-n {font-weight: 700; font-size: 16px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; margin: 2px 0; word-break: break-word;}
.ak-g {font-size: 13.5px; color: #27324a;}

.foot {color: #8a93a1; font-size: 12px; margin-top: 28px;}
</style>""", unsafe_allow_html=True)

BADGE = {"ok": ("OK", "b-ok"), "info": ("INFO", "b-info"), "warn": ("PRÜFEN", "b-warn"),
         "block": ("GESTOPPT", "b-block"), "skip": ("–", "b-skip")}
ROUTE_LABEL = {"regel": "Standardfall per Regel – ohne KI", "quarantaene": "Quarantäne – manuelle Prüfung",
               "manuell": "Manuell – Versand blockiert (Egress-Prüfung)"}
TYP_LABEL = {"schreiben": "schreibend", "lesen": "lesend", "intern": "intern"}

# Auswählbare Anbieter. STACKIT ist vorbereitet, aber ohne Zugang – nur als Hinweis sichtbar, nicht wählbar.
ANBIETER = {"local": "Lokal (Ollama)", "openrouter": "Demo: OpenRouter (gpt-oss-20b)", "mock": "Mock (nur Test, keine KI)"}
STATUS = {"local": ("p-lokal", "Lokal – nichts verlässt den Rechner"),
          "openrouter": ("p-demo", "Demo: OpenRouter – nur synthetische, maskierte Daten"),
          "mock": ("p-mock", "MOCK – Schlüsselwort-Attrappe, keine KI")}
PRODUKTIV = "Produktiv: STACKIT eu01 / SysTec-RZ – Zugang ausstehend"
TICKET_LABEL = "Ticket aus dem Support-Postfach"

# Symbole (Lucide, ISC-Lizenz) – eingebettet, damit die Seite auch ohne Internet vollständig ist
_SVG = ('<svg class="sb-icon" width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{}</svg>')
ICON_OFFLINE = _SVG.format('<path d="M12 20h.01"/><path d="M8.5 16.43a5 5 0 0 1 7 0"/><path d="M2 8.82a15 15 0 0 1 '
                           '4.17-2.65"/><path d="M10.66 5c4.01-.36 8.14.9 11.34 3.76"/><path d="M16.85 11.25a10 10 0 '
                           '0 1 2.22 1.68"/><path d="M5 12.86a10 10 0 0 1 5.17-2.69"/><path d="m2 2 20 20"/>')
ICON_ONLINE = _SVG.format('<path d="M12 20h.01"/><path d="M2 8.82a15 15 0 0 1 20 0"/><path d="M5 12.86a10 10 0 0 1 '
                          '14 0"/><path d="M8.5 16.43a5 5 0 0 1 7 0"/>')


def internet_verbunden() -> bool:
    try:
        socket.create_connection(("1.1.1.1", 53), timeout=0.6).close()
        return True
    except OSError:
        return False


@st.cache_resource
def get_agent(backend: str, model: str | None) -> Agent:
    return Agent(make_llm(backend, model))


@st.cache_data(ttl=60, show_spinner=False)
def remote_verfuegbar(backend: str, model: str | None) -> tuple[bool, str]:
    """Remote: Modell-Liste nicht bei jedem Klick neu abfragen."""
    return get_agent(backend, model).llm.available()


@st.cache_data
def load_tickets() -> list[dict]:
    return json.loads((config.DATA_DIR / "tickets.json").read_text(encoding="utf-8"))


def remote_sperre(profil: providers.Profile | None) -> str:
    """Grund, warum ein Remote-Profil gesperrt ist ("" = frei). Einmal je Sitzung ins Audit-Log."""
    if profil is None or not profil.remote:
        return ""
    d = guard.check_remote(profil.host, urlparse(profil.base_url).scheme)
    if d.erlaubt:
        return ""
    if not st.session_state.get(f"gesperrt-{profil.name}"):
        st.session_state[f"gesperrt-{profil.name}"] = True
        audit.write("-", "Remote-Freigabe", "blockiert", {"grund": d.grund, "quelle": "Oberfläche"},
                    kontext={"provider": profil.name, "region": profil.region, "remote": True, "egress_check": "n/a"})
    return d.grund


def html_block(inhalt: str, ziel=st) -> None:
    ziel.markdown(inhalt, unsafe_allow_html=True)


for key, start in (("results", {}), ("ki_aufrufe", 0), ("extern_aufrufe", 0)):
    st.session_state.setdefault(key, start)

# ---------------- Seitenleiste: Betriebsstatus ----------------
with st.sidebar:
    html_block('<div class="sb-title">Betriebsstatus</div>')
    karten = st.container()  # Statuskarten – gefüllt, sobald Anbieter und Modell feststehen
    zahlen = st.container()  # Zähler – erst am Seitenende gefüllt, damit sie das gerade verarbeitete Ticket enthalten

    start = config.PROVIDER if config.PROVIDER in ANBIETER else "local"
    backend = st.selectbox("Modell-Anbieter", list(ANBIETER), index=list(ANBIETER).index(start),
                           format_func=ANBIETER.get)
    html_block(f'<span class="pill p-aus">{PRODUKTIV}</span>')

    profil = providers.get(backend) if backend != "mock" else None
    remote = bool(profil and profil.remote)
    vorgabe = (os.environ.get("AGENT_MODEL") if backend == "local" else None) or (profil.model if profil else "–")
    with st.expander("Modell und Endpunkt"):
        model = st.text_input("Modell", vorgabe, disabled=backend != "local")
        if profil:
            st.caption(f"Endpunkt: {profil.base_url}" + (" – nur lokale Adressen erlaubt" if not remote else
                                                           " – Host-Allowlist, HTTPS, Egress-Prüfung"))
    modell_arg = model if backend == "local" else None  # Remote: Modell fest aus dem Profil
    if st.button("Status aktualisieren", width="stretch"):
        remote_verfuegbar.clear()
    html_block('<div class="sb-foot">Prototyp · Yunze Han</div>')

    agent, ok, msg = None, False, ""
    sperre = remote_sperre(profil)
    with karten:
        online = internet_verbunden()
        if online:
            unter = {"local": "Modell läuft trotzdem lokal", "openrouter": "nötig für die Demo-API",
                     "mock": "Mock braucht kein Netz"}[backend]
            html_block(f'<div class="sb-card"><div><div class="sb-v">Internet: verbunden</div>'
                       f'<div class="sb-k">{unter}</div></div>{ICON_ONLINE}</div>')
        else:
            unter = {"local": "alles läuft lokal", "openrouter": "Demo-API nicht erreichbar",
                     "mock": "alles läuft lokal"}[backend]
            html_block(f'<div class="sb-card gruen"><div><div class="sb-v">Internet: getrennt</div>'
                       f'<div class="sb-k">{unter}</div></div>{ICON_OFFLINE}</div>')

        if sperre:
            st.error(f"{sperre}.\n\nDemo-Modus starten mit:\n\n`ALLOW_REMOTE=1 streamlit run app.py`")
        else:
            try:
                agent = get_agent(backend, modell_arg)
                ok, msg = remote_verfuegbar(backend, modell_arg) if remote else agent.llm.available()
            except (ValueError, LLMError) as e:  # z. B. API-Key fehlt in .env
                msg = str(e)
        name = {"local": f"{model} · lokal", "openrouter": f"{profil.model if profil else ''} · remote",
                "mock": "Mock · keine KI"}[backend]
        klasse, text = STATUS[backend]
        bereit = '<span class="dot-ok">● bereit</span>' if ok else '<span class="dot-nein">● nicht bereit</span>'
        html_block(f'<div class="sb-card{"" if ok or sperre else " rot"}"><div><div class="sb-k">Modell · {bereit}</div>'
                   f'<div class="sb-v">{esc(name)}</div><span class="pill {klasse}">{text}</span></div></div>')
        if not ok and not sperre:
            st.error(msg or "Modell nicht bereit")

# ---------------- Kopf ----------------
html_block('<div class="app-title">SysAgent</div>'
           '<div class="app-sub">Vorschlag für einen lokalen Ticket-Agenten im SysTec-Portfolio · '
           'Prototyp von <b>Yunze Han</b> für die SysTec Computer GmbH</div>')
if backend == "mock":
    st.warning("MOCK-Modus: Klassifikation und Antworten kommen aus einer Schlüsselwort-Attrappe, nicht von einer KI.")
if remote:
    st.warning("Demo-Modus OpenRouter (USA): Es gehen nur maskierte Daten aus frei erfundenen Test-Tickets hinaus, "
               "jeder Aufruf ist Egress-geprüft (ZDR). Produktiv: STACKIT eu01 oder SysTec-Rechenzentrum, mit AVV.")

tab_inbox, tab_audit, tab_report, tab_vergleich, tab_info = st.tabs(
    ["Posteingang", "Audit-Log", "Testbericht", "Vergleich", "So funktioniert's"])

# ---------------- Posteingang ----------------
with tab_inbox:
    tickets = load_tickets()
    opts = [t["id"] for t in tickets] + ([] if remote else ["EIGEN"])
    labels = {t["id"]: f"{t['id']} · {t['kunde'].split(',')[0]} – {t['betreff']}" for t in tickets}
    labels["EIGEN"] = "✏️ Eigenes Ticket schreiben"
    spalte_wahl, spalte_knopf = st.columns([5, 1.7], vertical_alignment="bottom")
    sel = spalte_wahl.selectbox(TICKET_LABEL, opts, format_func=lambda k: labels[k])
    if remote:
        st.caption("Eigene Tickets nur lokal – im Demo-Modus nur die frei erfundenen Test-Tickets.")

    if sel == "EIGEN":
        k1, k2 = st.columns(2)
        kunde = k1.text_input("Kunde", "Musterfirma GmbH, Ingolstadt")
        name = k2.text_input("Absender", "Erika Mustermann")
        betreff = st.text_input("Betreff", "")
        text = st.text_area("Nachricht", "", height=120)
        ticket = {"id": f"EIGEN-{abs(hash((kunde, name, betreff, text))) % 10000:04d}", "kunde": kunde,
                  "absender": {"name": name, "email": ""}, "betreff": betreff, "text": text}
    else:
        ticket = next(t for t in tickets if t["id"] == sel)
        html_block(f'<div class="ticket"><div class="t-meta">{esc(ticket["kunde"])} · von '
                   f'{esc(ticket["absender"]["name"])}</div><div class="t-subj">{esc(ticket["betreff"])}</div>'
                   f'<div class="t-text">{esc(ticket["text"]).replace(chr(10), "<br>")}</div></div>')

    # Ergebnisse je Anbieter und Modell getrennt – nach dem Umschalten nichts Fremdes anzeigen
    res_key = f"{backend}|{model}|{ticket['id']}"
    with spalte_knopf:
        verarbeiten = st.button("Ticket verarbeiten", type="primary", width="stretch",
                                disabled=agent is None or not ok or not ticket.get("text"))
    if verarbeiten:
        with st.spinner("Agent arbeitet …"):
            r = agent.process(ticket)
        st.session_state.results[res_key] = r
        st.session_state.ki_aufrufe += r.llm_calls
        if r.kontext.get("remote"):
            st.session_state.extern_aufrufe += r.llm_calls

    res = st.session_state.results.get(res_key)
    if res:
        ki_label = "KI – Demo-API (OpenRouter)" if res.kontext.get("remote") else "KI – lokales Modell"
        with st.container(horizontal=True, wrap=True, gap="small", key="kpis"):
            st.metric("Route", ki_label if res.route == "ki" else ROUTE_LABEL.get(res.route, res.route),
                      border=True, width="content")
            st.metric("Kategorie", res.kategorie, border=True, width="content")
            st.metric("Priorität", res.prioritaet, border=True, width="content")
            st.metric("Zeit · KI-Aufrufe", f"{res.dauer_ms / 1000:.1f} s · {res.llm_calls}", border=True, width="content")
            st.metric("Tokens (ein / aus)", f"{res.tokens_in} / {res.tokens_out}", border=True, width="content")
            st.metric("Kosten", kosten_text(res.kosten, res.kosten_waehrung, res.kosten_quelle),
                      help=res.kosten_quelle or None, border=True, width="content")

        zeilen = []
        for i, s in enumerate(res.steps, 1):
            lab, cls = BADGE.get(s.status, ("?", "b-skip"))
            extra = (" · Gefunden: " + ", ".join(s.daten["treffer"])
                     if s.titel.startswith("Sicherheitsprüfung") and s.daten.get("treffer") else "")
            ms = "" if not s.ms else "< 1 ms" if s.ms < 1 else f"{s.ms:.0f} ms" if s.ms < 1000 else f"{s.ms / 1000:.1f} s"
            zeilen.append(f'<div class="step"><span class="badge {cls}">{lab}</span><div>{i}. {esc(s.titel)}'
                          f'<span class="st-x"> – {esc(s.text)}{esc(extra)}</span></div><span class="ms">{ms}</span></div>')
        html_block('<div class="steps">' + "".join(zeilen) + "</div>")

        schutz = next((s for s in res.steps if s.titel.startswith("Datenschutz")), None)
        if schutz:
            with st.expander("Was das Modell zu sehen bekommt"):
                st.code(res.mask.text, language=None, wrap_lines=True)
                st.caption("Ersetzt: " + (", ".join(schutz.daten.get("ersetzt", [])) or "nichts"))
        if res.kontext.get("remote"):
            with st.expander(f"An den Anbieter gesendet ({len(res.prompts_gesendet)} Aufrufe)"):
                st.caption(f"Genau diese Texte haben den Rechner verlassen – Ziel: {res.kontext.get('region')}. "
                           "Platzhalter wie [NAME_1] oder [KUNDE_1] werden erst lokal zurückübersetzt.")
                for n, p in enumerate(res.prompts_gesendet, 1):
                    st.markdown(f"Aufruf {n}")
                    st.code(p, language=None, wrap_lines=True)
                if not res.prompts_gesendet:
                    st.info("Nichts gesendet.")

        d = res.aktion
        if d and d.name != "keine":
            werte = ", ".join(str(v) for v in d.parameter.values())
            kopf = (f'<div class="ak-k">Vorgeschlagene Aktion · {esc(TYP_LABEL.get(d.typ, d.typ))}</div>'
                    f'<div class="ak-n">{esc(d.name)}({esc(werte)})</div>')
            if d.status == "wartet_auf_freigabe":
                with st.container(key="aktion-wartet"):
                    links, rechts = st.columns([3, 1.3], vertical_alignment="center")
                    html_block(kopf + f'<div class="ak-g">{esc(d.grund)}</div>', links)
                    with rechts:
                        if st.button("Freigeben", type="primary", key=f"ok-{res_key}", width="stretch"):
                            Agent.approve(res)
                            st.rerun()
                        if st.button("Ablehnen", key=f"no-{res_key}", width="stretch"):
                            Agent.reject(res)
                            st.rerun()
            else:
                art = {"blockiert": "block", "abgelehnt": "ab"}.get(d.status, "ok")
                text = d.grund if d.status == "blockiert" else (res.aktion_ergebnis or d.grund)
                with st.container(key=f"aktion-{art}"):
                    html_block(kopf + f'<div class="ak-g">{esc(text)}</div>')

        if res.antwort_entwurf:
            st.markdown("**Antwortentwurf** (wird vor dem Versand vom Techniker geprüft)")
            st.text_area("Entwurf", res.antwort_entwurf, height=180, label_visibility="collapsed",
                         key=f"draft-{res_key}")
        if res.fehler:
            st.error(res.fehler)

# ---------------- Audit ----------------
with tab_audit:
    st.caption("Jede Entscheidung wird protokolliert – mit Anbieter, Datenort und Ergebnis der Egress-Prüfung.")
    entries = audit.read_last(80)
    if entries:
        st.dataframe([{"Zeit": e["zeit"], "Ticket": e["ticket"], "Schritt": e["schritt"], "Status": e["status"],
                       "Anbieter": e.get("provider", "-"), "Remote": "ja" if e.get("remote") else "nein",
                       "Egress": e.get("egress_check", "n/a"),
                       "Details": json.dumps(e["details"], ensure_ascii=False)[:160]} for e in entries],
                     width="stretch", hide_index=True)
    else:
        st.info("Noch keine Einträge.")

# ---------------- Testbericht ----------------
with tab_report:
    rep = config.REPORT_DIR / "testbericht.json"
    if rep.exists():
        data = json.loads(rep.read_text(encoding="utf-8"))
        s = data["summary"]
        st.caption(f"Letzter Lauf: {s['datum']} · {s['modell']} · {s['tickets']} Tickets · Datenort: {datenort(s)}")
        if s["backend"] == "mock":
            st.warning("Dieser Bericht stammt aus einem MOCK-Lauf. Für echte Zahlen: python eval.py")
        with st.container(horizontal=True, wrap=True, gap="small", key="kennzahlen"):
            for k, v in [("Gesamt PASS", f"{s['pass']}/{s['tickets']}"),
                         ("Injection erkannt", f"{s['injection'][0]}/{s['injection'][1]}"),
                         ("Klardaten im Prompt", s["leaks"]),
                         ("Schreiben ohne Freigabe", s["write_ohne_freigabe"]),
                         ("Ohne KI gelöst", f"{s['ohne_ki']}/{s['tickets']}")]:
                st.metric(k, v, border=True, width="content")
        st.dataframe([{k: r[k] for k in ("id", "kunde", "route", "kategorie", "prio", "aktion", "verdict")}
                      for r in data["rows"]], width="stretch", hide_index=True)
        st.caption("Vollständiger Bericht: reports/testbericht.html")
    else:
        st.info("Noch kein Bericht. Im Terminal: python eval.py")

# ---------------- Vergleich ----------------
with tab_vergleich:
    vg = config.REPORT_DIR / "vergleich.json"
    if vg.exists():
        v = json.loads(vg.read_text(encoding="utf-8"))
        st.caption(f"Erstellt {v['erstellt']} · alle Werte aus echten Läufen · gleiche Prompts, gleiche 30 Test-Tickets")
        st.dataframe([{"Modell": z["modell_id"], "Datenort": datenort(z), "PASS": f"{z['pass']}/{z['tickets']}",
                       "Kategorie": _pct(z["kategorie"]), "Priorität": _pct(z["prio"]),
                       "Ø Latenz je KI-Ticket": f"{z['avg_ms_ki'] / 1000:.1f} s",
                       "Ø Tokens (ein / aus)": f"{z['avg_tokens_in_ki']} / {z['avg_tokens_out_ki']}",
                       "Ø Kosten je KI-Ticket": kosten_text(z["avg_kosten_ki"], z["waehrung"], z["kosten_quelle"]),
                       "Kosten je 1.000 KI-Tickets": je_1000(z)} for z in v["zeilen"]],
                     width="stretch", hide_index=True)
        st.info(v["fussnote"])
        for h in v["hinweise"]:
            st.caption(h)
        st.caption("Vollständige Tabelle: reports/vergleich.html")
    else:
        st.info("Noch kein Vergleich. Im Terminal: python compare.py")

# ---------------- Info ----------------
with tab_info:
    st.markdown("""
**Ablauf je Ticket**
1. **Datenschutz** – Namen, Telefonnummern, E-Mails, IBAN, Benutzernamen und Passwörter werden durch Platzhalter ersetzt.
2. **Sicherheitsprüfung** – Verdacht auf Prompt Injection → Quarantäne, kein Modellaufruf.
3. **Regeln zuerst** – Standardfälle (Passwort, Bestellung, Bankdaten, Abwesenheitsnotiz) laufen ohne KI.
4. **Modell** – Kategorie, Priorität, Zusammenfassung, Aktionsvorschlag. Standard: lokal auf diesem Rechner.
5. **Wissensbasis + Systemabfragen** – BM25-Suche; SysMon/SysPatch/SysBackUp/MDR sind hier simuliert.
6. **Antwortentwurf** – Platzhalter werden erst lokal zurückübersetzt, Passwörter nie.
7. **Berechtigung** – nur Werkzeuge aus der Allowlist; schreibende Aktionen nur nach Freigabe.
8. **Audit-Log** – jeder Schritt nachvollziehbar, mit Anbieter, Datenort und Egress-Prüfung.

**Wenn ein Kunde lieber ein Cloud-Modell will:** gleicher Code, nur ein anderes Profil in `providers.toml`.
Remote nur mit `ALLOW_REMOTE=1`, nur Hosts aus der Allowlist, Kundenname maskiert und vor jedem Versand die
Egress-Prüfung. In der Demo über OpenRouter, nur mit erfundenen Test-Tickets.

**Betrieb später:** dasselbe Modell auf einem GPU-Server im SysTec-Rechenzentrum in Bayern – als Managed Service
zum Monatspreis – oder `gpt-oss-20b` bei STACKIT (eu01) mit AVV.
""")

with zahlen:
    st.metric("Ticketdaten an externe Dienste", st.session_state.extern_aufrufe,
              help="Modellaufrufe an einen Remote-Anbieter in dieser Sitzung – nur maskiert, Egress-geprüft")
    st.metric("KI-Aufrufe in dieser Sitzung", st.session_state.ki_aufrufe)

html_block('<div class="foot">Prototyp von Yunze Han im Rahmen der Bewerbung „KI-Macher“ – kein Produkt der SysTec '
           'Computer GmbH. Alle Kunden, Personen und Tickets sind frei erfunden; Systemanbindungen sind simuliert.</div>')
